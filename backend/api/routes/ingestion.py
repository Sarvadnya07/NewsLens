"""Ingestion control and synchronization API routes."""

import time
from typing import Iterator

from fastapi import APIRouter, Depends, Request

from backend.api.dependencies import get_news_service
from backend.api.errors import NewsLensAPIException
from backend.config import settings
from backend.schemas.common import APIResponse
from backend.schemas.ingestion import (
    IngestionExecutionSummary,
    IngestionRefreshRequest,
    IngestionRefreshResponse,
    IngestionRunDetail,
    IngestionStatusResponse,
    ProviderHealth,
    ProviderQuotaState,
)
from src.ingestion.contracts import error_category_for_status
from src.ingestion.models import RefreshResult
from src.ingestion.orchestrator import IngestionAlreadyRunning
from src.services.news_service import NewsLensService

router = APIRouter(prefix="/ingestion", tags=["Ingestion"])


def _runtime_state(service: NewsLensService, provider_id: str) -> dict:
    """Durable pacing/circuit state, or an empty mapping when unavailable."""
    try:
        return service.db.get_provider_runtime_state(provider_id) or {}
    except Exception:  # pragma: no cover - diagnostics must not fail the endpoint
        return {}


def _cooldown_remaining(state: dict) -> float:
    raw = state.get("circuit_until")
    if not raw or str(state.get("circuit_state") or "closed") != "open":
        return 0.0
    from datetime import datetime, timezone

    try:
        until = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    return max((until - datetime.now(timezone.utc)).total_seconds(), 0.0)


def _build_provider_health(service: NewsLensService) -> list[ProviderHealth]:
    """Real provider health, assembled from stored telemetry only."""
    from src.ingestion.registry import CANONICAL_GDELT_ID, CANONICAL_NEWSDATA_ID
    from src.ingestion.rss import AUTHORITATIVE_FEEDS

    health: list[ProviderHealth] = []

    def _from_status(
        provider_id: str,
        provider_name: str,
        source_type: str,
        enabled: bool,
        credential: object,
    ) -> ProviderHealth:
        row = service.db.get_source_status(provider_name) or {}
        state = _runtime_state(service, provider_id)
        status = str(row.get("last_attempt_status") or row.get("status") or "not_attempted")
        return ProviderHealth(
            provider_id=provider_id,
            provider_name=provider_name,
            source_type=source_type,
            enabled=enabled,
            credential_configured=credential,  # type: ignore[arg-type]
            status=status,
            error_category=error_category_for_status(status),
            error_message=row.get("error_message"),
            last_attempt_at=row.get("last_attempt_at") or row.get("last_refresh_at"),
            last_success_at=row.get("last_successful_refresh_at"),
            last_http_status=row.get("last_http_status"),
            last_latency_ms=row.get("last_latency_ms"),
            last_items_fetched=int(row.get("items_fetched") or 0),
            last_inserted=int(row.get("new_items_inserted") or 0),
            cooldown_remaining_seconds=round(_cooldown_remaining(state), 1),
            circuit_state=str(state.get("circuit_state") or "closed"),
        )

    from src.ingestion.registry import CANONICAL_GDELT_NAME, CANONICAL_NEWSDATA_NAME

    health.append(
        _from_status(
            CANONICAL_GDELT_ID,
            CANONICAL_GDELT_NAME,
            "gdelt",
            bool(service.gdelt.enabled),
            None,
        )
    )
    health.append(
        _from_status(
            CANONICAL_NEWSDATA_ID,
            CANONICAL_NEWSDATA_NAME,
            "newsdata",
            True,
            service.newsdata.is_configured,
        )
    )
    for feed in AUTHORITATIVE_FEEDS:
        health.append(_from_status(feed.source_id, feed.display_name, "rss", feed.enabled, None))
    return health


def _build_quotas(service: NewsLensService) -> list[ProviderQuotaState]:
    """Application budget vs. observed usage, never presented as provider quota."""
    data = service.get_newsdata_quota()
    return [
        ProviderQuotaState(
            provider_id="newsdata_io",
            application_daily_budget=data.get("daily_requests_budget"),
            application_rolling_15m_budget=data.get("rolling_15m_budget"),
            usage_daily_requests=int(data.get("daily_requests_used") or 0),
            usage_rolling_15m=int(data.get("rolling_15m_used") or 0),
            budget_exhausted=bool(data.get("is_exhausted")),
            last_request_at=data.get("last_request_at"),
            last_outcome=data.get("last_outcome"),
            provider_reported_quota_remaining=None,
            provider_reported_quota_limit=None,
            note=(
                "Application safety budget enforced by NewsLens. The provider's own "
                "account quota is not reported by the API and is not inferred here."
            ),
        )
    ]


def _admin_gate(request: Request) -> bool:
    """Authorization gate for every ingestion trigger.

    Delegates to the centralized policy in ``backend.main`` (imported lazily
    because ``backend.main`` includes this router).

    Security note: this endpoint fans out to upstream providers and writes to the
    database, so it must never be reachable unauthenticated in production. An
    earlier build returned ``True`` whenever ``REQUIRE_ADMIN_AUTH_FOR_INGESTION``
    was unset — which it is by default — leaving the trigger open in every
    environment. Now the flag only decides *which* policy applies;
    ``verify_admin_access`` still refuses production callers without an
    ``ADMIN_API_KEY`` and permits the unauthenticated bypass only for loopback
    clients outside production.
    """
    from backend.main import (
        ingestion_enforcement_enabled,
        verify_admin_access,
        verify_ingestion_access,
    )

    if bool(getattr(settings, "REQUIRE_ADMIN_AUTH_FOR_INGESTION", False)):
        return verify_ingestion_access(request)
    return verify_admin_access(request)


def _refresh_slot() -> Iterator[None]:
    """Rejects a concurrent ingestion refresh instead of stacking provider fan-outs.

    Imported lazily because ``backend.main`` includes this router.
    """
    from backend.main import refresh_coordinator

    key = "ingestion:refresh"
    if not refresh_coordinator.try_start(key):
        raise NewsLensAPIException(
            code="CONFLICT",
            message="A refresh is already running. Wait for it to finish before retrying.",
            status_code=409,
        )
    try:
        yield
    finally:
        refresh_coordinator.finish(key)


@router.get("/status", response_model=APIResponse[IngestionStatusResponse])
def get_ingestion_status(service: NewsLensService = Depends(get_news_service)):
    """Returns current synchronization status, timestamps, and active feeds."""
    statuses = service.get_source_statuses()
    total = service.db.get_article_count()

    last_sync = None
    if statuses:
        dates = [str(s["last_refresh_at"]) for s in statuses if s.get("last_refresh_at")]
        if dates:
            last_sync = max(dates)

    quota_data = service.get_newsdata_quota()

    try:
        recent_runs = service.db.list_ingestion_runs(limit=10)
    except Exception:  # pragma: no cover - history is additive telemetry
        recent_runs = []

    is_syncing = any(str(run.get("status")) in ("queued", "running") for run in recent_runs)

    return APIResponse(
        data=IngestionStatusResponse(
            is_syncing=is_syncing,
            last_sync_timestamp=last_sync,
            total_articles=total,
            source_statuses=statuses,
            quota=quota_data,
            providers=_build_provider_health(service),
            recent_executions=[
                IngestionExecutionSummary(
                    execution_id=str(run.get("execution_id")),
                    scope=str(run.get("scope")),
                    trigger=str(run.get("trigger") or "api"),
                    status=str(run.get("status")),
                    started_at=run.get("started_at"),
                    finished_at=run.get("finished_at"),
                    duration_ms=float(run.get("duration_ms") or 0.0),
                    providers_attempted=int(run.get("providers_attempted") or 0),
                    providers_failed=int(run.get("providers_failed") or 0),
                    articles_received=int(run.get("articles_received") or 0),
                    articles_inserted=int(run.get("articles_inserted") or 0),
                    articles_updated=int(run.get("articles_updated") or 0),
                    articles_duplicate=int(run.get("articles_duplicate") or 0),
                    articles_invalid=int(run.get("articles_invalid") or 0),
                    message=run.get("message"),
                )
                for run in recent_runs
            ],
            quotas=_build_quotas(service),
        )
    )


@router.get("/runs", response_model=APIResponse[list[IngestionExecutionSummary]])
def list_ingestion_runs(
    limit: int = 20,
    scope: str | None = None,
    service: NewsLensService = Depends(get_news_service),
):
    """Returns persisted ingestion executions, newest first."""
    if limit < 1 or limit > 100:
        raise NewsLensAPIException(
            code="VALIDATION_ERROR",
            message="limit must be between 1 and 100.",
            status_code=422,
        )
    runs = service.db.list_ingestion_runs(limit=limit, scope=scope)
    return APIResponse(
        data=[
            IngestionExecutionSummary(
                execution_id=str(run.get("execution_id")),
                scope=str(run.get("scope")),
                trigger=str(run.get("trigger") or "api"),
                status=str(run.get("status")),
                started_at=run.get("started_at"),
                finished_at=run.get("finished_at"),
                duration_ms=float(run.get("duration_ms") or 0.0),
                providers_attempted=int(run.get("providers_attempted") or 0),
                providers_failed=int(run.get("providers_failed") or 0),
                articles_received=int(run.get("articles_received") or 0),
                articles_inserted=int(run.get("articles_inserted") or 0),
                articles_updated=int(run.get("articles_updated") or 0),
                articles_duplicate=int(run.get("articles_duplicate") or 0),
                articles_invalid=int(run.get("articles_invalid") or 0),
                message=run.get("message"),
            )
            for run in runs
        ]
    )


@router.get("/runs/{execution_id}", response_model=APIResponse[IngestionRunDetail])
def get_ingestion_run(
    execution_id: str,
    service: NewsLensService = Depends(get_news_service),
):
    """Returns one execution with its per-provider detail."""
    run = service.db.get_ingestion_run(execution_id)
    if run is None:
        raise NewsLensAPIException(
            code="NOT_FOUND",
            message="Ingestion execution not found.",
            status_code=404,
        )
    return APIResponse(
        data=IngestionRunDetail(
            execution_id=str(run.get("execution_id")),
            scope=str(run.get("scope")),
            trigger=str(run.get("trigger") or "api"),
            status=str(run.get("status")),
            started_at=run.get("started_at"),
            finished_at=run.get("finished_at"),
            duration_ms=float(run.get("duration_ms") or 0.0),
            message=run.get("message"),
            detail=run.get("detail"),
        )
    )


@router.post("/refresh", response_model=APIResponse[IngestionRefreshResponse])
def trigger_refresh(
    request: Request,
    payload: IngestionRefreshRequest = IngestionRefreshRequest.model_validate({}),
    service: NewsLensService = Depends(get_news_service),
    _authorized: bool = Depends(_admin_gate),
    _slot: None = Depends(_refresh_slot),
):
    """Executes live synchronization from verified Indian news feeds.

    Triggers upstream provider requests, so it is gated by the administrative
    policy whenever ``REQUIRE_ADMIN_AUTH_FOR_INGESTION`` is enabled and rate
    limited once enforcement is on. See ``docs/API.md``.
    """
    from backend.main import enforce_rate_limit, ingestion_enforcement_enabled

    if ingestion_enforcement_enabled():
        enforce_rate_limit(request, scope="ingestion:refresh")

    start = time.perf_counter()
    req_type = (payload.source_type or "rss").strip().lower()
    profile_used = payload.profile or "india_publishers"

    if req_type == "all":
        try:
            refresh_res = service.refresh_all()
        except IngestionAlreadyRunning as exc:
            # The orchestrator holds a durable claim: a second concurrent refresh
            # is a conflict, not a silent duplicate fan-out.
            raise NewsLensAPIException(
                code="CONFLICT",
                message=str(exc),
                status_code=409,
            ) from exc
    elif req_type == "gdelt":
        gdelt_res = service.refresh_gdelt()
        refresh_res = RefreshResult(
            total_fetched=gdelt_res.items_count,
            new_stored=gdelt_res.new_items_inserted,
            duration_ms=gdelt_res.duration_ms,
            provider_results={gdelt_res.source_name: gdelt_res},
            all_succeeded=(gdelt_res.status == "success"),
            all_failed=(gdelt_res.status != "success"),
        )
    elif req_type == "newsdata":
        nd_res = service.refresh_newsdata(
            profile=profile_used,
            max_pages=payload.max_pages or 1,
        )
        refresh_res = RefreshResult(
            total_fetched=nd_res.items_count,
            new_stored=nd_res.new_items_inserted,
            duration_ms=nd_res.duration_ms,
            provider_results={nd_res.source_name: nd_res},
            all_succeeded=(nd_res.status == "success"),
            all_failed=(nd_res.status != "success"),
        )
    else:
        refresh_res = service.refresh_rss_feeds()

    duration = (time.perf_counter() - start) * 1000

    provider_summary = {
        name: f"Status: {res.status}, Count: {res.items_count}"
        for name, res in refresh_res.provider_results.items()
    }

    quota_data = service.get_newsdata_quota() if req_type in ("newsdata", "all") else None

    run_status = getattr(refresh_res, "status", None)
    # Only an explicit success state may be reported as success. A partial run, a
    # rate-limited run or a run where nothing was attempted is not "success".
    success = (
        run_status in ("success", "success_empty")
        if run_status
        else (refresh_res.all_succeeded or not refresh_res.all_failed)
    )
    if req_type != "all" and run_status is None:
        success = refresh_res.all_succeeded

    return APIResponse(
        data=IngestionRefreshResponse(
            success=bool(success),
            total_fetched=refresh_res.total_fetched,
            new_stored=refresh_res.new_stored,
            duration_ms=duration,
            all_succeeded=refresh_res.all_succeeded,
            all_failed=refresh_res.all_failed,
            summary=provider_summary,
            discovery_profile=profile_used if req_type == "newsdata" else None,
            quota_telemetry=quota_data,
            status=run_status,
            execution_id=getattr(refresh_res, "execution_id", None),
            message=getattr(refresh_res, "message", None),
            updated_stored=getattr(refresh_res, "updated_stored", 0),
            duplicates_seen=getattr(refresh_res, "duplicates_seen", 0),
            providers=[
                {
                    "provider_name": res.source_name,
                    "provider_id": res.source_id,
                    "source_type": res.source_type,
                    "status": res.status,
                    "error_category": error_category_for_status(res.status),
                    "error_message": res.error_message,
                    "http_status": res.http_status,
                    "items_count": res.items_count,
                    "inserted": res.new_items_inserted,
                    "updated": res.updated_records,
                    "duplicates": res.duplicate_records,
                    "invalid": res.invalid_records,
                    "requests_issued": res.requests_issued,
                    "retries": res.retries,
                    "pages_completed": res.pages_completed,
                    "failed_pages": res.failed_pages,
                    "partial": res.partial,
                    "cooldown_remaining_seconds": res.cooldown_remaining_seconds,
                }
                for res in refresh_res.provider_results.values()
            ],
        ),
        message=(
            getattr(refresh_res, "message", None)
            or f"Sync completed. Ingested {refresh_res.new_stored} new articles."
        ),
    )
