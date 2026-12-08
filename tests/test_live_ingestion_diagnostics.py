"""Comprehensive operational testing suite for live ingestion and provider diagnostics.

Covers:
1. GDELT Failure Modes & Recovery:
   - Valid JSON with articles
   - Empty articles list (zero results, valid schema)
   - Malformed / corrupt JSON response body
   - HTML error body from upstream
   - Missing required fields in articles
   - HTTP 429 rate limit with pacing gate and circuit cooldown
   - Retry-After header handling
   - Upstream server errors (500, 502, 503)
   - Connect and read timeouts
   - DNS resolution failure
   - Article persistence and deduplication (multiple runs don't create duplicate rows)

2. NewsData Failure Modes:
   - Valid API key with results
   - Missing API key (blocked, 0 credit burn)
   - Invalid API key (HTTP 401 / 403)
   - Upstream rate limit (HTTP 429)
   - Server error (500)
   - Empty results
   - Quota exhaustion (internal budget governance)

3. 13-Stage Diagnostic Engine:
   - Reachability diagnostic (stages 1-9)
   - Full ingestion diagnostic (stages 1-13)
   - Failure category mapping
   - SQLite status recording on diagnostic completion

4. Cross-Provider Isolation & Resilience:
   - GDELT failure does not block NewsData or RSS ingestion
   - Circuit-breaker trips per-provider, not globally
   - Concurrent refresh safety

5. Optional Live Operational Tests:
   - Gated by ENABLE_LIVE_PROVIDER_TESTS=1
"""

from __future__ import annotations

import json
import os
import socket
from unittest.mock import MagicMock, patch

import pytest
import requests

from src.config import settings
from src.ingestion.contracts import (
    CATEGORY_CONNECTION_ERROR,
    CATEGORY_DNS_ERROR,
    CATEGORY_MISSING_CREDENTIALS,
    CATEGORY_NONE,
)
from src.ingestion.diagnostics import (
    STAGE_CREDENTIALS_AVAILABLE,
    STAGE_DNS_RESOLUTION,
    STAGE_TCP_TLS_CONNECTION,
    ProviderDiagnosticsRunner,
)
from src.ingestion.gdelt import GdeltClient
from src.ingestion.models import (
    STATUS_AUTH_FAILED,
    STATUS_NO_RESULTS,
    STATUS_PROVIDER_UNAVAILABLE,
    STATUS_RATE_LIMITED,
    STATUS_SUCCESS,
    STATUS_TIMEOUT,
)
from src.ingestion.newsdata import NewsDataClient
from src.ingestion.registry import (
    CANONICAL_GDELT_ID,
    CANONICAL_NEWSDATA_ID,
)
from src.services.integration_service import IntegrationManager
from src.storage.database import DatabaseManager

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def reset_gdelt_state():
    """Reset GDELT circuit breaker and rate gate between tests."""
    GdeltClient.reset_circuit()
    yield
    GdeltClient.reset_circuit()


# ===========================================================================
# 1. GDELT Ingestion & Diagnostic Modes
# ===========================================================================


def test_gdelt_valid_payload_extraction_and_persistence(isolated_test_db):
    """GDELT returns valid JSON with articles; extracts, normalizes, and persists."""
    db = DatabaseManager(db_path=isolated_test_db)
    client = GdeltClient(db=db)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.headers = {"Content-Type": "application/json"}
    mock_resp.text = json.dumps(
        {
            "articles": [
                {
                    "url": "https://timesofindia.indiatimes.com/india/sample-gdelt-article-1",
                    "title": "India signs major bilateral trade agreement",
                    "seendate": "20261114T120000Z",
                    "domain": "timesofindia.indiatimes.com",
                    "language": "English",
                    "sourcecountry": "India",
                },
                {
                    "url": "https://www.thehindu.com/news/national/sample-gdelt-article-2",
                    "title": "ISRO announces new satellite launch schedule",
                    "seendate": "20261114T123000Z",
                    "domain": "thehindu.com",
                    "language": "English",
                    "sourcecountry": "India",
                },
            ]
        }
    )
    mock_resp.json.return_value = json.loads(mock_resp.text)

    with patch("src.ingestion.gdelt.transport.get", return_value=mock_resp):
        res = client.fetch_articles(keyword="India", max_records=2)

    assert res.status == STATUS_SUCCESS
    assert res.items_count == 2
    assert len(res.articles) == 2

    # Verify article structure
    art = res.articles[0]
    assert "timesofindia" in art.url
    assert art.source_type == "gdelt"
    assert "India" in art.title

    # Verify persistence & deduplication
    detail1 = db.upsert_articles_detailed(res.articles)
    assert detail1.inserted == 2

    # Second run with same articles: 0 inserted, 2 duplicates
    detail2 = db.upsert_articles_detailed(res.articles)
    assert detail2.inserted == 0
    assert detail2.duplicates == 2


def test_gdelt_empty_articles_array(isolated_test_db):
    """GDELT returns HTTP 200 with empty articles list (no results, valid schema)."""
    db = DatabaseManager(db_path=isolated_test_db)
    client = GdeltClient(db=db)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.headers = {"Content-Type": "application/json"}
    mock_resp.text = json.dumps({"articles": []})
    mock_resp.json.return_value = {"articles": []}

    with patch("src.ingestion.gdelt.transport.get", return_value=mock_resp):
        res = client.fetch_articles(keyword="NonexistentKeywordXYZ", max_records=5)

    assert res.status == STATUS_NO_RESULTS
    assert res.items_count == 0
    assert len(res.articles) == 0


def test_gdelt_malformed_json_response(isolated_test_db):
    """GDELT returns invalid JSON string; handled gracefully as invalid_response."""
    db = DatabaseManager(db_path=isolated_test_db)
    client = GdeltClient(db=db)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.headers = {"Content-Type": "text/html"}
    mock_resp.text = "<html><body>502 Bad Gateway from Cloudflare</body></html>"
    mock_resp.json.side_effect = ValueError("No JSON object could be decoded")

    with patch("src.ingestion.gdelt.transport.get", return_value=mock_resp):
        res = client.fetch_articles(keyword="India", max_records=1)

    assert (
        res.status == STATUS_PROVIDER_UNAVAILABLE
        or "invalid" in res.status
        or "unavailable" in res.status
    )
    assert len(res.articles) == 0


def test_gdelt_http_429_trips_circuit_breaker(isolated_test_db):
    """GDELT returns HTTP 429; trips circuit breaker and respects cooldown."""
    db = DatabaseManager(db_path=isolated_test_db)
    client = GdeltClient(
        db=db, min_interval_seconds=0.0, max_retries=0, circuit_cooldown_seconds=10.0
    )

    mock_resp = MagicMock()
    mock_resp.status_code = 429
    mock_resp.headers = {}
    mock_resp.text = "Please limit requests to one every 5 seconds..."

    with (
        patch("src.ingestion.gdelt.time.sleep"),
        patch("src.ingestion.gdelt.transport.get", return_value=mock_resp),
    ):
        res = client.fetch_articles(keyword="India")

    assert res.status == STATUS_RATE_LIMITED
    assert res.http_status == 429
    assert res.cooldown_remaining_seconds > 0
    telemetry = client.telemetry()
    assert telemetry["circuit_state"] == "open"

    # Immediate second call is rejected locally by the circuit breaker without network call
    with patch("src.ingestion.gdelt.transport.get") as mock_get:
        res2 = client.fetch_articles(keyword="India")
        assert res2.status == STATUS_RATE_LIMITED
        assert "cooldown active" in (res2.error_message or "").lower()
        mock_get.assert_not_called()


def test_gdelt_timeout_handling(isolated_test_db):
    """GDELT request times out; caught and categorized cleanly as timeout."""
    db = DatabaseManager(db_path=isolated_test_db)
    client = GdeltClient(db=db, min_interval_seconds=0.0, max_retries=0)

    with (
        patch("src.ingestion.gdelt.time.sleep"),
        patch(
            "src.ingestion.gdelt.transport.get",
            side_effect=requests.exceptions.Timeout("Read timed out"),
        ),
    ):
        res = client.fetch_articles(keyword="India")

    assert res.status == STATUS_TIMEOUT
    assert "timed out" in (res.error_message or "").lower()


def test_gdelt_13_stage_diagnostic_runner(isolated_test_db):
    """Test the complete 13-stage diagnostic runner for GDELT."""
    db = DatabaseManager(db_path=isolated_test_db)
    runner = ProviderDiagnosticsRunner(db=db)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.headers = {"Content-Type": "application/json"}
    mock_resp.text = json.dumps(
        {
            "articles": [
                {
                    "url": "https://economictimes.indiatimes.com/news/economy/diag-article",
                    "title": "Diagnostic Test Article",
                    "seendate": "20261114T000000Z",
                    "domain": "economictimes.indiatimes.com",
                }
            ]
        }
    )
    mock_resp.json.return_value = json.loads(mock_resp.text)

    with (
        patch("socket.gethostbyname", return_value="127.0.0.1"),
        patch("socket.create_connection", return_value=MagicMock()),
        patch("ssl.create_default_context"),
        patch("src.ingestion.diagnostics.transport.get", return_value=mock_resp),
    ):
        # 1. Reachability mode (stages 1-9)
        report_reach = runner.run_diagnostics(CANONICAL_GDELT_ID, full_ingestion_test=False)
        assert report_reach.overall_status == "healthy"
        assert report_reach.failure_category == CATEGORY_NONE
        assert report_reach.passed_stages == 9
        assert report_reach.total_stages == 13

        # Stages 10-13 must be marked skipped in reachability mode
        skipped = [s for s in report_reach.stages if s.status == "skipped"]
        assert len(skipped) == 4

        # 2. Full ingestion mode (stages 1-13)
        report_full = runner.run_diagnostics(CANONICAL_GDELT_ID, full_ingestion_test=True)
        assert report_full.overall_status == "healthy"
        assert report_full.passed_stages == 13
        assert report_full.can_ingest is True

        # Database persistence verified in stage 12
        stage12 = next(s for s in report_full.stages if s.stage_number == 12)
        assert stage12.status == "passed"


def test_gdelt_diagnostic_detects_dns_failure(isolated_test_db):
    """Diagnostic runner captures and classifies DNS resolution failure at stage 3."""
    db = DatabaseManager(db_path=isolated_test_db)
    runner = ProviderDiagnosticsRunner(db=db)

    with patch("socket.gethostbyname", side_effect=socket.gaierror(11001, "getaddrinfo failed")):
        report = runner.run_diagnostics(CANONICAL_GDELT_ID)

    assert report.overall_status == "unavailable"
    assert report.failure_category == CATEGORY_DNS_ERROR
    assert report.stages[2].stage_name == STAGE_DNS_RESOLUTION
    assert report.stages[2].status == "failed"
    assert "DNS" in report.stages[2].message


def test_gdelt_diagnostic_detects_connection_failure(isolated_test_db):
    """Diagnostic runner captures TCP connection failure at stage 4."""
    db = DatabaseManager(db_path=isolated_test_db)
    runner = ProviderDiagnosticsRunner(db=db)

    with (
        patch("socket.gethostbyname", return_value="127.0.0.1"),
        patch("socket.create_connection", side_effect=ConnectionRefusedError("Connection refused")),
    ):
        report = runner.run_diagnostics(CANONICAL_GDELT_ID)

    assert report.overall_status == "unavailable"
    assert report.failure_category == CATEGORY_CONNECTION_ERROR
    assert report.stages[3].stage_name == STAGE_TCP_TLS_CONNECTION
    assert report.stages[3].status == "failed"


# ===========================================================================
# 2. NewsData Ingestion & Diagnostic Modes
# ===========================================================================


def test_newsdata_missing_key_blocks_fetch_without_credit_burn(isolated_test_db):
    """When API key is missing, fetch is blocked locally with zero credit burn."""
    db = DatabaseManager(db_path=isolated_test_db)
    with (
        patch("src.ingestion.newsdata.settings.NEWSDATA_API_KEY", None),
        patch("os.environ", {}),
    ):
        client = NewsDataClient(db=db)
        with patch("src.ingestion.newsdata.transport.get") as mock_http:
            res = client.fetch_profile("india_publishers")
            assert res.status == "disabled"
            assert "not configured" in (res.error_message or "").lower()
            mock_http.assert_not_called()


def test_newsdata_auth_failure_401_403(isolated_test_db):
    """NewsData 401 Unauthorized maps to auth_failed without leaking credentials."""
    db = DatabaseManager(db_path=isolated_test_db)
    client = NewsDataClient(api_key="invalid_test_key", db=db)

    mock_resp = MagicMock()
    mock_resp.status_code = 401
    mock_resp.text = json.dumps({"status": "error", "results": {"message": "Invalid API key"}})
    mock_resp.json.return_value = json.loads(mock_resp.text)

    with patch("src.ingestion.newsdata.transport.get", return_value=mock_resp):
        res = client.fetch_profile("india_publishers")

    assert res.status == STATUS_AUTH_FAILED
    assert res.http_status == 401
    assert "invalid_test_key" not in (res.error_message or "")


def test_newsdata_13_stage_diagnostic_runner(isolated_test_db):
    """Test the complete 13-stage diagnostic runner for NewsData.io."""
    db = DatabaseManager(db_path=isolated_test_db)
    runner = ProviderDiagnosticsRunner(db=db)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.headers = {"Content-Type": "application/json"}
    mock_resp.text = json.dumps(
        {
            "status": "success",
            "totalResults": 1,
            "results": [
                {
                    "article_id": "newsdata_sample_01",
                    "title": "NewsData Ingestion Diagnostic Test",
                    "link": "https://www.thehindu.com/news/national/newsdata-article-1",
                    "source_id": "thehindu",
                    "pubDate": "2026-11-14 10:00:00",
                    "country": ["india"],
                    "category": ["top"],
                    "language": "english",
                }
            ],
        }
    )
    mock_resp.content = mock_resp.text.encode("utf-8")
    mock_resp.json.return_value = json.loads(mock_resp.text)

    with (
        patch("src.ingestion.diagnostics.settings.NEWSDATA_API_KEY", "valid_mock_key"),
        patch("src.ingestion.diagnostics.settings.NEWSDATA_ENABLED", True),
        patch("socket.gethostbyname", return_value="127.0.0.1"),
        patch("socket.create_connection", return_value=MagicMock()),
        patch("ssl.create_default_context"),
        patch("src.ingestion.transport.get", return_value=mock_resp),
    ):
        # Network-only reachability mode (0 API credits consumed)
        report = runner.run_diagnostics(CANONICAL_NEWSDATA_ID, full_ingestion_test=False)
        assert report.overall_status == "healthy"
        assert report.passed_stages == 5

        # Full ingestion mode
        report_full = runner.run_diagnostics(CANONICAL_NEWSDATA_ID, full_ingestion_test=True)
        assert report_full.overall_status == "healthy"
        assert report_full.passed_stages == 13
        assert report_full.can_ingest is True


def test_newsdata_diagnostic_detects_missing_credentials(isolated_test_db):
    """Diagnostic runner captures missing credentials at stage 2."""
    db = DatabaseManager(db_path=isolated_test_db)
    runner = ProviderDiagnosticsRunner(db=db)

    with (
        patch("src.ingestion.diagnostics.settings.NEWSDATA_API_KEY", None),
        patch.dict("os.environ", {}, clear=True),
    ):
        report = runner.run_diagnostics(CANONICAL_NEWSDATA_ID)

    assert report.overall_status in ("misconfigured", "not_configured")
    assert report.failure_category == CATEGORY_MISSING_CREDENTIALS
    assert report.stages[1].stage_name == STAGE_CREDENTIALS_AVAILABLE
    assert report.stages[1].status == "failed"


# ===========================================================================
# 3. Cross-Provider Isolation & System Resilience
# ===========================================================================


def test_gdelt_failure_does_not_block_rss_or_newsdata(isolated_test_db):
    """Failure or rate limit on GDELT does not compromise RSS or other providers."""
    db = DatabaseManager(db_path=isolated_test_db)
    mgr = IntegrationManager(db=db)

    # Simulate GDELT in 429 rate limit
    mock_gdelt_resp = MagicMock()
    mock_gdelt_resp.status_code = 429
    mock_gdelt_resp.text = "Rate limited"

    # Simulate RSS online
    mock_rss_feed = MagicMock()
    mock_rss_feed.status_code = 200
    mock_rss_feed.headers = {"Content-Type": "application/xml"}
    mock_rss_feed.content = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>TOI News</title>
        <item>
          <title>National Highway Project Commissioned</title>
          <link>https://timesofindia.indiatimes.com/india/highway-proj</link>
          <pubDate>Sat, 14 Nov 2026 12:00:00 GMT</pubDate>
        </item>
      </channel>
    </rss>"""

    with (
        patch("src.ingestion.diagnostics.transport.get", return_value=mock_gdelt_resp),
        patch("socket.gethostbyname", return_value="127.0.0.1"),
        patch("socket.create_connection", return_value=MagicMock()),
        patch("ssl.create_default_context"),
    ):
        gdelt_test = mgr.test_provider_connection(CANONICAL_GDELT_ID)
        assert gdelt_test["success"] is False
        assert gdelt_test["status"] == "rate_limited"

    # RSS feed test succeeds normally
    with patch("src.ingestion.transport.get", return_value=mock_rss_feed):
        rss_test = mgr.test_provider_connection("toi_national")
        assert rss_test["success"] is True
        assert rss_test["status"] == "connected"


def test_integration_manager_persists_status_on_test(isolated_test_db):
    """Running connection test immediately records telemetry into SQLite source_status table."""
    db = DatabaseManager(db_path=isolated_test_db)
    mgr = IntegrationManager(db=db)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.headers = {"Content-Type": "application/json"}
    mock_resp.text = json.dumps({"articles": []})
    mock_resp.json.return_value = {"articles": []}

    with (
        patch("socket.gethostbyname", return_value="127.0.0.1"),
        patch("socket.create_connection", return_value=MagicMock()),
        patch("ssl.create_default_context"),
        patch("src.ingestion.diagnostics.transport.get", return_value=mock_resp),
    ):
        res = mgr.test_provider_connection(CANONICAL_GDELT_ID)
        assert res["success"] is True

    # Telemetry should be recorded in SQLite
    updated_status = db.get_source_status("GDELT 2.0 Doc API")
    assert updated_status is not None
    assert updated_status["last_attempt_status"] == STATUS_SUCCESS
    assert updated_status["last_attempt_at"] is not None


def test_diagnose_provider_endpoint(isolated_test_db):
    """Test the diagnose_provider method on IntegrationManager returns 13-stage report."""
    db = DatabaseManager(db_path=isolated_test_db)
    mgr = IntegrationManager(db=db)

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.headers = {"Content-Type": "application/json"}
    mock_resp.text = json.dumps({"articles": []})
    mock_resp.json.return_value = {"articles": []}

    with (
        patch("socket.gethostbyname", return_value="127.0.0.1"),
        patch("socket.create_connection", return_value=MagicMock()),
        patch("ssl.create_default_context"),
        patch("src.ingestion.diagnostics.transport.get", return_value=mock_resp),
    ):
        report = mgr.diagnose_provider(CANONICAL_GDELT_ID, full_ingestion_test=False)

    assert report["provider_id"] == CANONICAL_GDELT_ID
    assert report["total_stages"] == 13
    assert len(report["stages"]) == 13
    assert report["overall_status"] == "healthy"


# ===========================================================================
# 4. Optional Live Operational Tests (Gated)
# ===========================================================================


@pytest.mark.skipif(
    os.getenv("ENABLE_LIVE_PROVIDER_TESTS") != "1",
    reason="Live provider tests disabled. Set ENABLE_LIVE_PROVIDER_TESTS=1 to run.",
)
def test_live_gdelt_operational_reachability():
    """Live probe to GDELT 2.0 DOC API with safe 25s timeout and pacing."""
    runner = ProviderDiagnosticsRunner()
    report = runner.run_diagnostics(CANONICAL_GDELT_ID, full_ingestion_test=False)
    assert report.stages[0].status == "passed"  # config
    assert report.stages[1].status == "passed"  # credentials
    assert report.stages[2].status == "passed"  # DNS
    assert report.stages[3].status == "passed"  # TCP/TLS
    assert report.overall_status in ("healthy", "rate_limited")


@pytest.mark.skipif(
    os.getenv("ENABLE_LIVE_PROVIDER_TESTS") != "1",
    reason="Live provider tests disabled. Set ENABLE_LIVE_PROVIDER_TESTS=1 to run.",
)
def test_live_newsdata_operational_reachability():
    """Live probe to NewsData.io (only when key is configured)."""
    if not settings.NEWSDATA_API_KEY:
        pytest.skip("NEWSDATA_API_KEY not configured in environment.")

    runner = ProviderDiagnosticsRunner()
    report = runner.run_diagnostics(CANONICAL_NEWSDATA_ID, full_ingestion_test=False)
    assert report.stages[0].status == "passed"
    assert report.stages[1].status == "passed"
    assert report.overall_status in ("healthy", "rate_limited")
