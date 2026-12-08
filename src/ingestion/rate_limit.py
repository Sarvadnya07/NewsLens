"""Provider rate gating and circuit breaking.

Two coordinated concerns live here:

1. **Request pacing** — a minimum interval between outbound calls, enforced so
   that concurrent adapters, threads, API requests and *separate processes*
   cannot all fire at once.
2. **Circuit breaking** — after a run of failures the provider is left alone for
   a cooldown, then a single half-open probe decides whether it recovered.

State is kept in ``provider_runtime_state`` (SQLite) when a database handle is
available, so a restart does not forget that a provider just rate-limited us.
Without a store the gate degrades to process-local state, which is what unit
tests and ad-hoc scripts use.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Optional

from src.ingestion.models import ANSWERED_STATUSES

if TYPE_CHECKING:  # pragma: no cover - typing only
    from src.storage.database import DatabaseManager

logger = logging.getLogger(__name__)

CIRCUIT_CLOSED = "closed"
CIRCUIT_OPEN = "open"
CIRCUIT_HALF_OPEN = "half_open"

#: How long a half-open probe may hold the gate before another caller is
#: allowed to try. Prevents a crashed probe from wedging the provider forever.
PROBE_LEASE_SECONDS = 120.0


@dataclass
class GateDecision:
    """Result of asking the gate for permission to call a provider."""

    #: True when the caller may issue the request now.
    allowed: bool
    #: Seconds the caller must wait before asking again (0 when allowed).
    wait_seconds: float = 0.0
    #: Circuit state observed at decision time.
    circuit_state: str = CIRCUIT_CLOSED
    #: Remaining cooldown when the circuit is open.
    cooldown_remaining_seconds: float = 0.0
    #: Why the call was refused, when it was refused.
    reason: Optional[str] = None


class RateGate:
    """Per-provider pacing + circuit breaker.

    ``min_interval`` and ``cooldown`` are policy, supplied by the adapter.
    When ``store`` is provided the decision is made under a SQLite write lock so
    that two worker processes cannot both believe they are next.
    """

    def __init__(
        self,
        provider_id: str,
        min_interval_seconds: float = 0.0,
        cooldown_seconds: float = 60.0,
        failure_threshold: int = 3,
        max_cooldown_seconds: float = 900.0,
        store: Optional["DatabaseManager"] = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.provider_id = provider_id
        self.min_interval_seconds = max(float(min_interval_seconds), 0.0)
        self.cooldown_seconds = max(float(cooldown_seconds), 0.0)
        self.failure_threshold = max(int(failure_threshold), 1)
        self.max_cooldown_seconds = max(float(max_cooldown_seconds), 0.0)
        self.store = store
        self._clock = clock

        # Process-local fallback (and fast path mirror).
        self._lock = threading.Lock()
        self._last_request_at = 0.0
        self._consecutive_failures = 0
        self._circuit_state = CIRCUIT_CLOSED
        self._circuit_until = 0.0
        self._probe_started_at = 0.0
        self._last_cooldown = 0.0

    # -- introspection -------------------------------------------------------

    def snapshot(self) -> dict:
        """Current observable state, without mutating anything."""
        now = self._clock()
        state = self._circuit_state
        remaining = max(self._circuit_until - now, 0.0)
        if self.store is not None:
            try:
                row = self.store.get_provider_runtime_state(self.provider_id)
                if row:
                    state = str(row.get("circuit_state") or CIRCUIT_CLOSED)
                    until = _parse_ts(row.get("circuit_until"))
                    remaining = max(until - now, 0.0)
                    return {
                        "provider_id": self.provider_id,
                        "circuit_state": state,
                        "cooldown_remaining_seconds": round(remaining, 1),
                        "consecutive_failures": int(row.get("consecutive_failures") or 0),
                        "last_request_at": row.get("last_request_at"),
                        "last_outcome": row.get("last_outcome"),
                    }
            except Exception:  # pragma: no cover - telemetry must never raise
                logger.debug("runtime state read failed for %s", self.provider_id, exc_info=True)
        return {
            "provider_id": self.provider_id,
            "circuit_state": state,
            "cooldown_remaining_seconds": round(remaining, 1),
            "consecutive_failures": self._consecutive_failures,
            "last_request_at": _iso(self._last_request_at) if self._last_request_at else None,
            "last_outcome": None,
        }

    # -- policy --------------------------------------------------------------

    def _next_cooldown(self, consecutive_failures: Optional[int] = None) -> float:
        """Cooldown for the *next* trip: escalating, capped, with jitter.

        Escalation matters because a provider that keeps refusing us should be
        left alone for longer each time. The cap stops a long outage from
        parking the provider for hours after it recovers.
        """
        failures = (
            self._consecutive_failures
            if consecutive_failures is None
            else max(int(consecutive_failures), 0)
        )
        base = self.cooldown_seconds * (2 ** max(failures - self.failure_threshold, 0))
        capped = min(base, self.max_cooldown_seconds) if self.max_cooldown_seconds else base
        # Deterministic ±10% jitter derived from provider id + tick, so parallel
        # processes do not all retry on the same second but tests stay stable.
        tick = int(self._clock())
        jitter_seed = (hash(self.provider_id) ^ tick) % 21 - 10
        return max(capped * (1 + jitter_seed / 100.0), 0.0)

    def acquire(self, attempt: int = 0, max_wait: float = 30.0) -> GateDecision:
        """Asks permission to issue one request.

        Returns a decision immediately when a wait is required; the caller
        decides whether to sleep (normal path) or surface the state (dry runs,
        telemetry endpoints).
        """
        if self.store is not None:
            try:
                decision = self.store.acquire_provider_slot(
                    provider_id=self.provider_id,
                    min_interval_seconds=self.min_interval_seconds,
                    failure_threshold=self.failure_threshold,
                    cooldown_seconds=self._next_cooldown(),
                )
                return GateDecision(**decision)
            except Exception:  # pragma: no cover - fall through to local state
                logger.warning(
                    "Durable rate gate unavailable for %s; using process state",
                    self.provider_id,
                    exc_info=True,
                )
        return self._acquire_local()

    def _acquire_local(self) -> GateDecision:
        with self._lock:
            now = self._clock()

            if self._circuit_state == CIRCUIT_OPEN:
                if now < self._circuit_until:
                    return GateDecision(
                        allowed=False,
                        circuit_state=CIRCUIT_OPEN,
                        cooldown_remaining_seconds=self._circuit_until - now,
                        reason=(
                            f"{self.provider_id} cooldown active "
                            f"({self._circuit_until - now:.0f}s remaining)."
                        ),
                    )
                self._circuit_state = CIRCUIT_HALF_OPEN
                self._probe_started_at = now

            if self._circuit_state == CIRCUIT_HALF_OPEN:
                if (
                    self._probe_started_at
                    and (now - self._probe_started_at) < PROBE_LEASE_SECONDS
                    and now - self._last_request_at < self.min_interval_seconds
                ):
                    return GateDecision(
                        allowed=False,
                        circuit_state=CIRCUIT_HALF_OPEN,
                        reason=f"{self.provider_id} recovery probe already in flight.",
                    )

            elapsed = now - self._last_request_at
            if self.min_interval_seconds and elapsed < self.min_interval_seconds:
                return GateDecision(
                    allowed=False,
                    wait_seconds=self.min_interval_seconds - elapsed,
                    circuit_state=self._circuit_state,
                    reason=f"pacing {self.provider_id}",
                )

            self._last_request_at = now
            return GateDecision(allowed=True, circuit_state=self._circuit_state)

    def record_outcome(self, status: str, retry_after: Optional[float] = None) -> None:
        """Records the outcome of one attempt and updates circuit state."""
        if self.store is not None:
            try:
                persisted_failures = self._consecutive_failures
                try:
                    row = self.store.get_provider_runtime_state(self.provider_id) or {}
                    persisted_failures = int(row.get("consecutive_failures") or 0)
                except Exception:
                    pass
                next_failures = 0 if status in ANSWERED_STATUSES else persisted_failures + 1
                self._consecutive_failures = next_failures
                cooldown = (
                    min(max(retry_after, 0.0), self.max_cooldown_seconds)
                    if retry_after is not None
                    else self._next_cooldown(next_failures)
                )
                self.store.record_provider_outcome(
                    provider_id=self.provider_id,
                    status=status,
                    failure_threshold=self.failure_threshold,
                    cooldown_seconds=cooldown,
                )
                return
            except Exception:  # pragma: no cover
                logger.warning(
                    "Durable outcome write failed for %s", self.provider_id, exc_info=True
                )

        with self._lock:
            now = self._clock()
            if status in ANSWERED_STATUSES:
                self._consecutive_failures = 0
                self._circuit_state = CIRCUIT_CLOSED
                self._circuit_until = 0.0
                self._probe_started_at = 0.0
                return

            self._consecutive_failures += 1
            if (
                self._consecutive_failures >= self.failure_threshold
                or self._circuit_state == CIRCUIT_HALF_OPEN
            ):
                cooldown = (
                    min(max(retry_after, 0.0), self.max_cooldown_seconds)
                    if retry_after is not None
                    else self._next_cooldown()
                )
                if cooldown > 0:
                    self._circuit_state = CIRCUIT_OPEN
                    self._circuit_until = now + cooldown
                    self._last_cooldown = cooldown
                    self._probe_started_at = 0.0
                    logger.warning(
                        "Circuit opened for %s after %d consecutive failures (cooldown %.0fs)",
                        self.provider_id,
                        self._consecutive_failures,
                        cooldown,
                    )

    def reset(self) -> None:
        """Clears derived state. Used by tests and by an operator action."""
        with self._lock:
            self._consecutive_failures = 0
            self._circuit_state = CIRCUIT_CLOSED
            self._circuit_until = 0.0
            self._probe_started_at = 0.0
            self._last_cooldown = 0.0
        if self.store is not None:
            try:
                self.store.reset_provider_runtime_state(self.provider_id)
            except Exception:  # pragma: no cover
                logger.debug("runtime state reset failed for %s", self.provider_id, exc_info=True)

    def trip(self, cooldown_seconds: float, reason: str = "manual") -> None:
        """Opens the circuit immediately for ``cooldown_seconds``.

        Used when the provider tells us to back off (HTTP 429 with no usable
        Retry-After) and an escalating retry loop would only make it worse.
        """
        cooldown = max(
            min(float(cooldown_seconds), self.max_cooldown_seconds or float(cooldown_seconds)), 0.0
        )
        if cooldown <= 0:
            return
        if self.store is not None:
            try:
                # threshold=1 forces the open transition with the given cooldown.
                self.store.record_provider_outcome(
                    provider_id=self.provider_id,
                    status="rate_limited",
                    failure_threshold=1,
                    cooldown_seconds=cooldown,
                )
                return
            except Exception:  # pragma: no cover
                logger.warning(
                    "Durable circuit trip failed for %s", self.provider_id, exc_info=True
                )
        with self._lock:
            self._circuit_state = CIRCUIT_OPEN
            self._circuit_until = self._clock() + cooldown
            self._last_cooldown = cooldown
            self._probe_started_at = 0.0
            self._consecutive_failures += 1
        logger.warning("Circuit opened for %s for %.0fs (%s)", self.provider_id, cooldown, reason)

    def trip_progressive(
        self,
        retry_after: Optional[float] = None,
        reason: str = "rate_limited",
    ) -> float:
        """Opens the circuit immediately using progressive exponential cooldown."""
        if self.store is not None:
            persisted_failures = self._consecutive_failures
            try:
                row = self.store.get_provider_runtime_state(self.provider_id) or {}
                persisted_failures = int(row.get("consecutive_failures") or 0)
            except Exception:
                pass
            next_failures = persisted_failures + 1
            self._consecutive_failures = next_failures
        else:
            with self._lock:
                next_failures = self._consecutive_failures + 1

        if retry_after is not None:
            cap = self.max_cooldown_seconds or float(retry_after)
            cooldown = max(min(float(retry_after), cap), 0.0)
        else:
            base = self.cooldown_seconds * (2 ** max(next_failures - 1, 0))
            tick = int(self._clock())
            jitter_seed = (hash(self.provider_id) ^ tick) % 21 - 10
            jittered = max(base * (1 + jitter_seed / 100.0), 0.0)
            cooldown = (
                min(jittered, self.max_cooldown_seconds) if self.max_cooldown_seconds else jittered
            )

        self.trip(cooldown, reason=reason)
        return cooldown

    def is_open(self) -> bool:
        snap = self.snapshot()
        return (
            snap.get("circuit_state") == CIRCUIT_OPEN
            and snap.get("cooldown_remaining_seconds", 0) > 0
        )


def _iso(epoch: float) -> str:
    from datetime import datetime, timezone

    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()


def _parse_ts(value: object) -> float:
    """Parses an ISO timestamp into epoch seconds; 0.0 when absent/invalid."""
    from datetime import datetime, timezone

    text = str(value or "").strip()
    if not text:
        return 0.0
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()
