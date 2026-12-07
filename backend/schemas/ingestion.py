"""Pydantic schemas for Ingestion operations and triggers.

These are the wire contracts for provider health, execution history and refresh
outcomes. They deliberately expose *states* (``rate_limited``, ``auth_failed``,
``success_empty``) instead of a single boolean, and never carry credential
material: only ``credential_configured`` style booleans.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class IngestionRefreshRequest(BaseModel):
    source_type: Optional[str] = Field("rss", pattern="^(rss|gdelt|newsdata|all)$")
    profile: Optional[str] = Field(
        "india_publishers",
        pattern="^(india_publishers|global_latest|india_global_coverage|all)$",
    )
    max_pages: Optional[int] = Field(1, ge=1, le=5)


class ProviderHealth(BaseModel):
    """One provider's live operational state, derived from real executions."""

    provider_id: str
    provider_name: str
    source_type: str
    enabled: bool
    #: Credential *presence*, never the credential itself. ``None`` when the
    #: provider needs no key (RSS, GDELT).
    credential_configured: Optional[bool] = None
    status: str = "not_attempted"
    #: Stable error category (rate_limited, authentication_failed, ...).
    error_category: str = "none"
    error_message: Optional[str] = None
    last_attempt_at: Optional[str] = None
    last_success_at: Optional[str] = None
    last_http_status: Optional[int] = None
    last_latency_ms: Optional[float] = None
    last_items_fetched: int = 0
    last_inserted: int = 0
    #: Seconds remaining on an active cooldown, 0 when none.
    cooldown_remaining_seconds: float = 0.0
    circuit_state: str = "closed"


class IngestionExecutionSummary(BaseModel):
    """Terminal state of one execution, as persisted."""

    execution_id: str
    scope: str
    trigger: str
    status: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    duration_ms: float = 0.0
    providers_attempted: int = 0
    providers_failed: int = 0
    articles_received: int = 0
    articles_inserted: int = 0
    articles_updated: int = 0
    articles_duplicate: int = 0
    articles_invalid: int = 0
    message: Optional[str] = None


class ProviderQuotaState(BaseModel):
    """Application safety budget vs. observed usage.

    ``provider_reported_*`` fields stay ``None`` unless the provider itself told
    us a number; they are never inferred from our own counters.
    """

    provider_id: str
    application_daily_budget: Optional[int] = None
    application_rolling_15m_budget: Optional[int] = None
    usage_daily_requests: int = 0
    usage_rolling_15m: int = 0
    budget_exhausted: bool = False
    last_request_at: Optional[str] = None
    last_outcome: Optional[str] = None
    provider_reported_quota_remaining: Optional[int] = None
    provider_reported_quota_limit: Optional[int] = None
    note: Optional[str] = None


class IngestionStatusResponse(BaseModel):
    is_syncing: bool
    last_sync_timestamp: Optional[str]
    total_articles: int
    source_statuses: list[dict]
    quota: Optional[Dict[str, Any]] = None
    supported_profiles: List[str] = [
        "india_publishers",
        "global_latest",
        "india_global_coverage",
    ]
    #: Provider-level health, independent of the per-feed source_status rows.
    providers: List[ProviderHealth] = []
    #: Most recent executions, newest first.
    recent_executions: List[IngestionExecutionSummary] = []
    #: Application budget vs. provider-reported quota, kept separate.
    quotas: List[ProviderQuotaState] = []


class IngestionRefreshResponse(BaseModel):
    success: bool
    total_fetched: int
    new_stored: int
    duration_ms: float
    all_succeeded: bool
    all_failed: bool
    summary: Dict[str, str]
    discovery_profile: Optional[str] = None
    quota_telemetry: Optional[Dict[str, Any]] = None
    #: Run-level state: success | success_empty | partial_success | failed | cancelled
    status: Optional[str] = None
    execution_id: Optional[str] = None
    message: Optional[str] = None
    updated_stored: int = 0
    duplicates_seen: int = 0
    #: Per-provider detail including failures and partial pages.
    providers: List[Dict[str, Any]] = []


class IngestionRunDetail(BaseModel):
    execution_id: str
    scope: str
    trigger: str
    status: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    duration_ms: float = 0.0
    message: Optional[str] = None
    detail: Optional[Dict[str, Any]] = None
