"""Opt-in live connectivity checks for external providers.

These tests hit the real internet and must never run as part of the ordinary
suite. Enable them explicitly:

    NEWS_DATA_LIVE_TESTS=1 pytest tests/test_live_ingestion.py
    GDELT_LIVE_TESTS=1 pytest tests/test_live_ingestion.py

Each check is a *single*, bounded request. GDELT in particular is known to block
an egress IP for a while after a 429, so the live check never retries and never
loops: one attempt, one classification, and the honest result is reported.

Nothing here prints or asserts on a credential value.
"""

from __future__ import annotations

import os

import pytest

from src.ingestion.gdelt import GdeltClient
from src.ingestion.models import (
    STATUS_AUTH_FAILED,
    STATUS_DISABLED,
    STATUS_FORBIDDEN,
    STATUS_NO_RESULTS,
    STATUS_PROVIDER_UNAVAILABLE,
    STATUS_QUOTA_EXCEEDED,
    STATUS_RATE_LIMITED,
    STATUS_SUCCESS,
    STATUS_TIMEOUT,
)
from src.ingestion.newsdata import NewsDataClient

# Result vocabulary required by the phase specification.
CONNECTED_WITH_RESULTS = "CONNECTED_WITH_RESULTS"
CONNECTED_EMPTY = "CONNECTED_EMPTY"
MISSING_CREDENTIALS = "MISSING_CREDENTIALS"
AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
RATE_LIMITED = "RATE_LIMITED"
QUOTA_EXHAUSTED = "QUOTA_EXHAUSTED"
UPSTREAM_ERROR = "UPSTREAM_ERROR"
NETWORK_ERROR = "NETWORK_ERROR"
NOT_TESTED = "NOT_TESTED"

CLASSIFICATION_BY_STATUS = {
    STATUS_SUCCESS: CONNECTED_WITH_RESULTS,
    STATUS_NO_RESULTS: CONNECTED_EMPTY,
    STATUS_DISABLED: MISSING_CREDENTIALS,
    STATUS_AUTH_FAILED: AUTHENTICATION_FAILED,
    STATUS_FORBIDDEN: AUTHENTICATION_FAILED,
    STATUS_RATE_LIMITED: RATE_LIMITED,
    STATUS_QUOTA_EXCEEDED: QUOTA_EXHAUSTED,
    STATUS_TIMEOUT: NETWORK_ERROR,
    STATUS_PROVIDER_UNAVAILABLE: UPSTREAM_ERROR,
}


def classify(status: str) -> str:
    return CLASSIFICATION_BY_STATUS.get(status, NOT_TESTED)


def _live_gdelt() -> bool:
    return os.environ.get("GDELT_LIVE_TESTS", "").strip() == "1"


def _live_newsdata() -> bool:
    return os.environ.get("NEWSDATA_LIVE_TESTS", "").strip() in {"1", "true", "yes"}


@pytest.mark.skipif(not _live_gdelt(), reason="set GDELT_LIVE_TESTS=1 to run")
def test_live_gdelt_single_bounded_request():
    # One request, no retries: a blocked IP must not be hammered further.
    client = GdeltClient(max_retries=0)
    result = client.fetch_articles(keyword="India", timespan="24h", max_records=5)
    outcome = classify(result.status)

    assert outcome in {
        CONNECTED_WITH_RESULTS,
        CONNECTED_EMPTY,
        RATE_LIMITED,
        UPSTREAM_ERROR,
        NETWORK_ERROR,
        NOT_TESTED,
    }, f"unexpected GDELT live outcome: {outcome}"
    # Bounded request discipline holds live too.
    assert result.requests_issued <= 1
    if outcome == CONNECTED_WITH_RESULTS:
        assert result.articles
        assert all(a.url and a.title for a in result.articles)


@pytest.mark.skipif(not _live_newsdata(), reason="set NEWSDATA_LIVE_TESTS=1 to run")
def test_live_newsdata_single_bounded_request():
    client = NewsDataClient(max_retries=0, max_pages_per_run=1)
    if not client.is_configured:
        pytest.skip("NEWSDATA_API_KEY is not configured; nothing to verify live")

    result = client.fetch_profile(profile="india_publishers", max_pages=1)
    outcome = classify(result.status)

    assert outcome in {
        CONNECTED_WITH_RESULTS,
        CONNECTED_EMPTY,
        AUTHENTICATION_FAILED,
        RATE_LIMITED,
        QUOTA_EXHAUSTED,
        UPSTREAM_ERROR,
        NETWORK_ERROR,
        NOT_TESTED,
    }, f"unexpected NewsData live outcome: {outcome}"
    # The key must never appear in any diagnostic the caller can see.
    assert client.api_key not in (result.error_message or "")
    assert result.pages_completed <= 1


def test_live_classification_vocabulary_is_stable():
    """Guards the reported vocabulary even when the live tests are skipped."""
    assert classify(STATUS_SUCCESS) == CONNECTED_WITH_RESULTS
    assert classify(STATUS_QUOTA_EXCEEDED) == QUOTA_EXHAUSTED
    assert classify(STATUS_AUTH_FAILED) == AUTHENTICATION_FAILED
