"""Standardized result and error models for NewsLens India ingestion providers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.models import NormalizedArticle

# Standardized source status taxonomy.
#
# Every status below is derived from an observed provider/transport outcome. A
# provider that was never contacted must never be reported as SUCCESS, and a
# provider that answered 401 must be distinguishable from one that is down.
STATUS_SUCCESS = "success"
STATUS_NO_RESULTS = "no_results"
STATUS_RATE_LIMITED = "rate_limited"
STATUS_TIMEOUT = "timeout"
STATUS_PROVIDER_UNAVAILABLE = "provider_unavailable"
STATUS_INVALID_RESPONSE = "invalid_response"
STATUS_DISABLED = "disabled"
STATUS_NOT_ATTEMPTED = "not_attempted"
STATUS_QUOTA_EXCEEDED = "quota_exceeded"
#: Credentials are present but the provider rejected them (HTTP 401).
#: Distinct from a provider outage so the UI can ask for a new key.
STATUS_AUTH_FAILED = "auth_failed"
#: Credentials are valid but lack permission for the endpoint (HTTP 403).
#: Kept separate from STATUS_AUTH_FAILED: rotating the key will not fix it.
STATUS_FORBIDDEN = "forbidden"
#: The provider returned a permanent request error (HTTP 400/422 etc.).
STATUS_INVALID_REQUEST = "invalid_request"
#: Our own circuit breaker refused the call; no upstream request was made.
STATUS_CIRCUIT_OPEN = "circuit_open"
#: The call was abandoned before completion (shutdown or cancelled request).
STATUS_CANCELLED = "cancelled"

VALID_PROVIDER_STATUSES = frozenset(
    {
        STATUS_SUCCESS,
        STATUS_NO_RESULTS,
        STATUS_RATE_LIMITED,
        STATUS_TIMEOUT,
        STATUS_PROVIDER_UNAVAILABLE,
        STATUS_INVALID_RESPONSE,
        STATUS_DISABLED,
        STATUS_NOT_ATTEMPTED,
        STATUS_QUOTA_EXCEEDED,
        STATUS_AUTH_FAILED,
        STATUS_FORBIDDEN,
        STATUS_INVALID_REQUEST,
        STATUS_CIRCUIT_OPEN,
        STATUS_CANCELLED,
    }
)

#: Statuses that represent a usable, parsed provider answer.
ANSWERED_STATUSES = frozenset({STATUS_SUCCESS, STATUS_NO_RESULTS})


class ProviderError(Exception):
    """Base exception for provider ingestion errors."""

    def __init__(
        self,
        message: str,
        provider: str,
        status: str = STATUS_PROVIDER_UNAVAILABLE,
        status_code: Optional[int] = None,
        retryable: bool = False,
        original_exception: Optional[BaseException] = None,
        sanitized_message: Optional[str] = None,
    ):
        super().__init__(message)
        self.provider = provider
        self.status = status if status in VALID_PROVIDER_STATUSES else STATUS_PROVIDER_UNAVAILABLE
        self.status_code = status_code
        self.retryable = retryable
        self.original_exception = original_exception
        self.sanitized_message = sanitized_message or self._sanitize(message)

    @staticmethod
    def _sanitize(msg: str) -> str:
        # Strip potential file paths, credentials, query parameters
        import re

        clean = re.sub(r"[C-Z]:\\[^\s]+", "[path]", str(msg))
        clean = re.sub(r"/(?:[a-zA-Z0-9_\-\.]+/)+[a-zA-Z0-9_\-\.]+", "[path]", clean)
        clean = re.sub(r"key=[^\s&]+", "key=[redacted]", clean)
        return clean.strip()[:200]


class ProviderRateLimitedError(ProviderError):
    """Raised when an ingestion provider responds with HTTP 429 / Rate Limited."""

    def __init__(
        self, message: str, provider: str, original_exception: Optional[BaseException] = None
    ):
        super().__init__(
            message=message,
            provider=provider,
            status=STATUS_RATE_LIMITED,
            status_code=429,
            retryable=False,
            original_exception=original_exception,
            sanitized_message=f"{provider} rate limit reached. Please wait before retrying.",
        )


class ProviderTimeoutError(ProviderError):
    """Raised when an ingestion request exceeds connect or read timeouts."""

    def __init__(
        self, message: str, provider: str, original_exception: Optional[BaseException] = None
    ):
        super().__init__(
            message=message,
            provider=provider,
            status=STATUS_TIMEOUT,
            status_code=None,
            retryable=True,
            original_exception=original_exception,
            sanitized_message=f"Connection to {provider} timed out.",
        )


class ProviderInvalidResponseError(ProviderError):
    """Raised when a provider returns invalid JSON, malformed XML, or oversized body."""

    def __init__(
        self, message: str, provider: str, original_exception: Optional[BaseException] = None
    ):
        super().__init__(
            message=message,
            provider=provider,
            status=STATUS_INVALID_RESPONSE,
            status_code=None,
            retryable=False,
            original_exception=original_exception,
            sanitized_message=f"Received invalid or malformed response from {provider}.",
        )


@dataclass
class ProviderFetchResult:
    """Canonical result object for an individual provider or feed fetch operation."""

    source_id: str
    source_name: str
    source_type: str  # 'gdelt' or 'rss'
    status: str  # One of VALID_PROVIDER_STATUSES
    articles: List[NormalizedArticle] = field(default_factory=list)
    items_count: int = 0
    duration_ms: float = 0.0
    error_message: Optional[str] = None
    last_attempt_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    http_status: Optional[int] = None
    new_items_inserted: int = 0

    # --- execution detail (never collapse a partial fetch into a boolean) ---
    #: Upstream HTTP requests actually issued, including retries and pages.
    requests_issued: int = 0
    #: Retries attempted after a transient failure.
    retries: int = 0
    pages_completed: int = 0
    failed_pages: int = 0
    #: True when some pages were retrieved and a later page failed. Articles are
    #: real and must be persisted, but the profile is not fully synchronized.
    partial: bool = False
    #: Records the provider returned that failed validation/normalization.
    invalid_records: int = 0
    #: Records already stored elsewhere (cross-provider duplicate).
    duplicate_records: int = 0
    #: Existing records whose content changed on this fetch.
    updated_records: int = 0
    #: Set when the adapter served the result from its short-lived cache and
    #: therefore issued no request in this call.
    from_cache: bool = False
    #: Seconds the provider asked us to wait / our gate is still honouring.
    cooldown_remaining_seconds: float = 0.0
    retry_after_seconds: Optional[float] = None

    def __post_init__(self):
        if self.articles and not self.items_count:
            self.items_count = len(self.articles)
        if self.status not in VALID_PROVIDER_STATUSES:
            self.status = STATUS_PROVIDER_UNAVAILABLE


@dataclass
class RefreshResult:
    """Canonical result object returned by NewsLensService ingestion refresh."""

    total_fetched: int
    new_stored: int
    duration_ms: float
    provider_results: Dict[str, ProviderFetchResult] = field(default_factory=dict)
    all_succeeded: bool = False
    all_failed: bool = False
    #: Existing articles whose stored content changed during this refresh.
    updated_stored: int = 0
    #: Records that were already stored (cross-provider/provider duplication).
    duplicates_seen: int = 0
    #: Durable execution id, when the refresh ran through the orchestrator.
    execution_id: Optional[str] = None
    #: Honest run-level state: success, success_empty, partial_success, failed...
    status: Optional[str] = None
    message: Optional[str] = None
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
