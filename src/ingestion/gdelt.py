"""GDELT 2.0 Doc API ingestion.

GDELT is a free, keyless, aggressively throttled endpoint. It publishes no
numeric quota, so the policy here is our own conservative contract:

* **One gate per provider, not per client.** Every GDELT call in the process —
  and in sibling worker processes sharing the SQLite database — passes through a
  durable rate gate (``provider_runtime_state``) that enforces the minimum
  request interval and the cooldown.
* **429 is not retried by default.** GDELT sends no ``Retry-After`` when it
  blocks an egress IP; retrying simply deepens the block (a cold live probe
  measured 429 after ~10.3 s, and historical retries turned one block into
  four requests). A usable ``Retry-After`` *is* honoured, once, because the
  provider then told us exactly what to do.
* **Never inflate an empty or broken response into either success or failure.**
  A parsed 200 without ``articles`` is ``no_results``; unparseable JSON, an HTML
  error page, or a payload of unusable records is ``invalid_response``.

Existing public surface (``fetch_articles``, ``search_articles``,
``reset_circuit``, ``is_circuit_open``, ``trip_circuit``) is preserved.
"""

from __future__ import annotations

import logging
import random
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests

from src.config import settings
from src.ingestion import transport
from src.ingestion.models import (
    STATUS_DISABLED,
    STATUS_INVALID_REQUEST,
    STATUS_INVALID_RESPONSE,
    STATUS_NO_RESULTS,
    STATUS_PROVIDER_UNAVAILABLE,
    STATUS_RATE_LIMITED,
    STATUS_SUCCESS,
    STATUS_TIMEOUT,
    ProviderFetchResult,
)
from src.ingestion.rate_limit import RateGate
from src.ingestion.registry import CANONICAL_GDELT_ID, CANONICAL_GDELT_NAME
from src.models import NormalizedArticle, canonicalize_url, generate_article_id

logger = logging.getLogger(__name__)

GDELT_DOC_ENDPOINT = "https://api.gdeltproject.org/api/v2/doc/doc"
_USER_AGENT = "NewsLensIndia/0.1 (Python 3.12; Academic Research)"

#: GDELT documents ``timespan`` as <number><unit>. Anything else is a caller bug.
_TIMESPAN_RE = re.compile(r"^\d+(min|h|d|w|m|y)$")
_MAX_TIMESPAN_NUMBER = 3650

#: GDELT reports language names, not codes. We store ISO-style codes so that
#: article identity (url + language) matches the other adapters.
_LANGUAGE_CODES = {
    "english": "en",
    "hindi": "hi",
    "marathi": "mr",
    "tamil": "ta",
    "telugu": "te",
    "bengali": "bn",
    "gujarati": "gu",
    "kannada": "kn",
    "malayalam": "ml",
    "punjabi": "pa",
    "urdu": "ur",
    "nepali": "ne",
    "sinhala": "si",
    "arabic": "ar",
    "french": "fr",
    "german": "de",
    "spanish": "es",
    "portuguese": "pt",
    "russian": "ru",
    "chinese": "zh",
    "japanese": "ja",
}

_RETRYABLE_STATUS_CODES = frozenset({500, 502, 503, 504, 522, 524})
_HTML_HINTS = ("<html", "<!doctype html")


class GdeltClient:
    """Rate-aware GDELT Doc API client.

    Args:
        db: Optional ``DatabaseManager``. When supplied, pacing and circuit
            state are shared across processes. Without it the client uses
            process-local state, which is what unit tests rely on.
    """

    _class_lock = threading.Lock()
    _shared_gate: Optional[RateGate] = None
    _gates: List[RateGate] = []
    _query_cache: Dict[str, Tuple[float, ProviderFetchResult]] = {}
    _cache_ttl: float = float(getattr(settings, "GDELT_QUERY_CACHE_TTL_SECONDS", 300.0))
    _in_flight: Dict[str, "_InFlightQuery"] = {}

    def __init__(
        self,
        request_timeout: Optional[float] = None,
        min_interval_seconds: Optional[float] = None,
        max_retries: Optional[int] = None,
        retry_delay_seconds: Optional[float] = None,
        circuit_cooldown_seconds: Optional[float] = None,
        max_cooldown_seconds: Optional[float] = None,
        failure_threshold: Optional[int] = None,
        db: Optional[Any] = None,
        enabled: Optional[bool] = None,
        clock: Any = None,
    ) -> None:
        self.request_timeout = float(
            request_timeout
            if request_timeout is not None
            else getattr(settings, "GDELT_REQUEST_TIMEOUT", 15.0)
        )
        self.min_interval_seconds = float(
            min_interval_seconds
            if min_interval_seconds is not None
            else getattr(settings, "GDELT_MIN_INTERVAL_SECONDS", 5.0)
        )
        self.max_retries = max(
            int(
                max_retries
                if max_retries is not None
                else getattr(settings, "GDELT_MAX_RETRIES", 3)
            ),
            0,
        )
        self.retry_delay_seconds = float(
            retry_delay_seconds
            if retry_delay_seconds is not None
            else getattr(settings, "GDELT_BACKOFF_FACTOR", 2.0)
        )
        self.circuit_cooldown_seconds = float(
            circuit_cooldown_seconds
            if circuit_cooldown_seconds is not None
            else (
                0.0
                if self.min_interval_seconds == 0.0
                else float(getattr(settings, "GDELT_CIRCUIT_COOLDOWN_SECONDS", 60.0))
            )
        )
        self.max_cooldown_seconds = float(
            max_cooldown_seconds
            if max_cooldown_seconds is not None
            else getattr(settings, "GDELT_MAX_COOLDOWN_SECONDS", 900.0)
        )
        self.failure_threshold = max(
            int(
                failure_threshold
                if failure_threshold is not None
                else getattr(settings, "GDELT_FAILURE_THRESHOLD", 2)
            ),
            1,
        )
        self.max_records_ceiling = int(getattr(settings, "GDELT_MAX_RECORDS", 250))
        self.db = db
        self.enabled = (
            bool(enabled) if enabled is not None else bool(getattr(settings, "GDELT_ENABLED", True))
        )
        self._clock = clock or time.time
        self._gate = self._build_gate()

    # ------------------------------------------------------------------ state

    def _build_gate(self) -> RateGate:
        gate = RateGate(
            provider_id=CANONICAL_GDELT_ID,
            min_interval_seconds=(
                self.min_interval_seconds if self.circuit_cooldown_seconds > 0 else 0.0
            ),
            cooldown_seconds=self.circuit_cooldown_seconds,
            failure_threshold=self.failure_threshold,
            max_cooldown_seconds=self.max_cooldown_seconds,
            store=self.db,
            clock=self._clock,
        )
        with GdeltClient._class_lock:
            if self.db is None:
                # Process-local mode: every client in this process shares one
                # gate so class-level circuit helpers keep their meaning.
                GdeltClient._shared_gate = gate
            GdeltClient._gates.append(gate)
            del GdeltClient._gates[:-8]
        return gate

    @classmethod
    def reset_circuit(cls) -> None:
        """Clears the circuit breaker and consecutive-failure counters."""
        with cls._class_lock:
            gates = list(cls._gates)
            cls._shared_gate = None
            cls._gates = []
            cls._query_cache = {}
            cls._in_flight = {}
        for gate in gates:
            try:
                gate.reset()
            except Exception:  # pragma: no cover - reset must never raise
                logger.debug("Circuit reset failed for %s", gate.provider_id, exc_info=True)

    @classmethod
    def is_circuit_open(cls) -> Tuple[bool, float]:
        """Returns ``(is_open, seconds_remaining)`` for the process-wide gate."""
        gate = cls._shared_gate
        if gate is None:
            return False, 0.0
        snapshot = gate.snapshot()
        if snapshot.get("circuit_state") != "open":
            return False, 0.0
        remaining = float(snapshot.get("cooldown_remaining_seconds") or 0.0)
        return remaining > 0, remaining

    @classmethod
    def trip_circuit(cls, cooldown: float) -> None:
        """Opens the process-wide circuit for ``cooldown`` seconds."""
        gate = cls._shared_gate
        if gate is None:
            gate = RateGate(
                provider_id=CANONICAL_GDELT_ID,
                min_interval_seconds=0.0,
                cooldown_seconds=cooldown,
                failure_threshold=1,
            )
            with cls._class_lock:
                cls._shared_gate = gate
                cls._gates.append(gate)
        gate.trip(cooldown, reason="explicit trip")

    def telemetry(self) -> Dict[str, Any]:
        """Observable rate-limit / circuit state for the API layer."""
        snapshot = self._gate.snapshot()
        snapshot.update(
            {
                "enabled": self.enabled,
                "min_interval_seconds": self.min_interval_seconds,
                "max_retries": self.max_retries,
                "max_cooldown_seconds": self.max_cooldown_seconds,
                "failure_threshold": self.failure_threshold,
                "durable": self.db is not None,
            }
        )
        return snapshot

    # ------------------------------------------------------------------ public

    def search_articles(
        self,
        keyword: str,
        country: Optional[str] = "IN",
        language: Optional[str] = "English",
        timespan: Optional[str] = "24h",
        max_records: int = 30,
    ) -> List[NormalizedArticle]:
        """Backward-compatible helper returning only the normalized articles."""
        result = self.fetch_articles(
            keyword=keyword,
            country=country,
            language=language,
            timespan=timespan,
            max_records=max_records,
        )
        return result.articles

    def _get_with_retries(
        self,
        params: Dict[str, Any],
        started: float,
        counters: Dict[str, int],
    ) -> tuple[Any, Optional[ProviderFetchResult], Optional[float]]:
        """Executes bounded GDELT HTTP GET with Retry-After and backoff handling."""
        max_attempts = self.max_retries + 1
        response: Any = None
        last_status = STATUS_PROVIDER_UNAVAILABLE
        last_error = "GDELT request failed."
        last_retry_after: Optional[float] = None

        for attempt in range(max_attempts):
            gate_decision = self._wait_for_slot()
            if gate_decision is not None:
                return (
                    None,
                    self._result(
                        STATUS_RATE_LIMITED,
                        started,
                        counters,
                        error=gate_decision.message,
                        http_status=429,
                        cooldown=gate_decision.remaining,
                    ),
                    last_retry_after,
                )

            counters["requests"] += 1
            try:
                response = transport.get(
                    GDELT_DOC_ENDPOINT,
                    params=params,
                    headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
                    timeout=transport.timeout_tuple(10.0, self.request_timeout),
                )
            except Exception as exc:
                is_timeout = isinstance(exc, requests.exceptions.Timeout)
                last_status = STATUS_TIMEOUT if is_timeout else STATUS_PROVIDER_UNAVAILABLE
                last_error = (
                    "GDELT connection timed out." if is_timeout else "GDELT endpoint unreachable."
                )
                if attempt + 1 < max_attempts:
                    counters["retries"] += 1
                    delay = self._backoff(attempt)
                    logger.warning(
                        "GDELT attempt %d/%d failed (%s); retrying in %.2fs",
                        attempt + 1,
                        max_attempts,
                        type(exc).__name__,
                        delay,
                    )
                    time.sleep(delay)
                    continue
                self._gate.record_outcome(last_status)
                return (
                    None,
                    self._result(last_status, started, counters, error=last_error),
                    last_retry_after,
                )

            code = int(getattr(response, "status_code", 0) or 0)
            if code == 200:
                return response, None, last_retry_after

            failure, retry_after = self._classify_non_200_response(
                response, code, attempt, max_attempts, started, counters
            )
            if retry_after is not None:
                last_retry_after = retry_after
            if failure is not None:
                return None, failure, last_retry_after
            last_status = STATUS_PROVIDER_UNAVAILABLE
            last_error = f"GDELT server error (HTTP {code})."

        return (
            None,
            self._result(
                STATUS_PROVIDER_UNAVAILABLE,
                started,
                counters,
                error=last_error,
                retry_after=last_retry_after,
            ),
            last_retry_after,
        )

    def _classify_non_200_response(
        self,
        response: Any,
        code: int,
        attempt: int,
        max_attempts: int,
        started: float,
        counters: Dict[str, int],
    ) -> tuple[Optional[ProviderFetchResult], Optional[float]]:
        """Handles non-200 GDELT responses; returns (failure_result, retry_after)."""
        if code == 429:
            retry_after = transport.parse_retry_after(
                transport.header_value(response, "Retry-After")
            )
            logger.warning(
                "GDELT returned 429 (attempt %d/%d, retry_after=%s)",
                attempt + 1,
                max_attempts,
                retry_after,
            )
            if (
                retry_after is not None
                and retry_after <= self.max_cooldown_seconds
                and attempt + 1 < max_attempts
            ):
                counters["retries"] += 1
                time.sleep(min(retry_after, self.max_cooldown_seconds) + random.uniform(0, 0.25))
                return None, retry_after
            cooldown = self._gate.trip_progressive(
                retry_after=retry_after,
                reason="http_429",
            )
            return (
                self._result(
                    STATUS_RATE_LIMITED,
                    started,
                    counters,
                    error=(
                        f"GDELT rate limit exceeded (HTTP 429). Circuit open for "
                        f"{int(cooldown)}s; no further requests until the cooldown expires."
                    ),
                    http_status=429,
                    cooldown=cooldown,
                    retry_after=retry_after,
                ),
                retry_after,
            )

        if code in _RETRYABLE_STATUS_CODES:
            if attempt + 1 < max_attempts:
                counters["retries"] += 1
                delay = self._backoff(attempt)
                logger.warning("GDELT HTTP %d; retrying in %.2fs", code, delay)
                time.sleep(delay)
                return None, None
            self._gate.record_outcome(STATUS_PROVIDER_UNAVAILABLE)
            return (
                self._result(
                    STATUS_PROVIDER_UNAVAILABLE,
                    started,
                    counters,
                    error=f"GDELT server error (HTTP {code}).",
                    http_status=code,
                ),
                None,
            )

        if code in (401, 403):
            self._gate.record_outcome(STATUS_PROVIDER_UNAVAILABLE)
            return (
                self._result(
                    STATUS_PROVIDER_UNAVAILABLE,
                    started,
                    counters,
                    error=f"GDELT refused the request (HTTP {code}).",
                    http_status=code,
                ),
                None,
            )

        self._gate.record_outcome(STATUS_INVALID_REQUEST)
        return (
            self._result(
                STATUS_INVALID_REQUEST,
                started,
                counters,
                error=f"GDELT rejected the request (HTTP {code}).",
                http_status=code,
            ),
            None,
        )

    def fetch_articles(
        self,
        keyword: str,
        country: Optional[str] = "IN",
        language: Optional[str] = "English",
        timespan: Optional[str] = "24h",
        max_records: int = 30,
    ) -> ProviderFetchResult:
        """Runs one bounded GDELT search and reports exactly what happened."""
        started = time.perf_counter()
        counters = {"requests": 0, "retries": 0, "invalid": 0}
        cache_key = ""

        if not self.enabled:
            return self._result(
                STATUS_DISABLED,
                started,
                counters,
                error="GDELT ingestion is disabled (GDELT_ENABLED=false).",
            )

        cleaned_query = (keyword or "").strip()
        if not cleaned_query:
            return self._result(
                STATUS_NO_RESULTS, started, counters, error="No search keyword supplied."
            )

        requested = 30 if max_records is None else int(max_records)
        if requested < 1:
            return self._result(
                STATUS_INVALID_REQUEST,
                started,
                counters,
                error="max_records must be at least 1.",
            )
        bounded_records = min(requested, self.max_records_ceiling)

        if timespan and not self._valid_timespan(timespan):
            return self._result(
                STATUS_INVALID_REQUEST,
                started,
                counters,
                error="timespan must look like 24h, 7d, 15min.",
            )

        params = self._build_params(cleaned_query, country, language, timespan, bounded_records)
        cache_key = (
            f"{params['query'].strip().lower()}|"
            f"{str(timespan or '').strip().lower()}|{bounded_records}"
        )

        cached = self._cached_result(cache_key)
        if cached is not None:
            logger.info("Serving GDELT response from cache for '%s'", cache_key)
            return self._result(
                cached.status,
                started,
                counters,
                articles=list(cached.articles),
                http_status=cached.http_status,
                from_cache=True,
            )

        inflight, is_leader = self._acquire_inflight(cache_key)
        if not is_leader and inflight is not None:
            inflight.event.wait(timeout=max(self.request_timeout + 15.0, 30.0))
            if inflight.result is not None:
                shared = inflight.result
                return self._result(
                    shared.status,
                    started,
                    counters,
                    articles=list(shared.articles),
                    error=shared.error_message,
                    http_status=shared.http_status,
                    cooldown=shared.cooldown_remaining_seconds,
                    retry_after=shared.retry_after_seconds,
                    from_cache=True,
                    duplicates=shared.duplicate_records,
                )

        result: Optional[ProviderFetchResult] = None
        try:
            response, failure_result, retry_after = self._get_with_retries(
                params, started, counters
            )
            if failure_result is not None:
                result = failure_result
                return result

            parsed = self._parse_response(response, counters, cleaned_query)
            if isinstance(parsed, ProviderFetchResult):
                result = parsed
                return result

            articles, invalid, duplicates = parsed
            if articles:
                status = STATUS_SUCCESS
            elif invalid:
                status = STATUS_INVALID_RESPONSE
            else:
                status = STATUS_NO_RESULTS

            self._gate.record_outcome(status)

            result = self._result(
                status,
                started,
                counters,
                articles=articles,
                http_status=200,
                duplicates=duplicates,
                retry_after=retry_after,
                error=(
                    f"GDELT returned {invalid} record(s) that failed validation."
                    if status == STATUS_INVALID_RESPONSE
                    else None
                ),
            )
            if status == STATUS_SUCCESS:
                self._cache_result(cache_key, result)
            return result
        finally:
            if is_leader and inflight is not None:
                self._release_inflight(cache_key, inflight, result)

    def probe(
        self,
        query: str = "India",
        max_records: int = 1,
        timeout: Optional[float] = None,
    ) -> ProviderFetchResult:
        """Executes a single rate-gated diagnostic probe against GDELT."""
        started = time.perf_counter()
        counters = {"requests": 0, "retries": 0, "invalid": 0}
        if not self.enabled:
            return self._result(
                STATUS_DISABLED,
                started,
                counters,
                error="GDELT ingestion is disabled (GDELT_ENABLED=false).",
            )

        cleaned_query = (query or "India").strip() or "India"
        bounded_records = max(1, min(int(max_records), self.max_records_ceiling))
        params: Dict[str, Any] = {
            "query": cleaned_query,
            "mode": "artlist",
            "format": "json",
            "maxrecords": bounded_records,
        }
        cache_key = f"probe|{cleaned_query.lower()}|{bounded_records}"

        cached = self._cached_result(cache_key)
        if cached is not None:
            return self._result(
                cached.status,
                started,
                counters,
                articles=list(cached.articles),
                http_status=cached.http_status,
                from_cache=True,
            )

        inflight, is_leader = self._acquire_inflight(cache_key)
        if not is_leader and inflight is not None:
            inflight.event.wait(timeout=max((timeout or self.request_timeout) + 10.0, 20.0))
            if inflight.result is not None:
                shared = inflight.result
                return self._result(
                    shared.status,
                    started,
                    counters,
                    articles=list(shared.articles),
                    error=shared.error_message,
                    http_status=shared.http_status,
                    cooldown=shared.cooldown_remaining_seconds,
                    retry_after=shared.retry_after_seconds,
                    from_cache=True,
                    duplicates=shared.duplicate_records,
                )

        result: Optional[ProviderFetchResult] = None
        try:
            gate_decision = self._wait_for_slot()
            if gate_decision is not None:
                result = self._result(
                    STATUS_RATE_LIMITED,
                    started,
                    counters,
                    error=gate_decision.message,
                    http_status=429,
                    cooldown=gate_decision.remaining,
                )
                return result

            counters["requests"] += 1
            read_timeout = float(timeout if timeout is not None else self.request_timeout)
            try:
                response = transport.get(
                    GDELT_DOC_ENDPOINT,
                    params=params,
                    headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
                    timeout=transport.timeout_tuple(10.0, read_timeout),
                )
            except Exception as exc:
                is_timeout = isinstance(exc, requests.exceptions.Timeout)
                status = STATUS_TIMEOUT if is_timeout else STATUS_PROVIDER_UNAVAILABLE
                self._gate.record_outcome(status)
                result = self._result(
                    status,
                    started,
                    counters,
                    error="GDELT connection timed out."
                    if is_timeout
                    else "GDELT endpoint unreachable.",
                )
                return result

            code = int(getattr(response, "status_code", 0) or 0)
            if code != 200:
                failure, _ = self._classify_non_200_response(
                    response, code, attempt=0, max_attempts=1, started=started, counters=counters
                )
                result = failure or self._result(
                    STATUS_PROVIDER_UNAVAILABLE,
                    started,
                    counters,
                    error=f"GDELT server error (HTTP {code}).",
                    http_status=code,
                )
                return result

            parsed = self._parse_response(response, counters, cleaned_query)
            if isinstance(parsed, ProviderFetchResult):
                result = parsed
                return result

            articles, invalid, duplicates = parsed
            if articles:
                status = STATUS_SUCCESS
            elif invalid:
                status = STATUS_INVALID_RESPONSE
            else:
                status = STATUS_NO_RESULTS

            self._gate.record_outcome(status)
            result = self._result(
                status,
                started,
                counters,
                articles=articles,
                http_status=200,
                duplicates=duplicates,
                error=(
                    f"GDELT returned {invalid} record(s) that failed validation."
                    if status == STATUS_INVALID_RESPONSE
                    else None
                ),
            )
            if status == STATUS_SUCCESS:
                self._cache_result(cache_key, result)
            return result
        finally:
            if is_leader and inflight is not None:
                self._release_inflight(cache_key, inflight, result)

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _valid_timespan(value: str) -> bool:
        text = str(value).strip()
        if not _TIMESPAN_RE.match(text):
            return False
        number = int(re.match(r"^\d+", text).group(0))  # type: ignore[union-attr]
        return 1 <= number <= _MAX_TIMESPAN_NUMBER

    @staticmethod
    def _language_code(value: Optional[str]) -> str:
        text = str(value or "").strip()
        if not text:
            return "en"
        mapped = _LANGUAGE_CODES.get(text.lower())
        if mapped:
            return mapped
        lowered = text.lower()
        return lowered[:2] if len(lowered) >= 2 else "en"

    @staticmethod
    def _build_params(
        keyword: str,
        country: Optional[str],
        language: Optional[str],
        timespan: Optional[str],
        max_records: int,
    ) -> Dict[str, Any]:
        """Builds the parameter dict; the HTTP client percent-encodes it."""
        parts: List[str] = [f'"{keyword}"' if " " in keyword else keyword]
        if country:
            parts.append(f"sourcecountry:{str(country).strip()}")
        if language:
            parts.append(f"sourcelang:{str(language).strip()}")
        params: Dict[str, Any] = {
            "query": " ".join(parts),
            "mode": "artlist",
            "format": "json",
            "maxrecords": max_records,
        }
        if timespan:
            params["timespan"] = str(timespan).strip()
        return params

    def _backoff(self, attempt: int) -> float:
        """Exponential backoff with jitter, capped by the max cooldown."""
        base = self.retry_delay_seconds * (2**attempt)
        jittered = base + random.uniform(0, max(base * 0.25, 0.1))
        return min(jittered, max(self.max_cooldown_seconds, 1.0))

    def _wait_for_slot(self) -> Optional[Any]:
        """Blocks briefly for pacing; returns a refusal when the gate says no."""
        waited = 0.0
        budget = max(self.min_interval_seconds, 0.0) + 5.0
        while True:
            decision = self._gate.acquire()
            if decision.allowed:
                return None
            if decision.wait_seconds > 0 and waited < budget:
                pause = min(decision.wait_seconds, budget - waited)
                logger.info("Pacing GDELT request for %.2fs", pause)
                time.sleep(pause)
                waited += pause
                continue
            remaining = float(decision.cooldown_remaining_seconds or 0.0)
            if decision.circuit_state == "open":
                message = (
                    f"GDELT cooldown active ({remaining:.0f}s remaining). Circuit breaker engaged."
                )
            elif decision.circuit_state == "half_open":
                message = "GDELT recovery probe already in flight; refusing a concurrent request."
            else:
                message = decision.reason or "GDELT request refused by rate gate."
            return _Refusal(message=message, remaining=remaining)

    def _cached_result(self, cache_key: str) -> Optional[ProviderFetchResult]:
        if self.min_interval_seconds <= 0.0 or not cache_key:
            return None
        with self._class_lock:
            entry = self._query_cache.get(cache_key)
        if not entry:
            return None
        cached_at, result = entry
        if (time.time() - cached_at) >= self._cache_ttl:
            return None
        return result

    def _cache_result(self, cache_key: str, result: ProviderFetchResult) -> None:
        if self.min_interval_seconds <= 0.0 or not cache_key:
            return
        with self._class_lock:
            self._query_cache[cache_key] = (time.time(), result)

    def _acquire_inflight(self, cache_key: str) -> Tuple[Optional["_InFlightQuery"], bool]:
        if self.min_interval_seconds <= 0.0 or not cache_key:
            return None, False
        with self._class_lock:
            existing = self._in_flight.get(cache_key)
            if existing is not None:
                return existing, False
            created = _InFlightQuery()
            self._in_flight[cache_key] = created
            return created, True

    def _release_inflight(
        self,
        cache_key: str,
        inflight: "_InFlightQuery",
        result: Optional[ProviderFetchResult],
    ) -> None:
        inflight.result = result
        inflight.event.set()
        with self._class_lock:
            if self._in_flight.get(cache_key) is inflight:
                self._in_flight.pop(cache_key, None)

    def _parse_response(self, response: Any, counters: Dict[str, int], keyword: str) -> Any:
        """Returns ``(articles, invalid_count)`` or a finished failure result."""
        if transport.looks_like_html(response):
            self._gate.record_outcome(STATUS_INVALID_RESPONSE)
            return self._result(
                STATUS_INVALID_RESPONSE,
                None,
                counters,
                error="GDELT returned an HTML page instead of JSON.",
                http_status=200,
            )

        try:
            data = transport.read_bounded_json(response)
        except transport.ResponseTooLarge:
            self._gate.record_outcome(STATUS_INVALID_RESPONSE)
            return self._result(
                STATUS_INVALID_RESPONSE,
                None,
                counters,
                error="GDELT response exceeded the size limit.",
                http_status=200,
            )
        except ValueError:
            body_text = str(getattr(response, "text", "") or "").lower()
            if any(
                token in body_text
                for token in ("limit requests", "rate limit", "too many requests", "429")
            ):
                cooldown = self._gate.trip_progressive(reason="plain_text_rate_limit")
                return self._result(
                    STATUS_RATE_LIMITED,
                    None,
                    counters,
                    error=(
                        f"GDELT plain-text rate limit response. Circuit open for "
                        f"{int(cooldown)}s; no further requests until the cooldown expires."
                    ),
                    http_status=429,
                    cooldown=cooldown,
                )
            self._gate.record_outcome(STATUS_INVALID_RESPONSE)
            return self._result(
                STATUS_INVALID_RESPONSE,
                None,
                counters,
                error="GDELT response was not valid JSON.",
                http_status=200,
            )

        raw_articles = data.get("articles")
        if raw_articles is None:
            # A parsed object without "articles" is GDELT's no-match answer.
            return [], 0, 0
        if not isinstance(raw_articles, list):
            self._gate.record_outcome(STATUS_INVALID_RESPONSE)
            return self._result(
                STATUS_INVALID_RESPONSE,
                None,
                counters,
                error="GDELT 'articles' field was not a list.",
                http_status=200,
            )

        now_iso = datetime.now(timezone.utc).isoformat()
        normalized: List[NormalizedArticle] = []
        invalid = 0
        duplicates = 0
        used_ids: set[str] = set()

        for item in raw_articles:
            article = self._normalize_item(
                item,
                keyword=keyword,
                default_country="IN",
                now_iso=now_iso,
            )
            if article is None:
                invalid += 1
                continue
            if article.id in used_ids:
                # GDELT can repeat a URL inside one page; keep one record.
                duplicates += 1
                continue
            used_ids.add(article.id)
            normalized.append(article)

        counters["invalid"] = invalid
        counters["duplicates"] = duplicates
        return normalized, invalid, duplicates

    @staticmethod
    def _normalize_item(
        item: Any,
        keyword: str,
        default_country: Optional[str],
        now_iso: str,
    ) -> Optional[NormalizedArticle]:
        if not isinstance(item, dict):
            return None
        raw_url = str(item.get("url") or "").strip()
        title = str(item.get("title") or "").strip()
        if not raw_url or not title:
            return None
        url = canonicalize_url(raw_url)
        if not url:
            return None

        language = GdeltClient._language_code(item.get("language"))
        published_at = _parse_seendate(item.get("seendate"))
        publisher = str(item.get("domain") or "").strip() or "GDELT Source"

        metadata = dict(item)
        metadata.setdefault("discovery_profile", "default")
        metadata["provider"] = CANONICAL_GDELT_ID
        # GDELT reports the publisher domain. It is not a wire-service claim.
        metadata.setdefault("publisher_domain", publisher)

        return NormalizedArticle(
            id=generate_article_id(url, language=language, source_type="gdelt"),
            title=title,
            url=url,
            publisher=publisher,
            published_at=published_at,
            ingested_at=now_iso,
            source_type="gdelt",
            summary="",
            language=language,
            country=str(item.get("sourcecountry") or default_country or "IN"),
            query=keyword,
            raw_metadata=metadata,
        )

    @staticmethod
    def _result(
        status: str,
        started: Optional[float],
        counters: Dict[str, int],
        *,
        articles: Optional[List[NormalizedArticle]] = None,
        error: Optional[str] = None,
        http_status: Optional[int] = None,
        cooldown: float = 0.0,
        retry_after: Optional[float] = None,
        from_cache: bool = False,
        duplicates: int = 0,
    ) -> ProviderFetchResult:
        duration_ms = (time.perf_counter() - started) * 1000 if started is not None else 0.0
        return ProviderFetchResult(
            source_id=CANONICAL_GDELT_ID,
            source_name=CANONICAL_GDELT_NAME,
            source_type="gdelt",
            status=status,
            articles=articles or [],
            items_count=len(articles or []),
            duration_ms=duration_ms,
            error_message=error,
            http_status=http_status,
            requests_issued=counters.get("requests", 0),
            retries=counters.get("retries", 0),
            invalid_records=counters.get("invalid", 0),
            duplicate_records=duplicates,
            cooldown_remaining_seconds=round(float(cooldown or 0.0), 1),
            retry_after_seconds=retry_after,
            from_cache=from_cache,
        )


class _InFlightQuery:
    """Tracks an in-flight GDELT query so concurrent identical calls coalesce."""

    __slots__ = ("event", "result")

    def __init__(self) -> None:
        self.event = threading.Event()
        self.result: Optional[ProviderFetchResult] = None


class _Refusal:
    """Internal: a gate decision that says \"do not call the provider\"."""

    __slots__ = ("message", "remaining")

    def __init__(self, message: str, remaining: float = 0.0) -> None:
        self.message = message
        self.remaining = remaining


def _parse_seendate(value: Any) -> str:
    """Parses GDELT's ``YYYYMMDDTHHMMSSZ`` into ISO-8601 UTC.

    An unparseable value becomes an empty string; ``NormalizedArticle`` then
    records the raw text in metadata instead of inventing a timestamp.
    """
    text = str(value or "").strip()
    if not text:
        return ""
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y%m%dT%H%M%S", "%Y%m%d%H%M%S"):
        try:
            parsed = datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        return parsed.isoformat()
    return ""
