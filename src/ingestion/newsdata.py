"""NewsData.io API ingestion module for NewsLens India.

Integrates the NewsData.io Latest News API (https://newsdata.io/api/1/latest)
with secure header authentication (X-ACCESS-KEY), proactive quota governance,
three distinct discovery profiles (india_publishers, global_latest, india_global_coverage),
cycle-safe pagination, and multi-provider provenance tracking.
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set

import requests

from src.config import settings
from src.ingestion import transport
from src.ingestion.models import (
    STATUS_AUTH_FAILED,
    STATUS_DISABLED,
    STATUS_FORBIDDEN,
    STATUS_INVALID_REQUEST,
    STATUS_INVALID_RESPONSE,
    STATUS_NO_RESULTS,
    STATUS_PROVIDER_UNAVAILABLE,
    STATUS_QUOTA_EXCEEDED,
    STATUS_RATE_LIMITED,
    STATUS_SUCCESS,
    STATUS_TIMEOUT,
    ProviderFetchResult,
)
from src.ingestion.registry import CANONICAL_NEWSDATA_ID, CANONICAL_NEWSDATA_NAME
from src.models import NormalizedArticle, canonicalize_url

if TYPE_CHECKING:
    from src.storage.database import DatabaseManager

logger = logging.getLogger(__name__)

NEWSDATA_BASE_URL = "https://newsdata.io/api/1"
NEWSDATA_LATEST_ENDPOINT = f"{NEWSDATA_BASE_URL}/latest"
_DEFAULT_USER_AGENT = "NewsLensIndia/0.1 (Python 3.12; Academic Research)"

#: Provider documentation states `size` 1..10 for the free plan.
NEWSDATA_MAX_PAGE_SIZE = 10
NEWSDATA_DEFAULT_PAGE_SIZE = 10


def _safe_json(resp: Any) -> Any:
    """Best-effort JSON read used only for error classification."""
    try:
        return resp.json()
    except Exception:
        return None


def _looks_like_quota_exhaustion(body: Any) -> bool:
    """True when the provider body says the account ran out of credits.

    A 429 alone does not establish quota exhaustion; only the body can, and if
    it does not, we report a plain rate limit.
    """
    text = str(body or "").lower()
    return any(token in text for token in ("quota", "credit", "limit reached", "plan limit"))


def _provider_error_message(body: Any) -> str:
    """Extracts a short, sanitized provider message from an error body."""
    if not isinstance(body, dict):
        return ""
    results = body.get("results")
    if isinstance(results, dict):
        message = results.get("message")
        if message:
            return f" Provider said: {str(message)[:160]}"
    message = body.get("message")
    return f" Provider said: {str(message)[:160]}" if message else ""


# Three Canonical Discovery Profiles
PROFILE_INDIA_PUBLISHERS = "india_publishers"
PROFILE_GLOBAL_LATEST = "global_latest"
PROFILE_INDIA_GLOBAL_COVERAGE = "india_global_coverage"

VALID_DISCOVERY_PROFILES = frozenset(
    {
        PROFILE_INDIA_PUBLISHERS,
        PROFILE_GLOBAL_LATEST,
        PROFILE_INDIA_GLOBAL_COVERAGE,
    }
)

# Mapping of common language names to 2-letter ISO codes
LANGUAGE_MAP = {
    "english": "en",
    "hindi": "hi",
    "bengali": "bn",
    "tamil": "ta",
    "telugu": "te",
    "marathi": "mr",
    "gujarati": "gu",
    "kannada": "kn",
    "malayalam": "ml",
    "punjabi": "pa",
    "urdu": "ur",
    "odia": "or",
    "assamese": "as",
}

# Mapping of common full country names returned by NewsData.io to ISO 3166-1 alpha-2 codes
COUNTRY_NAME_TO_CODE = {
    "india": "IN",
    "united states of america": "US",
    "united states": "US",
    "united kingdom": "GB",
    "australia": "AU",
    "canada": "CA",
    "germany": "DE",
    "france": "FR",
    "china": "CN",
    "japan": "JP",
    "russia": "RU",
    "pakistan": "PK",
    "bangladesh": "BD",
    "sri lanka": "LK",
    "nepal": "NP",
    "singapore": "SG",
    "united arab emirates": "AE",
    "saudi arabia": "SA",
    "turkey": "TR",
    "south africa": "ZA",
    "new zealand": "NZ",
    "israel": "IL",
    "ukraine": "UA",
    "brazil": "BR",
}


def build_newsdata_query(
    q: Optional[str] = None,
    q_in_title: Optional[str] = None,
    q_in_meta: Optional[str] = None,
    max_length: int = 100,
) -> Dict[str, str]:
    """Validates and constructs mutually-exclusive search parameters for NewsData.io.

    Per the current provider schema (newsdata.io/documentation):
    - 'q', 'qInTitle', and 'qInMeta' cannot be used simultaneously.
    - 'q' has ``maxLength: 100``. (An older build allowed 512, which the API
      rejects with a 422, so the validation was quietly useless.)

    Raises:
        ValueError: if multiple search modes are provided or a value is too long.
    """
    modes = {
        "q": (q or "").strip(),
        "qInTitle": (q_in_title or "").strip(),
        "qInMeta": (q_in_meta or "").strip(),
    }
    active_modes = {k: v for k, v in modes.items() if v}

    if len(active_modes) > 1:
        raise ValueError(
            f"NewsData.io allows only one search mode at a time ('q', 'qInTitle', or 'qInMeta'). "
            f"Received: {list(active_modes.keys())}"
        )

    result: Dict[str, str] = {}
    for param_name, query_val in active_modes.items():
        if len(query_val) > max_length:
            raise ValueError(
                f"NewsData.io parameter '{param_name}' exceeds maximum allowed length of {max_length} characters "
                f"({len(query_val)} characters)."
            )
        result[param_name] = query_val

    return result


class NewsDataClient:
    """Production-grade client for NewsData.io with quota governance and multi-profile discovery."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = NEWSDATA_BASE_URL,
        endpoint_url: Optional[str] = None,
        db: Optional[DatabaseManager] = None,
        daily_budget: Optional[int] = None,
        rolling_15m_budget: Optional[int] = None,
        min_interval_seconds: Optional[float] = None,
        max_pages_per_run: Optional[int] = None,
        request_timeout: int = 12,
        max_retries: int = 1,
        retry_delay_seconds: float = 1.5,
    ):
        # Resolve credentials securely: explicit argument > os.environ > settings.NEWSDATA_API_KEY
        if api_key is not None:
            resolved_key = api_key
        elif "NEWSDATA_API_KEY" in os.environ:
            resolved_key = os.environ.get("NEWSDATA_API_KEY", "")
        else:
            resolved_key = getattr(settings, "NEWSDATA_API_KEY", None) or ""
        self.api_key = str(resolved_key or "").strip()
        self.base_url = base_url.rstrip("/")
        self.endpoint_url = endpoint_url or f"{self.base_url}/latest"
        self.db = db

        # Quota and budgeting controls
        self.daily_budget = (
            daily_budget
            if daily_budget is not None
            else getattr(
                settings,
                "NEWSDATA_DAILY_BUDGET",
                int(os.environ.get("NEWSDATA_DAILY_BUDGET", "50")),
            )
        )
        self.rolling_15m_budget = (
            rolling_15m_budget
            if rolling_15m_budget is not None
            else getattr(
                settings,
                "NEWSDATA_15MIN_BUDGET",
                int(os.environ.get("NEWSDATA_15MIN_BUDGET", "10")),
            )
        )
        self.min_interval_seconds = (
            min_interval_seconds
            if min_interval_seconds is not None
            else getattr(
                settings,
                "NEWSDATA_MIN_REFRESH_INTERVAL",
                float(os.environ.get("NEWSDATA_MIN_REFRESH_INTERVAL", "60.0")),
            )
        )
        self.max_pages_per_run = (
            max_pages_per_run
            if max_pages_per_run is not None
            else getattr(
                settings, "NEWSDATA_MAX_PAGES", int(os.environ.get("NEWSDATA_MAX_PAGES", "2"))
            )
        )

        self.request_timeout = request_timeout
        self.max_retries = max_retries
        self.retry_delay_seconds = retry_delay_seconds

        self._concurrency_lock = threading.Lock()
        self._last_request_time: float = 0.0

    @property
    def is_configured(self) -> bool:
        """Returns True if a non-empty API key is present."""
        return bool(self.api_key)

    def _throttle(self) -> None:
        """Throttles requests to respect minimal interval between network calls."""
        elapsed = time.time() - self._last_request_time
        if elapsed < 1.0:
            time.sleep(1.0 - elapsed)

    def probe_credentials(self, timeout: Optional[float] = None) -> ProviderFetchResult:
        """Executes a single quota-accounted authenticated probe against NewsData.io."""
        start_time = time.perf_counter()
        source_id = CANONICAL_NEWSDATA_ID
        source_name = CANONICAL_NEWSDATA_NAME

        if not self.is_configured:
            return ProviderFetchResult(
                source_id=source_id,
                source_name=source_name,
                source_type="newsdata",
                status=STATUS_DISABLED,
                articles=[],
                items_count=0,
                duration_ms=0.0,
                error_message="NewsData.io API key is not configured (NEWSDATA_API_KEY).",
                requests_issued=0,
            )

        with self._concurrency_lock:
            reservation_id: Optional[int] = None
            if self.db:
                allowed, reason, reservation_id = self.db.reserve_provider_budget(
                    provider_id=source_id,
                    profile="diagnostic_probe",
                    daily_budget=self.daily_budget,
                    rolling_15m_budget=self.rolling_15m_budget,
                    min_interval_seconds=self.min_interval_seconds,
                    credits=1,
                )
                if not allowed:
                    return ProviderFetchResult(
                        source_id=source_id,
                        source_name=source_name,
                        source_type="newsdata",
                        status=STATUS_QUOTA_EXCEEDED,
                        articles=[],
                        items_count=0,
                        duration_ms=(time.perf_counter() - start_time) * 1000,
                        error_message=reason,
                        requests_issued=0,
                    )

            req_start = time.perf_counter()
            try:
                res = self._execute_request(
                    {"country": "in", "size": 1},
                    max_retries=0,
                    timeout=timeout,
                )
            except Exception as exc:
                req_latency = (time.perf_counter() - req_start) * 1000
                if self.db and reservation_id is not None:
                    self.db.finalize_provider_request(
                        reservation_id=reservation_id,
                        status_code=None,
                        outcome=STATUS_PROVIDER_UNAVAILABLE,
                        latency_ms=req_latency,
                        credits_consumed=1,
                    )
                raise exc

            req_latency = (time.perf_counter() - req_start) * 1000
            status = res.get("status", STATUS_PROVIDER_UNAVAILABLE)
            http_status = res.get("http_status")
            if self.db and reservation_id is not None:
                self.db.finalize_provider_request(
                    reservation_id=reservation_id,
                    status_code=http_status,
                    outcome=status,
                    latency_ms=req_latency,
                    credits_consumed=1,
                )

            articles: List[NormalizedArticle] = []
            if status == STATUS_SUCCESS:
                raw_results = res.get("raw_items") or []
                articles = self._normalize_items(
                    raw_results, discovery_profile="india_publishers", query_used="India"
                )

            return ProviderFetchResult(
                source_id=source_id,
                source_name=source_name,
                source_type="newsdata",
                status=status,
                articles=articles,
                items_count=len(articles),
                duration_ms=(time.perf_counter() - start_time) * 1000,
                http_status=http_status,
                error_message=res.get("error_message"),
                requests_issued=1,
            )

    def fetch_profile(
        self,
        profile: str = PROFILE_INDIA_PUBLISHERS,
        query: Optional[str] = None,
        language: Optional[str] = None,
        category: Optional[str] = None,
        max_pages: int = 1,
    ) -> ProviderFetchResult:
        """Executes targeted news discovery for one of the three canonical profiles.

        Profiles:
          - india_publishers: Reporting published by Indian newsrooms (country='in').
          - global_latest: International news without country restriction.
          - india_global_coverage: Global newsrooms reporting on India (q='India').
        """
        start_time = time.perf_counter()
        source_id = CANONICAL_NEWSDATA_ID
        source_name = CANONICAL_NEWSDATA_NAME

        if profile not in VALID_DISCOVERY_PROFILES:
            profile = PROFILE_INDIA_PUBLISHERS

        # Guard: Check configuration
        if not self.is_configured:
            logger.info("NewsData.io key unconfigured. Profile '%s' skipped.", profile)
            return ProviderFetchResult(
                source_id=source_id,
                source_name=source_name,
                source_type="newsdata",
                status=STATUS_DISABLED,
                articles=[],
                items_count=0,
                duration_ms=0.0,
                error_message="NewsData.io API key is not configured (NEWSDATA_API_KEY). Ingestion skipped.",
            )

        # Thread-safe concurrent execution guard
        with self._concurrency_lock:
            # Persistent Quota Governance Check
            if self.db:
                allowed, reason = self.db.check_provider_budget(
                    provider_id=source_id,
                    profile=profile,
                    daily_budget=self.daily_budget,
                    rolling_15m_budget=self.rolling_15m_budget,
                    min_interval_seconds=self.min_interval_seconds,
                )
                if not allowed:
                    logger.warning("NewsData.io quota limit reached for %s: %s", profile, reason)
                    return ProviderFetchResult(
                        source_id=source_id,
                        source_name=source_name,
                        source_type="newsdata",
                        status=STATUS_QUOTA_EXCEEDED,
                        articles=[],
                        items_count=0,
                        duration_ms=(time.perf_counter() - start_time) * 1000,
                        error_message=reason,
                    )

            base_params = self._build_profile_params(profile, query, language, category)

            # Pagination controls
            page_budget = min(max(max_pages, 1), self.max_pages_per_run)
            collected_articles: List[NormalizedArticle] = []
            seen_tokens: Set[str] = set()
            next_page_token: Optional[str] = None
            last_http_code: Optional[int] = None
            fatal_error_result: Optional[ProviderFetchResult] = None
            pages_completed = 0
            failed_pages = 0
            partial_status: Optional[str] = None
            partial_error: Optional[str] = None

            for page_idx in range(page_budget):
                reservation_id: Optional[int] = None
                if self.db:
                    # Multi-worker atomic budget reservation
                    # Only enforce min_interval on page 0 so multi-page pagination within same cycle isn't blocked
                    check_interval = self.min_interval_seconds if page_idx == 0 else 0.0
                    allowed, reason, reservation_id = self.db.reserve_provider_budget(
                        provider_id=source_id,
                        profile=profile,
                        daily_budget=self.daily_budget,
                        rolling_15m_budget=self.rolling_15m_budget,
                        min_interval_seconds=check_interval,
                        credits=1,
                    )
                    if not allowed:
                        logger.warning(
                            "NewsData.io quota limit reached for %s (page %d): %s",
                            profile,
                            page_idx,
                            reason,
                        )
                        if not collected_articles:
                            return ProviderFetchResult(
                                source_id=source_id,
                                source_name=source_name,
                                source_type="newsdata",
                                status=STATUS_QUOTA_EXCEEDED,
                                articles=[],
                                items_count=0,
                                duration_ms=(time.perf_counter() - start_time) * 1000,
                                error_message=reason,
                            )
                        # If subsequent page is blocked by quota, break and return already collected articles
                        break

                params = dict(base_params)
                if next_page_token:
                    params["page"] = next_page_token

                dispatched = False
                page_fetch_start = time.perf_counter()
                try:
                    dispatched = True
                    page_res = self._execute_request(params)
                except Exception as exc:
                    req_latency = (time.perf_counter() - page_fetch_start) * 1000
                    if self.db and reservation_id is not None:
                        # Conservative accounting: Once dispatched, treat ambiguous outcomes as potentially consumed
                        self.db.finalize_provider_request(
                            reservation_id=reservation_id,
                            status_code=None,
                            outcome=STATUS_PROVIDER_UNAVAILABLE,
                            latency_ms=req_latency,
                            credits_consumed=1 if dispatched else 0,
                        )
                    raise exc

                req_latency = (time.perf_counter() - page_fetch_start) * 1000
                outcome = page_res.get("status", "unknown")
                http_status = page_res.get("http_status")
                # Conservative accounting: any dispatched HTTP request (including timeouts, rate-limits,
                # provider errors) is conservatively treated as consumed (1 credit). Only pre-dispatch cancel is 0.
                credits = 1

                # Finalize request reservation
                if self.db and reservation_id is not None:
                    self.db.finalize_provider_request(
                        reservation_id=reservation_id,
                        status_code=http_status,
                        outcome=outcome,
                        latency_ms=req_latency,
                        credits_consumed=credits,
                    )

                if page_res.get("status") != STATUS_SUCCESS:
                    page_status = page_res.get("status", STATUS_PROVIDER_UNAVAILABLE)
                    # If the first page failed, the whole profile failed: nothing
                    # was retrieved, so nothing may be reported as retrieved.
                    if not collected_articles:
                        fatal_error_result = ProviderFetchResult(
                            source_id=source_id,
                            source_name=source_name,
                            source_type="newsdata",
                            status=page_status,
                            articles=[],
                            items_count=0,
                            duration_ms=(time.perf_counter() - start_time) * 1000,
                            http_status=page_res.get("http_status"),
                            error_message=page_res.get("error_message"),
                            requests_issued=pages_completed + 1,
                            pages_completed=pages_completed,
                            failed_pages=1,
                        )
                        break
                    # A later page failed. Keep the pages we did retrieve, but
                    # mark the result partial so it is never presented as a
                    # complete synchronization.
                    failed_pages += 1
                    partial_status = page_status
                    partial_error = page_res.get("error_message") or (
                        f"Page {page_idx + 1} failed; {pages_completed} page(s) retrieved."
                    )
                    break

                last_http_code = page_res.get("http_status", 200)
                raw_items = page_res.get("raw_items", [])
                token_returned = page_res.get("nextPage")

                # Normalize raw items into domain articles
                articles_on_page = self._normalize_items(
                    raw_items=raw_items,
                    discovery_profile=profile,
                    query_used=params.get("q", ""),
                )
                collected_articles.extend(articles_on_page)
                pages_completed += 1

                # Pagination termination checks
                if not token_returned or not str(token_returned).strip():
                    break
                token_str = str(token_returned).strip()
                if token_str in seen_tokens:
                    logger.warning(
                        "Repeated pagination token detected (%s); breaking loop.", token_str
                    )
                    break
                seen_tokens.add(token_str)
                next_page_token = token_str

            if fatal_error_result:
                return fatal_error_result

            total_duration = (time.perf_counter() - start_time) * 1000

            if collected_articles and failed_pages:
                # Partial: some articles are real and must be persisted, but the
                # profile is not fully synchronized.
                return ProviderFetchResult(
                    source_id=source_id,
                    source_name=source_name,
                    source_type="newsdata",
                    status=partial_status or STATUS_PROVIDER_UNAVAILABLE,
                    articles=collected_articles,
                    items_count=len(collected_articles),
                    duration_ms=total_duration,
                    http_status=last_http_code or 200,
                    error_message=(
                        f"Partial fetch: {pages_completed} page(s) retrieved, "
                        f"{failed_pages} failed. {partial_error or ''}".strip()
                    ),
                    requests_issued=pages_completed + failed_pages,
                    pages_completed=pages_completed,
                    failed_pages=failed_pages,
                    partial=True,
                )

            final_status = STATUS_SUCCESS if collected_articles else STATUS_NO_RESULTS

            return ProviderFetchResult(
                source_id=source_id,
                source_name=source_name,
                source_type="newsdata",
                status=final_status,
                articles=collected_articles,
                items_count=len(collected_articles),
                duration_ms=total_duration,
                http_status=last_http_code or 200,
                requests_issued=pages_completed,
                pages_completed=pages_completed,
            )

    def fetch_articles(
        self,
        query: Optional[str] = None,
        country: Optional[str] = "in",
        language: Optional[str] = "en",
        category: Optional[str] = None,
        page: Optional[str] = None,
    ) -> ProviderFetchResult:
        """Backward-compatible fetch adhering to standard Provider protocol."""
        # Map parameters to appropriate profile
        if country and country.lower() == "in":
            profile = PROFILE_INDIA_PUBLISHERS
        elif query and "india" in query.lower() and not country:
            profile = PROFILE_INDIA_GLOBAL_COVERAGE
        else:
            profile = PROFILE_GLOBAL_LATEST

        return self.fetch_profile(
            profile=profile,
            query=query,
            language=language,
            category=category,
            max_pages=1,
        )

    @staticmethod
    def _build_profile_params(
        profile: str,
        query: Optional[str],
        language: Optional[str],
        category: Optional[str],
    ) -> Dict[str, Any]:
        """Builds NewsData.io query parameters for a validated discovery profile."""
        params: Dict[str, Any] = {}
        if profile == PROFILE_INDIA_PUBLISHERS:
            params["country"] = "in"
            if language:
                params["language"] = language.strip().lower()
            if query and query.strip():
                params.update(build_newsdata_query(q=query.strip()))
        elif profile == PROFILE_GLOBAL_LATEST:
            params["language"] = language.strip().lower() if language else "en"
            if query and query.strip():
                params.update(build_newsdata_query(q=query.strip()))
        elif profile == PROFILE_INDIA_GLOBAL_COVERAGE:
            params["excludecountry"] = "in"
            search_term = query.strip() if query and query.strip() else "India"
            params.update(build_newsdata_query(q=search_term))
            params["language"] = language.strip().lower() if language else "en"

        if category and category.strip():
            params["category"] = category.strip().lower()
        return params

    @staticmethod
    def _classify_http_response(resp: requests.Response) -> Optional[Dict[str, Any]]:
        """Classifies non-200 NewsData.io responses; returns None when status is 200."""
        code = resp.status_code
        if not isinstance(code, int):
            try:
                code = int(code)
            except (TypeError, ValueError):
                code = 0

        if code == 200:
            return None
        if code == 429:
            body = _safe_json(resp)
            quota_hint = _looks_like_quota_exhaustion(body)
            return {
                "status": STATUS_QUOTA_EXCEEDED if quota_hint else STATUS_RATE_LIMITED,
                "http_status": 429,
                "error_message": (
                    "NewsData.io account quota exhausted (HTTP 429)."
                    if quota_hint
                    else "NewsData.io rate limit reached (HTTP 429). Please wait before retrying."
                ),
            }
        if code == 401:
            return {
                "status": STATUS_AUTH_FAILED,
                "http_status": code,
                "error_message": "NewsData.io rejected the API key (HTTP 401). Check NEWSDATA_API_KEY.",
            }
        if code == 403:
            return {
                "status": STATUS_FORBIDDEN,
                "http_status": code,
                "error_message": (
                    "NewsData.io refused access to this endpoint/plan (HTTP 403). "
                    "The key is valid but lacks permission."
                ),
            }
        if code in (400, 422):
            detail = _provider_error_message(_safe_json(resp))
            return {
                "status": STATUS_INVALID_REQUEST,
                "http_status": code,
                "error_message": f"NewsData.io rejected the request (HTTP {code}).{detail}",
            }
        if code >= 500:
            return {
                "status": STATUS_PROVIDER_UNAVAILABLE,
                "http_status": code,
                "error_message": f"NewsData.io server error (HTTP {code}).",
            }
        return {
            "status": STATUS_PROVIDER_UNAVAILABLE,
            "http_status": code,
            "error_message": f"NewsData.io returned HTTP {code}.",
        }

    def _execute_request(
        self,
        params: Dict[str, Any],
        *,
        max_retries: Optional[int] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Executes a single HTTP GET request against NewsData.io with secure headers."""
        headers = {
            "X-ACCESS-KEY": self.api_key,
            "User-Agent": _DEFAULT_USER_AGENT,
            "Accept": "application/json",
        }

        resp: Optional[requests.Response] = None
        last_error_msg: Optional[str] = None
        retries = self.max_retries if max_retries is None else max(0, int(max_retries))
        req_timeout = float(self.request_timeout if timeout is None else timeout)

        for attempt in range(retries + 1):
            self._throttle()
            try:
                self._last_request_time = time.time()
                resp = transport.get(
                    self.endpoint_url,
                    params=params,
                    headers=headers,
                    timeout=transport.timeout_tuple(min(req_timeout, 10), req_timeout),
                )
                break
            except requests.exceptions.Timeout as e:
                last_error_msg = f"NewsData.io timeout: {e}"
                if attempt < retries:
                    time.sleep(self.retry_delay_seconds)
                else:
                    return {
                        "status": STATUS_TIMEOUT,
                        "error_message": "NewsData.io connection timed out.",
                    }
            except (requests.exceptions.ConnectionError, requests.exceptions.RequestException) as e:
                last_error_msg = f"NewsData.io connection error: {e}"
                if attempt < retries:
                    time.sleep(self.retry_delay_seconds)
                else:
                    return {
                        "status": STATUS_PROVIDER_UNAVAILABLE,
                        "error_message": "NewsData.io endpoint unreachable.",
                    }
            except Exception as e:
                return {
                    "status": STATUS_PROVIDER_UNAVAILABLE,
                    "error_message": f"Unexpected error: {type(e).__name__}",
                }

        if resp is None:
            return {
                "status": STATUS_PROVIDER_UNAVAILABLE,
                "error_message": last_error_msg or "Failed to connect to NewsData.io.",
            }

        non_200 = self._classify_http_response(resp)
        if non_200 is not None:
            return non_200

        code = int(getattr(resp, "status_code", 200) or 200)
        try:
            data = transport.read_bounded_json(resp)
        except transport.ResponseTooLarge:
            return {
                "status": STATUS_INVALID_RESPONSE,
                "http_status": code,
                "error_message": "NewsData.io response exceeded the size limit.",
            }
        except ValueError:
            return {
                "status": STATUS_INVALID_RESPONSE,
                "http_status": code,
                "error_message": "NewsData.io response was not valid JSON.",
            }

        if not isinstance(data, dict):
            return {
                "status": STATUS_INVALID_RESPONSE,
                "http_status": code,
                "error_message": "NewsData.io response body was not a JSON object.",
            }

        api_status = data.get("status")
        if api_status == "error":
            error_data = data.get("results", {})
            err_msg = (
                error_data.get("message") if isinstance(error_data, dict) else str(error_data)
            ) or "API returned error status."
            err_code = error_data.get("code") if isinstance(error_data, dict) else ""
            combined = f"{err_code} {err_msg}".lower()
            if "ratelimit" in combined or "too many requests" in combined:
                status_cls = STATUS_RATE_LIMITED
            elif "quota" in combined or "credit" in combined or "limit reached" in combined:
                status_cls = STATUS_QUOTA_EXCEEDED
            elif "key" in combined or "unauthor" in combined or "apikey" in combined:
                status_cls = STATUS_AUTH_FAILED
            else:
                status_cls = STATUS_PROVIDER_UNAVAILABLE
            return {
                "status": status_cls,
                "http_status": code,
                "error_message": f"NewsData.io error: {str(err_msg)[:180]}",
            }

        raw_results = data.get("results")
        if not isinstance(raw_results, list) or len(raw_results) == 0:
            return {
                "status": STATUS_NO_RESULTS,
                "http_status": code,
                "raw_items": [],
                "nextPage": data.get("nextPage"),
            }

        return {
            "status": STATUS_SUCCESS,
            "http_status": code,
            "raw_items": raw_results,
            "nextPage": data.get("nextPage"),
        }

    @staticmethod
    def _resolve_publisher_country(raw_country: Any, discovery_profile: str) -> Optional[str]:
        candidate: Optional[str] = None
        if isinstance(raw_country, list) and raw_country:
            candidate = str(raw_country[0]).strip().lower()
        elif isinstance(raw_country, str) and raw_country.strip():
            candidate = raw_country.strip().lower()

        if candidate:
            return COUNTRY_NAME_TO_CODE.get(
                candidate,
                candidate.upper() if len(candidate) == 2 else candidate.title(),
            )
        return "IN" if discovery_profile == PROFILE_INDIA_PUBLISHERS else None

    @staticmethod
    def _resolve_language_code(raw_lang: Any) -> str:
        if isinstance(raw_lang, list) and raw_lang:
            lang_str = str(raw_lang[0]).lower()
        elif isinstance(raw_lang, str) and raw_lang:
            lang_str = raw_lang.strip().lower()
        else:
            lang_str = "en"
        return LANGUAGE_MAP.get(lang_str, lang_str[:2] if len(lang_str) >= 2 else "en")

    def _normalize_single_item(
        self,
        item: Dict[str, Any],
        discovery_profile: str,
        query_used: str,
        now_iso: str,
    ) -> Optional[NormalizedArticle]:
        raw_link = (item.get("link") or "").strip()
        clean_url = canonicalize_url(raw_link) if raw_link else ""
        title = (item.get("title") or "").strip()
        if not title and not clean_url:
            return None

        if clean_url:
            art_id = hashlib.sha256(clean_url.encode("utf-8")).hexdigest()[:16]
        elif item.get("article_id"):
            art_id = hashlib.sha256(str(item["article_id"]).encode("utf-8")).hexdigest()[:16]
        else:
            art_id = hashlib.sha256(title.encode("utf-8")).hexdigest()[:16]

        publisher = (
            item.get("source_name")
            or item.get("source_id")
            or (clean_url.split("//")[-1].split("/")[0] if clean_url else "NewsData Publisher")
        ).strip()
        publisher_country = self._resolve_publisher_country(item.get("country"), discovery_profile)
        scope_map = {
            PROFILE_INDIA_PUBLISHERS: ("domestic_publishers", "india_domestic"),
            PROFILE_INDIA_GLOBAL_COVERAGE: ("international_on_india", "india_search"),
        }
        discovery_scope, discovery_subject = scope_map.get(
            discovery_profile, ("global_discovery", "general")
        )
        lang_code = self._resolve_language_code(item.get("language"))
        summary_text = (item.get("description") or "").strip()
        if not summary_text and item.get("content"):
            summary_text = str(item["content"]).strip()[:400]

        metadata: Dict[str, Any] = {
            "article_id": item.get("article_id"),
            "source_id": item.get("source_id"),
            "source_priority": item.get("source_priority"),
            "category": item.get("category"),
            "creator": item.get("creator"),
            "keywords": item.get("keywords"),
            "image_url": item.get("image_url"),
            "video_url": item.get("video_url"),
            "sentiment": item.get("sentiment"),
            "sentiment_stats": item.get("sentiment_stats"),
            "ai_tag": item.get("ai_tag"),
            "ai_region": item.get("ai_region"),
            "ai_org": item.get("ai_org"),
            "ai_summary": item.get("ai_summary"),
            "duplicate": item.get("duplicate"),
            "source_url": item.get("source_url"),
            "source_icon": item.get("source_icon"),
            "discovery_profile": discovery_profile,
            "discovery_scope": discovery_scope,
            "discovery_subject": discovery_subject,
            "publisher_country": publisher_country,
            "story_geography": None,
        }
        return NormalizedArticle(
            id=art_id,
            title=title or "Untitled",
            url=clean_url,
            publisher=publisher,
            published_at=item.get("pubDate") or "",
            ingested_at=now_iso,
            source_type="newsdata",
            summary=summary_text,
            language=lang_code,
            country=publisher_country,
            query=query_used,
            raw_metadata=metadata,
            origin="newsdata",
        )

    def _normalize_items(
        self,
        raw_items: List[Dict[str, Any]],
        discovery_profile: str,
        query_used: str,
    ) -> List[NormalizedArticle]:
        """Normalizes NewsData.io items with strict metadata separation."""
        now_iso = datetime.now(timezone.utc).isoformat()
        normalized: List[NormalizedArticle] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            art = self._normalize_single_item(item, discovery_profile, query_used, now_iso)
            if art is not None:
                normalized.append(art)
        return normalized

    def test_upstream_connectivity(self, api_key: Optional[str] = None) -> Dict[str, Any]:
        """Safely verifies live upstream API authentication without ever logging or leaking the secret."""
        key = (api_key or self.api_key).strip()
        if not key:
            return {
                "status": "BLOCKED",
                "message": "Live API verification is blocked: NEWSDATA_API_KEY is not configured.",
                "authenticated": False,
            }

        headers = {
            "X-ACCESS-KEY": key,
            "User-Agent": _DEFAULT_USER_AGENT,
            "Accept": "application/json",
        }
        params: Dict[str, Any] = {"country": "in", "size": 1}

        try:
            start = time.perf_counter()
            resp = transport.get(
                self.endpoint_url,
                params=params,
                headers=headers,
                timeout=transport.timeout_tuple(8, 8),
            )
            lat = (time.perf_counter() - start) * 1000

            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") == "success":
                    return {
                        "status": "SUCCESS",
                        "authenticated": True,
                        "http_status": 200,
                        "latency_ms": round(lat, 1),
                        "total_results": data.get("totalResults", 0),
                        "endpoint": self.endpoint_url,
                    }
                return {
                    "status": "FAILED",
                    "authenticated": False,
                    "http_status": 200,
                    "api_error": data.get("results"),
                }
            elif resp.status_code in (401, 403):
                return {
                    "status": "UNAUTHORIZED",
                    "authenticated": False,
                    "http_status": resp.status_code,
                    "message": "Invalid API key or insufficient permissions.",
                }
            elif resp.status_code == 429:
                return {
                    "status": "RATE_LIMITED",
                    "authenticated": True,
                    "http_status": 429,
                    "message": "Rate limit exceeded on authenticated account.",
                }
            return {
                "status": "ERROR",
                "authenticated": False,
                "http_status": resp.status_code,
            }
        except Exception as e:
            return {
                "status": "UNREACHABLE",
                "authenticated": False,
                "error": type(e).__name__,
            }
