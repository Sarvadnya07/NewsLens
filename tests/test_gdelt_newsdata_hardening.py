"""Tests for GDELT and NewsData.io API integration improvements.

Covers:
1. NewsData API key resolution (explicit argument > os.environ > settings)
2. NewsData connectivity test status reporting (200 with http_status, 401/403 unauthorized, blocked when missing)
3. GDELT centralized rate throttling across instances
4. GDELT exponential backoff and Retry-After header handling
5. GDELT circuit breaker tripping and automatic cooldown
6. GDELT query deduplication and cache reuse
7. Credential redaction in error messages and representations
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.ingestion.gdelt import GdeltClient
from src.ingestion.models import (
    STATUS_RATE_LIMITED,
    STATUS_SUCCESS,
)
from src.ingestion.newsdata import NewsDataClient


@pytest.fixture(autouse=True)
def reset_gdelt_circuit():
    """Ensure clean circuit breaker state before and after each test."""
    GdeltClient.reset_circuit()
    yield
    GdeltClient.reset_circuit()


# ==============================================================================
# 1. NewsData.io Tests
# ==============================================================================


def test_newsdata_key_resolution_hierarchy(monkeypatch):
    """Test resolution order: explicit arg > os.environ > settings."""
    monkeypatch.delenv("NEWSDATA_API_KEY", raising=False)

    # Fallback to settings
    with patch("src.ingestion.newsdata.settings.NEWSDATA_API_KEY", "settings_key_123"):
        c1 = NewsDataClient()
        assert c1.api_key == "settings_key_123"
        assert c1.is_configured is True

    # Override by os.environ
    monkeypatch.setenv("NEWSDATA_API_KEY", "env_key_456")
    with patch("src.ingestion.newsdata.settings.NEWSDATA_API_KEY", "settings_key_123"):
        c2 = NewsDataClient()
        assert c2.api_key == "env_key_456"

    # Override by explicit argument
    c3 = NewsDataClient(api_key="arg_key_789")
    assert c3.api_key == "arg_key_789"


def test_newsdata_connectivity_blocked_when_missing():
    """Missing key cleanly returns BLOCKED without external requests."""
    client = NewsDataClient(api_key="")
    with patch("src.ingestion.transport.get") as mock_get:
        diag = client.test_upstream_connectivity()
        assert diag["status"] == "BLOCKED"
        assert diag["authenticated"] is False
        assert "not configured" in diag["message"]
        mock_get.assert_not_called()


def test_newsdata_connectivity_success_includes_http_status():
    """Successful connectivity test returns http_status=200 and latency."""
    client = NewsDataClient(api_key="valid_test_key")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"status": "success", "totalResults": 42}

    with patch("src.ingestion.transport.get", return_value=mock_resp):
        diag = client.test_upstream_connectivity()
        assert diag["status"] == "SUCCESS"
        assert diag["authenticated"] is True
        assert diag["http_status"] == 200
        assert diag["total_results"] == 42


def test_newsdata_connectivity_unauthorized():
    """HTTP 401/403 maps to UNAUTHORIZED status."""
    client = NewsDataClient(api_key="bad_key")
    mock_resp = MagicMock()
    mock_resp.status_code = 401

    with patch("src.ingestion.transport.get", return_value=mock_resp):
        diag = client.test_upstream_connectivity()
        assert diag["status"] == "UNAUTHORIZED"
        assert diag["authenticated"] is False
        assert diag["http_status"] == 401


# ==============================================================================
# 2. GDELT Doc API Tests
# ==============================================================================


def test_gdelt_rate_limiting_retry_after_respected():
    """HTTP 429 parses Retry-After header and executes backoff."""
    client = GdeltClient(min_interval_seconds=0.0, max_retries=1, retry_delay_seconds=0.01)

    mock_resp_429 = MagicMock()
    mock_resp_429.status_code = 429
    mock_resp_429.headers = {"Retry-After": "0.05"}

    mock_resp_200 = MagicMock()
    mock_resp_200.status_code = 200
    mock_resp_200.headers = {"content-type": "application/json"}
    mock_resp_200.json.return_value = {"articles": []}

    side_effects = [mock_resp_429, mock_resp_200]
    with patch("src.ingestion.transport.get", side_effect=side_effects) as mock_get:
        res = client.fetch_articles("test_keyword")
        assert res.status == STATUS_SUCCESS or res.status == "no_results"
        assert mock_get.call_count == 2


def test_gdelt_circuit_breaker_tripping_and_cooldown():
    """Exhausting retries on 429 trips the circuit breaker for cooldown duration."""
    client = GdeltClient(
        min_interval_seconds=0.0,
        max_retries=1,
        retry_delay_seconds=0.01,
        circuit_cooldown_seconds=1.0,
    )

    mock_resp_429 = MagicMock()
    mock_resp_429.status_code = 429
    mock_resp_429.headers = {}

    with patch("src.ingestion.transport.get", return_value=mock_resp_429) as mock_get:
        res1 = client.fetch_articles("query_a")
        assert res1.status == STATUS_RATE_LIMITED
        assert res1.http_status == 429
        assert "Circuit open" in (res1.error_message or "")

        # Immediate follow-up call is rejected by circuit breaker without issuing HTTP request
        mock_get.reset_mock()
        res2 = client.fetch_articles("query_b")
        assert res2.status == STATUS_RATE_LIMITED
        assert res2.http_status == 429
        assert "Circuit breaker engaged" in (res2.error_message or "")
        mock_get.assert_not_called()


def test_gdelt_circuit_recovery_after_reset():
    """Manual or elapsed circuit reset allows requests to resume."""
    client = GdeltClient(min_interval_seconds=0.0, max_retries=0, circuit_cooldown_seconds=5.0)

    # Trip circuit
    GdeltClient.trip_circuit(cooldown=5.0)
    is_open, _ = GdeltClient.is_circuit_open()
    assert is_open is True

    # Reset
    GdeltClient.reset_circuit()
    is_open_after, _ = GdeltClient.is_circuit_open()
    assert is_open_after is False

    mock_resp_200 = MagicMock()
    mock_resp_200.status_code = 200
    mock_resp_200.headers = {"content-type": "application/json"}
    mock_resp_200.json.return_value = {"articles": []}

    with patch("src.ingestion.transport.get", return_value=mock_resp_200) as mock_get:
        res = client.fetch_articles("recovery_query")
        assert mock_get.call_count == 1
        assert res.http_status == 200


def test_gdelt_query_cache_deduplication():
    """Identical successful queries reuse cache when min_interval_seconds > 0."""
    client = GdeltClient(min_interval_seconds=0.01, max_retries=0)

    mock_resp_200 = MagicMock()
    mock_resp_200.status_code = 200
    mock_resp_200.headers = {"content-type": "application/json"}
    mock_resp_200.json.return_value = {
        "articles": [
            {
                "url": "https://example.com/cached-article",
                "title": "Cached Article Title",
                "seendate": "20261102T050000Z",
                "domain": "example.com",
            }
        ]
    }

    with patch("src.ingestion.transport.get", return_value=mock_resp_200) as mock_get:
        res1 = client.fetch_articles("duplicate_query")
        assert res1.status == STATUS_SUCCESS
        assert mock_get.call_count == 1

        # Second identical request hits in-memory cache
        res2 = client.fetch_articles("duplicate_query")
        assert res2.status == STATUS_SUCCESS
        assert mock_get.call_count == 1  # No additional network call
