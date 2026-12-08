"""Currents API ingestion client for NewsLens India.

Integrates Currents API (https://currentsapi.services) for international and Indian
news discovery with atomic quota reservations, pagination limits, and source provenance.
"""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import requests

from src.config import settings
from src.ingestion.models import (
    STATUS_DISABLED,
    STATUS_QUOTA_EXCEEDED,
    ProviderFetchResult,
)
from src.ingestion.provider_http import (
    classify_probe_exception,
    classify_probe_http_failure,
    dispatch_provider_request,
)
from src.ingestion.registry import CANONICAL_CURRENTS_ID, CANONICAL_CURRENTS_NAME
from src.models import NormalizedArticle, canonicalize_url
from src.storage.database import DatabaseManager

logger = logging.getLogger(__name__)

CURRENTS_API_URL = "https://api.currentsapi.services/v1/latest-news"


class CurrentsClient:
    """Client for Currents API with atomic quota enforcement and multi-profile support."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        db: Optional[DatabaseManager] = None,
        request_timeout: float = 20.0,
    ):
        self.api_key = settings.CURRENTS_API_KEY if api_key is None else api_key
        self.db = db
        self.request_timeout = request_timeout or settings.INTEGRATION_REQUEST_TIMEOUT
        self.daily_budget = settings.CURRENTS_DAILY_BUDGET
        self.rolling_15m_budget = settings.CURRENTS_15MIN_BUDGET
        self.min_refresh_interval = settings.CURRENTS_MIN_REFRESH_INTERVAL

    @property
    def is_configured(self) -> bool:
        """Returns True if a non-empty API key is configured."""
        return bool(self.api_key and str(self.api_key).strip())

    @property
    def is_enabled(self) -> bool:
        """Returns True if Currents is enabled in settings and configured."""
        return bool(settings.CURRENTS_ENABLED and self.is_configured)

    def test_connection(self) -> Dict[str, Any]:
        """Performs a minimal bounded authenticated request to verify credentials."""
        if not self.is_configured:
            return {
                "success": False,
                "status": "not_configured",
                "message": "Currents API key is not configured.",
                "http_status": None,
                "latency_ms": 0.0,
            }

        start = time.perf_counter()
        headers = {"Authorization": (self.api_key or "").strip()}
        params: Dict[str, Any] = {"language": "en", "page_size": 1}

        try:
            resp = requests.get(
                CURRENTS_API_URL,
                headers=headers,
                params=params,
                timeout=self.request_timeout,
            )
            duration_ms = (time.perf_counter() - start) * 1000

            if resp.status_code == 200:
                data = resp.json()
                status_str = data.get("status")
                if status_str == "ok":
                    return {
                        "success": True,
                        "status": "connected",
                        "message": "Successfully authenticated with Currents API.",
                        "http_status": 200,
                        "latency_ms": duration_ms,
                    }
                return {
                    "success": False,
                    "status": "invalid_response",
                    "message": f"Currents API returned non-ok status: {status_str}",
                    "http_status": 200,
                    "latency_ms": duration_ms,
                }
            return classify_probe_http_failure(
                resp.status_code,
                duration_ms,
                auth_codes=(401, 403),
                auth_message="Invalid Currents API key.",
                rate_limit_message="Currents API quota or rate limit exceeded.",
                unavailable_prefix="Currents API error",
            )
        except Exception as exc:
            return classify_probe_exception(
                exc,
                start,
                timeout_message="Connection to Currents API timed out.",
            )

    def _disabled_result(self, error_message: str) -> ProviderFetchResult:
        return ProviderFetchResult(
            source_id=CANONICAL_CURRENTS_ID,
            source_name=CANONICAL_CURRENTS_NAME,
            source_type="currents",
            status=STATUS_DISABLED,
            articles=[],
            items_count=0,
            duration_ms=0.0,
            error_message=error_message,
            http_status=None,
        )

    def fetch_profile(
        self,
        profile: str = "currents_india",
        query: Optional[str] = None,
        language: Optional[str] = "en",
        category: Optional[str] = None,
        max_pages: int = 1,
    ) -> ProviderFetchResult:
        """Fetches latest articles from Currents API for the requested profile."""
        start_time = time.perf_counter()

        if not self.is_configured:
            return self._disabled_result("Currents API key is not configured.")
        if not settings.CURRENTS_ENABLED:
            return self._disabled_result("Currents provider is disabled in settings.")

        reservation_id: Optional[int] = None
        if self.db:
            allowed, reason, reservation_id = self.db.reserve_provider_budget(
                provider_id=CANONICAL_CURRENTS_ID,
                profile=profile,
                daily_budget=self.daily_budget,
                rolling_15m_budget=self.rolling_15m_budget,
                min_interval_seconds=self.min_refresh_interval,
            )
            if not allowed:
                return ProviderFetchResult(
                    source_id=CANONICAL_CURRENTS_ID,
                    source_name=CANONICAL_CURRENTS_NAME,
                    source_type="currents",
                    status=STATUS_QUOTA_EXCEEDED,
                    articles=[],
                    items_count=0,
                    duration_ms=(time.perf_counter() - start_time) * 1000,
                    error_message=f"Currents quota exhausted: {reason}",
                    http_status=None,
                )

        headers = {"Authorization": (self.api_key or "").strip()}
        params: Dict[str, Any] = {"language": language or "en"}
        if profile == "currents_india":
            params["country"] = "IN"
            story_geo = "India"
        else:
            story_geo = "Global"
        if query and query.strip():
            params["keywords"] = query.strip()
        if category and category.strip():
            params["category"] = category.strip()

        return dispatch_provider_request(
            http_get=requests.get,
            url=CURRENTS_API_URL,
            headers=headers,
            params=params,
            timeout=self.request_timeout,
            source_id=CANONICAL_CURRENTS_ID,
            source_name=CANONICAL_CURRENTS_NAME,
            source_type="currents",
            extract_items=lambda data: data.get("news", []),
            normalize_item=lambda item: self._normalize_article(item, profile, story_geo),
            db=self.db,
            reservation_id=reservation_id,
            rate_limit_message="Currents API rate limit exceeded.",
            timeout_message="Currents API request timed out.",
            error_prefix="Currents API",
        )

    def _normalize_article(
        self, item: Dict[str, Any], profile: str, story_geo: str
    ) -> Optional[NormalizedArticle]:
        url = (item.get("url") or "").strip()
        title = (item.get("title") or "").strip()
        if not url or not title:
            return None

        canonical_url = canonicalize_url(url)
        art_id = hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()[:16]

        pub_domain = ""
        try:
            pub_domain = urlparse(canonical_url).netloc.replace("www.", "")
        except Exception:
            pass

        publisher = (item.get("author") or pub_domain or "Currents Syndicate").strip()
        published_at = item.get("published") or ""
        summary = (item.get("description") or "").strip()
        language = item.get("language") or "en"

        raw_meta = {
            "currents_id": item.get("id"),
            "category": item.get("category"),
            "image": item.get("image"),
            "publisher_domain": pub_domain,
            "discovery_profile": profile,
            "story_geography": story_geo,
        }

        return NormalizedArticle(
            id=art_id,
            title=title,
            url=canonical_url,
            publisher=publisher,
            published_at=published_at,
            ingested_at=datetime.now(timezone.utc).isoformat(),
            source_type="currents",
            origin="currents",
            summary=summary,
            language=language,
            country="IN" if story_geo == "India" else "GLOBAL",
            query="",
            raw_metadata=raw_meta,
        )
