"""Typed ingestion execution contracts.

These types are the single vocabulary shared by provider adapters, the
orchestrator, persistence and the API layer. They exist so that an ingestion
run can never be summarised by a bare ``success: bool``: a run that stored 40
articles from three feeds and hit a provider cooldown is a *partial success*
with per-provider causes, and that distinction has to survive all the way to
the UI.

Nothing here performs I/O; this module is importable everywhere.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from src.ingestion.models import (
    STATUS_AUTH_FAILED,
    STATUS_CANCELLED,
    STATUS_CIRCUIT_OPEN,
    STATUS_DISABLED,
    STATUS_FORBIDDEN,
    STATUS_INVALID_REQUEST,
    STATUS_INVALID_RESPONSE,
    STATUS_NO_RESULTS,
    STATUS_NOT_ATTEMPTED,
    STATUS_PROVIDER_UNAVAILABLE,
    STATUS_QUOTA_EXCEEDED,
    STATUS_RATE_LIMITED,
    STATUS_SUCCESS,
    STATUS_TIMEOUT,
)

#: Statuses that mean "the provider answered and we understood it".
ANSWERED_STATUSES = frozenset({STATUS_SUCCESS, STATUS_NO_RESULTS})
#: Statuses that mean "we never usefully contacted the provider".
UNCONTACTED_STATUSES = frozenset({STATUS_DISABLED, STATUS_NOT_ATTEMPTED, STATUS_CIRCUIT_OPEN})
#: Statuses that indicate a provider-side or transport-side failure.
FAILURE_STATUSES = frozenset(
    {
        STATUS_RATE_LIMITED,
        STATUS_QUOTA_EXCEEDED,
        STATUS_TIMEOUT,
        STATUS_PROVIDER_UNAVAILABLE,
        STATUS_INVALID_RESPONSE,
        STATUS_AUTH_FAILED,
        STATUS_CANCELLED,
        STATUS_FORBIDDEN,
        STATUS_INVALID_REQUEST,
    }
)

#: Statuses that mean the provider answered but refused this particular request.
REJECTED_STATUSES = frozenset({STATUS_INVALID_REQUEST, STATUS_FORBIDDEN})

# Explicit Standardized Failure Categories (Prompt 10 Phase 3)
CATEGORY_NONE = "none"
CATEGORY_CONFIG_ERROR = "configuration_error"
CATEGORY_MISSING_CREDENTIALS = "missing_credentials"
CATEGORY_AUTH_ERROR = "authentication_error"
CATEGORY_AUTHZ_ERROR = "authorization_error"
CATEGORY_DNS_ERROR = "dns_error"
CATEGORY_CONNECTION_ERROR = "connection_error"
CATEGORY_TLS_ERROR = "tls_error"
CATEGORY_TIMEOUT = "timeout"
CATEGORY_RATE_LIMITED = "rate_limited"
CATEGORY_PROVIDER_UNAVAILABLE = "provider_unavailable"
CATEGORY_HTTP_ERROR = "http_error"
CATEGORY_INVALID_RESPONSE = "invalid_response"
CATEGORY_SCHEMA_ERROR = "schema_error"
CATEGORY_NORMALIZATION_ERROR = "normalization_error"
CATEGORY_PERSISTENCE_ERROR = "persistence_error"
CATEGORY_BUDGET_EXHAUSTED = "budget_exhausted"
CATEGORY_UNKNOWN = "unknown"

#: Stable, user-facing error categories. Persisted in telemetry and returned by
#: the API, so they must not change casually.
ERROR_CATEGORIES = (
    "none",
    "network_error",
    "timeout",
    "rate_limited",
    "quota_exhausted",
    "budget_exhausted",
    "authentication_failed",
    "authentication_error",
    "authorization_error",
    "missing_credentials",
    "configuration_error",
    "dns_error",
    "connection_error",
    "tls_error",
    "http_error",
    "schema_error",
    "normalization_error",
    "persistence_error",
    "forbidden",
    "invalid_request",
    "provider_error",
    "provider_unavailable",
    "invalid_response",
    "circuit_open",
    "not_configured",
    "disabled",
    "cancelled",
    "internal_error",
    "unknown",
)


class RunStatus(str, Enum):
    """Lifecycle state of one ingestion execution."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCESS = "success"
    SUCCESS_EMPTY = "success_empty"
    PARTIAL_SUCCESS = "partial_success"
    FAILED = "failed"
    CANCELLED = "cancelled"
    #: A run that was still RUNNING when the process stopped. Never reported as
    #: success: the work may or may not have completed.
    INTERRUPTED = "interrupted"

    @property
    def is_terminal(self) -> bool:
        return self not in (RunStatus.QUEUED, RunStatus.RUNNING)


def error_category_for_status(status: str) -> str:
    """Maps a provider status constant onto a stable error category."""
    return {
        STATUS_SUCCESS: CATEGORY_NONE,
        STATUS_NO_RESULTS: CATEGORY_NONE,
        STATUS_TIMEOUT: CATEGORY_TIMEOUT,
        STATUS_RATE_LIMITED: CATEGORY_RATE_LIMITED,
        STATUS_QUOTA_EXCEEDED: CATEGORY_BUDGET_EXHAUSTED,
        STATUS_AUTH_FAILED: CATEGORY_AUTH_ERROR,
        STATUS_FORBIDDEN: CATEGORY_AUTHZ_ERROR,
        STATUS_INVALID_REQUEST: "invalid_request",
        STATUS_CANCELLED: "cancelled",
        STATUS_PROVIDER_UNAVAILABLE: CATEGORY_PROVIDER_UNAVAILABLE,
        STATUS_INVALID_RESPONSE: CATEGORY_INVALID_RESPONSE,
        STATUS_CIRCUIT_OPEN: "circuit_open",
        STATUS_DISABLED: "disabled",
        STATUS_NOT_ATTEMPTED: CATEGORY_MISSING_CREDENTIALS,
    }.get(status, CATEGORY_PROVIDER_UNAVAILABLE)


@dataclass
class PersistenceResult:
    """Outcome of persisting one batch of normalized articles.

    ``duplicates`` counts records whose canonical identity already existed.
    They are recorded as discovery events for the discovering provider, so the
    article is not lost and corroboration cannot be inferred from the count.
    """

    received: int = 0
    inserted: int = 0
    updated: int = 0
    duplicates: int = 0
    invalid: int = 0
    execution_id: Optional[str] = None
    #: Sanitized, per-record write failures. Never contains provider payloads.
    errors: List[str] = field(default_factory=list)

    @property
    def accepted(self) -> int:
        return self.inserted + self.updated

    def to_dict(self) -> Dict[str, Any]:
        return {
            "received": self.received,
            "inserted": self.inserted,
            "updated": self.updated,
            "duplicates": self.duplicates,
            "invalid": self.invalid,
            "accepted": self.accepted,
            "execution_id": self.execution_id,
            "errors": list(self.errors),
        }


@dataclass
class ProviderRunResult:
    """What one provider did during one execution.

    Intentionally verbose: every field here answers a question an operator asks
    when a sync "worked but produced nothing".
    """

    provider_id: str
    provider_name: str
    source_type: str
    profile: str = "default"

    enabled: bool = True
    configured: bool = True
    attempted: bool = False

    status: str = STATUS_NOT_ATTEMPTED  # one of src.ingestion.models statuses
    error_category: str = "none"
    error_message: Optional[str] = None

    http_status: Optional[int] = None
    requests_issued: int = 0
    retries: int = 0
    pages_completed: int = 0
    failed_pages: int = 0
    cooldown_remaining_seconds: float = 0.0

    articles_received: int = 0
    articles_accepted: int = 0
    inserted: int = 0
    updated: int = 0
    duplicates: int = 0
    invalid_records: int = 0

    #: Some pages succeeded and a later page failed. Articles are real, but this
    #: provider did not complete its profile.
    partial: bool = False

    latency_ms: float = 0.0
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    finished_at: Optional[str] = None

    def finalize(self, status: str, error_message: Optional[str] = None) -> "ProviderRunResult":
        """Closes the record, deriving the error category from the status."""
        self.status = status
        self.error_category = error_category_for_status(status)
        if error_message:
            self.error_message = error_message
        self.finished_at = datetime.now(timezone.utc).isoformat()
        return self

    @property
    def answered(self) -> bool:
        return self.status in ANSWERED_STATUSES

    @property
    def produced(self) -> bool:
        return self.articles_accepted > 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "provider_name": self.provider_name,
            "source_type": self.source_type,
            "profile": self.profile,
            "enabled": self.enabled,
            "configured": self.configured,
            "attempted": self.attempted,
            "status": self.status,
            "error_category": self.error_category,
            "error_message": self.error_message,
            "http_status": self.http_status,
            "requests_issued": self.requests_issued,
            "retries": self.retries,
            "pages_completed": self.pages_completed,
            "failed_pages": self.failed_pages,
            "cooldown_remaining_seconds": round(self.cooldown_remaining_seconds, 1),
            "articles_received": self.articles_received,
            "articles_accepted": self.articles_accepted,
            "inserted": self.inserted,
            "updated": self.updated,
            "duplicates": self.duplicates,
            "invalid_records": self.invalid_records,
            "partial": self.partial,
            "latency_ms": round(self.latency_ms, 1),
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


@dataclass
class IngestionExecution:
    """A complete, traceable ingestion run."""

    execution_id: str
    scope: str  # "all" | "rss" | "gdelt" | "newsdata" | "provider:<id>"
    trigger: str = "api"  # "api" | "manual" | "scheduled"
    status: RunStatus = RunStatus.RUNNING
    provider_results: List[ProviderRunResult] = field(default_factory=list)
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    finished_at: Optional[str] = None
    duration_ms: float = 0.0
    message: Optional[str] = None

    # --- derived aggregates -------------------------------------------------

    @property
    def total_received(self) -> int:
        return sum(r.articles_received for r in self.provider_results)

    @property
    def total_inserted(self) -> int:
        return sum(r.inserted for r in self.provider_results)

    @property
    def total_updated(self) -> int:
        return sum(r.updated for r in self.provider_results)

    @property
    def total_duplicates(self) -> int:
        return sum(r.duplicates for r in self.provider_results)

    @property
    def total_invalid(self) -> int:
        return sum(r.invalid_records for r in self.provider_results)

    @property
    def failed_providers(self) -> List[str]:
        return [r.provider_name for r in self.provider_results if r.status in FAILURE_STATUSES]

    def derive_status(self) -> RunStatus:
        """Derives the run status from its provider results.

        Deliberately conservative:
        * no provider attempted  -> FAILED (nothing happened, do not claim success)
        * all attempted providers failed -> FAILED
        * some failed, some answered -> PARTIAL_SUCCESS
        * all answered, nothing stored -> SUCCESS_EMPTY
        * all answered, something stored -> SUCCESS
        """
        attempted = [r for r in self.provider_results if r.attempted]
        if not attempted:
            return RunStatus.FAILED

        # A partial provider did answer (and its articles were stored), so it
        # counts as answered — just not as a complete synchronization.
        answered = [r for r in attempted if r.answered or r.partial]
        failed = [r for r in attempted if r.status in FAILURE_STATUSES and not r.partial]

        if not answered:
            return RunStatus.FAILED
        if failed or any(r.partial for r in answered):
            return RunStatus.PARTIAL_SUCCESS
        if self.total_inserted == 0 and self.total_updated == 0:
            return RunStatus.SUCCESS_EMPTY
        return RunStatus.SUCCESS

    def finalize(self) -> "IngestionExecution":
        self.status = self.derive_status()
        self.finished_at = datetime.now(timezone.utc).isoformat()
        attempted = [r for r in self.provider_results if r.attempted]
        if self.status is RunStatus.FAILED:
            failing = sorted({r.error_category for r in attempted if r.error_category != "none"})
            self.message = "No provider produced an answer. " + (
                f"Causes: {', '.join(failing)}." if failing else "No provider was attempted."
            )
        elif self.status is RunStatus.PARTIAL_SUCCESS:
            self.message = (
                f"{len(attempted) - len(self.failed_providers)} of {len(attempted)} providers "
                f"answered; failed: {', '.join(self.failed_providers)}."
            )
        elif self.status is RunStatus.SUCCESS_EMPTY:
            self.message = "All contacted providers answered with no new articles."
        else:
            self.message = (
                f"Stored {self.total_inserted} new and {self.total_updated} updated articles."
            )
        return self

    def to_dict(self) -> Dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "scope": self.scope,
            "trigger": self.trigger,
            "status": self.status.value,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_ms": round(self.duration_ms, 1),
            "message": self.message,
            "totals": {
                "received": self.total_received,
                "inserted": self.total_inserted,
                "updated": self.total_updated,
                "duplicates": self.total_duplicates,
                "invalid": self.total_invalid,
                "providers_attempted": sum(1 for r in self.provider_results if r.attempted),
                "providers_failed": len(self.failed_providers),
            },
            "providers": [r.to_dict() for r in self.provider_results],
        }
