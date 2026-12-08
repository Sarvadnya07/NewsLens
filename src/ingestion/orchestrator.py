"""Ingestion orchestration: one traceable, isolated, resumable execution.

Responsibilities
----------------
* Give every refresh a durable ``execution_id`` and refuse a second concurrent
  run for the same scope (checked atomically in SQLite, so it holds across
  worker processes).
* Run providers independently: one provider raising or timing out cannot abort
  the others, and the articles already fetched stay stored.
* Derive an honest run status (``success`` / ``success_empty`` /
  ``partial_success`` / ``failed`` / ``cancelled``) from the individual provider
  outcomes rather than from a boolean.
* Persist the execution and its per-provider detail, and mark abandoned RUNNING
  rows as ``interrupted`` instead of leaving them looking successful.

Provider adapters keep their own request policy. This module never inspects
provider payloads; it consumes :class:`ProviderFetchResult` values.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, List, Optional

from src.ingestion.contracts import (
    IngestionExecution,
    ProviderRunResult,
    RunStatus,
)
from src.ingestion.models import (
    STATUS_CANCELLED,
    STATUS_DISABLED,
    STATUS_NOT_ATTEMPTED,
    ProviderFetchResult,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from src.storage.database import DatabaseManager

logger = logging.getLogger(__name__)


class IngestionAlreadyRunning(RuntimeError):
    """Raised when a refresh is requested while the same scope is in flight."""

    def __init__(self, scope: str, execution_id: Optional[str] = None) -> None:
        self.scope = scope
        self.execution_id = execution_id
        super().__init__(
            f"An ingestion run for scope '{scope}' is already in progress"
            + (f" (execution {execution_id})." if execution_id else ".")
        )


@dataclass
class ProviderJob:
    """One unit of ingestion work handed to the orchestrator.

    ``fetch`` performs the network call *and* its own persistence/telemetry, so
    provider-specific behaviour (pagination, quotas, conditional requests) stays
    inside the adapter. The orchestrator only needs the resulting
    ``ProviderFetchResult``.
    """

    provider_id: str
    provider_name: str
    source_type: str
    fetch: Callable[[], ProviderFetchResult]
    profile: str = "default"
    enabled: bool = True
    configured: bool = True

    def describe_disabled(self) -> ProviderFetchResult:
        return ProviderFetchResult(
            source_id=self.provider_id,
            source_name=self.provider_name,
            source_type=self.source_type,
            status=STATUS_DISABLED,
            error_message=f"{self.provider_name} is disabled by configuration.",
        )

    def describe_unconfigured(self) -> ProviderFetchResult:
        return ProviderFetchResult(
            source_id=self.provider_id,
            source_name=self.provider_name,
            source_type=self.source_type,
            status=STATUS_NOT_ATTEMPTED,
            error_message=f"{self.provider_name} has no usable credentials.",
        )


@dataclass
class _JobOutcome:
    job: ProviderJob
    result: Optional[ProviderFetchResult] = None
    error: Optional[str] = None
    latency_ms: float = 0.0


class IngestionOrchestrator:
    """Runs provider jobs under one persisted execution."""

    def __init__(
        self,
        db: Optional["DatabaseManager"] = None,
        trigger: str = "api",
        stale_run_seconds: float = 1800.0,
    ) -> None:
        self.db = db
        self.trigger = trigger
        self.stale_run_seconds = stale_run_seconds
        self._cancel_event = threading.Event()

    # -- cancellation --------------------------------------------------------

    def cancel(self) -> None:
        """Requests cancellation; providers already running finish their call."""
        self._cancel_event.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel_event.is_set()

    # -- main entry point ----------------------------------------------------

    def run(
        self,
        scope: str,
        jobs: List[ProviderJob],
        execution_id: Optional[str] = None,
    ) -> IngestionExecution:
        execution = IngestionExecution(
            execution_id=execution_id or uuid.uuid4().hex,
            scope=scope,
            trigger=self.trigger,
            status=RunStatus.RUNNING,
        )
        started = time.perf_counter()

        if self.db is not None:
            claimed = self.db.claim_ingestion_run(
                execution_id=execution.execution_id,
                scope=scope,
                trigger=self.trigger,
                stale_after_seconds=self.stale_run_seconds,
            )
            if not claimed:
                raise IngestionAlreadyRunning(scope)

        logger.info(
            "Ingestion execution %s started for scope '%s' (%d provider job(s))",
            execution.execution_id,
            scope,
            len(jobs),
        )

        outcomes: List[_JobOutcome] = []
        try:
            for job in jobs:
                if self.cancelled:
                    break
                outcomes.append(self._run_job(job))
        except Exception:  # pragma: no cover - orchestrator must always finalize
            logger.exception("Orchestrator failed mid-run; finalizing honestly")
            raise
        finally:
            execution.duration_ms = (time.perf_counter() - started) * 1000
            for outcome in outcomes:
                execution.provider_results.append(self._to_run_result(outcome))
            self._append_unattempted(jobs, outcomes, execution)

            if self.cancelled and not execution.provider_results:
                execution.status = RunStatus.CANCELLED
                execution.message = "Cancelled before any provider was contacted."
            else:
                execution.finalize()
                if self.cancelled:
                    execution.status = RunStatus.CANCELLED
                    execution.message = (
                        f"Cancelled after {len(outcomes)} provider(s); stored results were kept."
                    )

            if self.db is not None:
                try:
                    self.db.finish_ingestion_run(execution)
                except Exception:  # pragma: no cover - history must not break a run
                    logger.warning(
                        "Failed to persist execution %s", execution.execution_id, exc_info=True
                    )

            logger.info(
                "Ingestion execution %s finished: %s (%d inserted, %d duplicates)",
                execution.execution_id,
                execution.status.value,
                execution.total_inserted,
                execution.total_duplicates,
            )

        return execution

    # -- internals -----------------------------------------------------------

    def _run_job(self, job: ProviderJob) -> _JobOutcome:
        started = time.perf_counter()
        if not job.enabled:
            return _JobOutcome(job=job, result=job.describe_disabled())
        if not job.configured:
            return _JobOutcome(job=job, result=job.describe_unconfigured())

        try:
            result = job.fetch()
        except Exception as exc:
            # Failure isolation: log the type only (messages can embed URLs),
            # and let sibling providers continue.
            logger.warning(
                "Provider %s raised %s during ingestion", job.provider_id, type(exc).__name__
            )
            return _JobOutcome(
                job=job,
                error=f"{job.provider_name} failed unexpectedly ({type(exc).__name__}).",
                latency_ms=(time.perf_counter() - started) * 1000,
            )

        return _JobOutcome(
            job=job,
            result=result,
            latency_ms=(time.perf_counter() - started) * 1000,
        )

    @staticmethod
    def _to_run_result(outcome: _JobOutcome) -> ProviderRunResult:
        job = outcome.job
        run = ProviderRunResult(
            provider_id=job.provider_id,
            provider_name=job.provider_name,
            source_type=job.source_type,
            profile=job.profile,
            enabled=job.enabled,
            configured=job.configured,
            latency_ms=outcome.latency_ms,
        )

        result = outcome.result
        if result is None:
            # The adapter raised: it *was* attempted and it failed. Reporting it as
            # unattempted would let the run look successful.
            run.attempted = True
            return run.finalize("provider_unavailable", outcome.error)

        run.attempted = result.status not in (STATUS_DISABLED, STATUS_NOT_ATTEMPTED)
        run.http_status = result.http_status
        run.requests_issued = result.requests_issued
        run.retries = result.retries
        run.pages_completed = result.pages_completed
        run.failed_pages = result.failed_pages
        run.cooldown_remaining_seconds = result.cooldown_remaining_seconds
        run.articles_received = result.items_count
        run.articles_accepted = result.new_items_inserted + result.duplicate_records
        run.inserted = result.new_items_inserted
        run.updated = result.updated_records
        run.duplicates = result.duplicate_records
        run.invalid_records = result.invalid_records
        if result.duration_ms:
            run.latency_ms = result.duration_ms

        status = result.status
        message = result.error_message
        if result.partial:
            # Pages were retrieved and stored; the profile is not complete, so
            # the provider must not be reported as fully successful.
            run.articles_accepted = max(run.articles_accepted, result.items_count)
            run.inserted = max(run.inserted, result.new_items_inserted)
            run.partial = True
        return run.finalize(status, message)

    @staticmethod
    def _append_unattempted(
        jobs: List[ProviderJob],
        outcomes: List[_JobOutcome],
        execution: IngestionExecution,
    ) -> None:
        """Cancelled jobs are reported as cancelled, never silently dropped."""
        done = {outcome.job.provider_id for outcome in outcomes}
        for job in jobs:
            if job.provider_id in done:
                continue
            execution.provider_results.append(
                ProviderRunResult(
                    provider_id=job.provider_id,
                    provider_name=job.provider_name,
                    source_type=job.source_type,
                    profile=job.profile,
                    enabled=job.enabled,
                    configured=job.configured,
                    attempted=False,
                ).finalize(STATUS_CANCELLED, "Not attempted: the execution was cancelled.")
            )
