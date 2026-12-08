"""Shared HTTP dispatch, reservation finalization, and probe classification helpers for providers."""

from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

from src.config import sanitize_text
from src.ingestion.models import (
    STATUS_INVALID_RESPONSE,
    STATUS_NO_RESULTS,
    STATUS_PROVIDER_UNAVAILABLE,
    STATUS_RATE_LIMITED,
    STATUS_SUCCESS,
    STATUS_TIMEOUT,
    ProviderFetchResult,
)
from src.models import NormalizedArticle


def _finalize_reservation(
    db: Any,
    reservation_id: Optional[int],
    *,
    status_code: Optional[int],
    outcome: str,
    credits_consumed: int,
    latency_ms: float,
) -> None:
    """Finalizes a provider quota reservation at most once when db and reservation_id exist."""
    if db and reservation_id:
        db.finalize_provider_request(
            reservation_id=reservation_id,
            status_code=status_code,
            outcome=outcome,
            credits_consumed=credits_consumed,
            latency_ms=latency_ms,
        )


def dispatch_provider_request(
    *,
    http_get: Callable[..., Any],
    url: str,
    headers: Optional[Dict[str, str]],
    params: Dict[str, Any],
    timeout: float,
    source_id: str,
    source_name: str,
    source_type: str,
    extract_items: Callable[[Dict[str, Any]], List[Dict[str, Any]]],
    normalize_item: Callable[[Dict[str, Any]], Optional[NormalizedArticle]],
    db: Any = None,
    reservation_id: Optional[int] = None,
    rate_limit_message: str,
    timeout_message: str,
    error_prefix: str,
) -> ProviderFetchResult:
    """Executes an HTTP GET provider request with deterministic reservation finalization."""
    start_time = time.perf_counter()
    req_dispatched = False
    finalized = False

    def finalize_once(
        status_code: Optional[int], outcome: str, credits: int, latency_ms: float
    ) -> None:
        nonlocal finalized
        if not finalized:
            finalized = True
            _finalize_reservation(
                db,
                reservation_id,
                status_code=status_code,
                outcome=outcome,
                credits_consumed=credits,
                latency_ms=latency_ms,
            )

    try:
        req_dispatched = True
        resp = http_get(
            url,
            headers=headers,
            params=params,
            timeout=timeout,
        )
        duration = (time.perf_counter() - start_time) * 1000

        if resp.status_code == 200:
            data = resp.json()
            articles: List[NormalizedArticle] = []
            for item in extract_items(data):
                norm = normalize_item(item)
                if norm:
                    articles.append(norm)

            finalize_once(200, "success" if articles else "no_results", 1, duration)
            status = STATUS_SUCCESS if articles else STATUS_NO_RESULTS
            return ProviderFetchResult(
                source_id=source_id,
                source_name=source_name,
                source_type=source_type,
                status=status,
                articles=articles,
                items_count=len(articles),
                duration_ms=duration,
                http_status=200,
            )

        if resp.status_code == 429:
            finalize_once(429, "rate_limited", 1, duration)
            return ProviderFetchResult(
                source_id=source_id,
                source_name=source_name,
                source_type=source_type,
                status=STATUS_RATE_LIMITED,
                articles=[],
                items_count=0,
                duration_ms=duration,
                error_message=rate_limit_message,
                http_status=429,
            )

        finalize_once(resp.status_code, "provider_error", 1, duration)
        return ProviderFetchResult(
            source_id=source_id,
            source_name=source_name,
            source_type=source_type,
            status=STATUS_PROVIDER_UNAVAILABLE,
            articles=[],
            items_count=0,
            duration_ms=duration,
            error_message=f"{error_prefix} returned HTTP {resp.status_code}",
            http_status=resp.status_code,
        )
    except requests.exceptions.Timeout:
        dur = (time.perf_counter() - start_time) * 1000
        finalize_once(None, "timeout", 1, dur)
        return ProviderFetchResult(
            source_id=source_id,
            source_name=source_name,
            source_type=source_type,
            status=STATUS_TIMEOUT,
            articles=[],
            items_count=0,
            duration_ms=dur,
            error_message=timeout_message,
        )
    except Exception as exc:
        dur = (time.perf_counter() - start_time) * 1000
        finalize_once(
            None,
            "error" if req_dispatched else "canceled",
            1 if req_dispatched else 0,
            dur,
        )
        return ProviderFetchResult(
            source_id=source_id,
            source_name=source_name,
            source_type=source_type,
            status=STATUS_INVALID_RESPONSE,
            articles=[],
            items_count=0,
            duration_ms=dur,
            error_message=sanitize_text(str(exc)),
        )


def classify_probe_http_failure(
    status_code: int,
    duration_ms: float,
    *,
    auth_codes: Tuple[int, ...],
    auth_message: str,
    rate_limit_message: str,
    unavailable_prefix: str,
) -> Dict[str, Any]:
    """Classifies non-200 HTTP responses for provider connectivity probes."""
    if status_code in auth_codes:
        return {
            "success": False,
            "status": "authentication_failed",
            "message": auth_message,
            "http_status": status_code,
            "latency_ms": duration_ms,
        }
    if status_code == 429:
        return {
            "success": False,
            "status": "rate_limited",
            "message": rate_limit_message,
            "http_status": 429,
            "latency_ms": duration_ms,
        }
    return {
        "success": False,
        "status": "provider_unavailable",
        "message": f"{unavailable_prefix} (HTTP {status_code}).",
        "http_status": status_code,
        "latency_ms": duration_ms,
    }


def classify_probe_exception(
    exc: Exception,
    started: float,
    *,
    timeout_message: str,
) -> Dict[str, Any]:
    """Classifies timeout or unexpected exceptions during provider connectivity probes."""
    latency_ms = (time.perf_counter() - started) * 1000
    if isinstance(exc, requests.exceptions.Timeout):
        return {
            "success": False,
            "status": "timeout",
            "message": timeout_message,
            "http_status": None,
            "latency_ms": latency_ms,
        }
    return {
        "success": False,
        "status": "error",
        "message": sanitize_text(str(exc)),
        "http_status": None,
        "latency_ms": latency_ms,
    }
