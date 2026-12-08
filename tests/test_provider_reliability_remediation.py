"""Regression tests for GDELT rate-limit & NewsData.io quota/config remediation."""

from __future__ import annotations

import json
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Optional
from unittest.mock import MagicMock, patch

import pytest

from src.config import settings
from src.ingestion.diagnostics import ProviderDiagnosticsRunner
from src.ingestion.gdelt import GdeltClient
from src.ingestion.models import (
    STATUS_AUTH_FAILED,
    STATUS_FORBIDDEN,
    STATUS_QUOTA_EXCEEDED,
    STATUS_RATE_LIMITED,
    STATUS_SUCCESS,
)
from src.ingestion.newsdata import NewsDataClient
from src.storage.database import DatabaseManager


class FakeResponse:
    def __init__(
        self,
        status_code: int = 200,
        body: Any = None,
        headers: Optional[Dict[str, str]] = None,
        raw: Optional[bytes] = None,
        url: str = "https://example.com/api",
    ) -> None:
        self.status_code = status_code
        self.headers = headers or {}
        if raw is not None:
            self.content = raw
        elif body is None:
            self.content = b""
        else:
            self.content = json.dumps(body).encode("utf-8")
        self.text = self.content.decode("utf-8", errors="replace")
        self.url = url

    def json(self) -> Any:
        return json.loads(self.content.decode("utf-8"))

    def iter_content(self, chunk_size: int = 1024):  # pragma: no cover
        yield self.content

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture(autouse=True)
def _reset_gdelt_circuit():
    GdeltClient.reset_circuit()
    yield
    GdeltClient.reset_circuit()


@pytest.fixture()
def db(tmp_path: Path) -> DatabaseManager:
    return DatabaseManager(db_path=str(tmp_path / "provider_remediation.db"))


@contextmanager
def _mock_dns_tls():
    fake_tls = MagicMock()
    fake_tls.cipher.return_value = ("TLS_AES_256_GCM_SHA384", "TLSv1.3", 256)
    fake_ctx = MagicMock()
    fake_ctx.wrap_socket.return_value = fake_tls
    with (
        patch("socket.gethostbyname", return_value="1.2.3.4"),
        patch("socket.create_connection", return_value=MagicMock()),
        patch("ssl.create_default_context", return_value=fake_ctx),
    ):
        yield


# ----------------------------------------------------------------------- GDELT


def test_gdelt_default_pacing_and_cooldown_settings():
    assert float(settings.GDELT_MIN_INTERVAL_SECONDS) >= 15.0
    assert float(settings.GDELT_CIRCUIT_COOLDOWN_SECONDS) >= 60.0
    assert float(settings.GDELT_MAX_COOLDOWN_SECONDS) >= 1800.0
    assert float(getattr(settings, "GDELT_QUERY_CACHE_TTL_SECONDS", 300.0)) >= 300.0
    assert GdeltClient._cache_ttl >= 300.0


def test_gdelt_diagnostics_shares_rate_gate_with_ingestion(db):
    """Diagnostics must go through GdeltClient/RateGate and respect an open circuit."""
    client = GdeltClient(
        min_interval_seconds=0.0,
        max_retries=0,
        circuit_cooldown_seconds=60.0,
        db=db,
    )
    with patch("src.ingestion.transport.get", return_value=FakeResponse(status_code=429)):
        res = client.fetch_articles("India")
    assert res.status == STATUS_RATE_LIMITED

    runner = ProviderDiagnosticsRunner(db=db)
    with _mock_dns_tls(), patch("src.ingestion.transport.get") as http_call:
        report = runner.run_diagnostics("gdelt_doc_api", full_ingestion_test=False)

    http_call.assert_not_called()
    assert report.overall_status == "rate_limited"
    assert report.cooldown_remaining_seconds > 0


def test_gdelt_diagnostics_429_trips_shared_circuit_for_ingestion(db):
    """A 429 during diagnostics must open the shared SQLite circuit for ingestion."""
    runner = ProviderDiagnosticsRunner(db=db)
    with (
        _mock_dns_tls(),
        patch("src.ingestion.transport.get", return_value=FakeResponse(status_code=429)),
    ):
        report = runner.run_diagnostics("gdelt_doc_api", full_ingestion_test=False)

    assert report.overall_status == "rate_limited"
    assert report.cooldown_remaining_seconds >= 50.0

    # Subsequent ingestion client using the same SQLite DB must refuse without calling HTTP.
    ingestion_client = GdeltClient(db=db)
    with patch("src.ingestion.transport.get") as http_call:
        ingest_res = ingestion_client.fetch_articles("Economy")
    http_call.assert_not_called()
    assert ingest_res.status == STATUS_RATE_LIMITED


def test_gdelt_progressive_cooldown_doubles_and_caps_across_clients(db):
    c1 = GdeltClient(
        min_interval_seconds=0.0,
        max_retries=0,
        circuit_cooldown_seconds=0.2,
        max_cooldown_seconds=0.6,
        db=db,
    )
    with patch("src.ingestion.transport.get", return_value=FakeResponse(status_code=429)):
        r1 = c1.fetch_articles("q1")
    assert r1.status == STATUS_RATE_LIMITED
    assert 0.15 <= r1.cooldown_remaining_seconds <= 0.25

    # Advance past first cooldown so half-open probe fires and hits 429 again
    time.sleep(r1.cooldown_remaining_seconds + 0.05)
    c2 = GdeltClient(
        min_interval_seconds=0.0,
        max_retries=0,
        circuit_cooldown_seconds=0.2,
        max_cooldown_seconds=0.6,
        db=db,
    )
    with patch("src.ingestion.transport.get", return_value=FakeResponse(status_code=429)):
        r2 = c2.fetch_articles("q2")
    assert r2.status == STATUS_RATE_LIMITED
    assert 0.35 <= r2.cooldown_remaining_seconds <= 0.45

    # Third failure doubles to 0.8s but caps at 0.6s
    time.sleep(r2.cooldown_remaining_seconds + 0.05)
    with patch("src.ingestion.transport.get", return_value=FakeResponse(status_code=429)):
        r3 = c2.fetch_articles("q3")
    assert r3.status == STATUS_RATE_LIMITED
    assert r3.cooldown_remaining_seconds <= 0.6


def test_gdelt_plain_text_rate_limit_body_trips_circuit(db):
    client = GdeltClient(
        min_interval_seconds=0.0,
        max_retries=0,
        circuit_cooldown_seconds=60.0,
        db=db,
    )
    resp = FakeResponse(
        status_code=200,
        raw=b"Please limit requests to one every 5 seconds.",
        headers={"content-type": "text/plain"},
    )
    with patch("src.ingestion.transport.get", return_value=resp):
        res = client.fetch_articles("India")

    assert res.status == STATUS_RATE_LIMITED
    assert res.cooldown_remaining_seconds >= 54.0


def test_gdelt_query_cache_hit_and_expiry(db):
    client = GdeltClient(min_interval_seconds=1.0, max_retries=0, db=db)
    body = {
        "articles": [
            {
                "url": "https://example.com/story-1",
                "title": "Story 1",
                "seendate": "20261101T050000Z",
                "domain": "example.com",
            }
        ]
    }
    with patch("src.ingestion.transport.get", return_value=FakeResponse(body=body)) as call:
        first = client.fetch_articles("India", max_records=10)
        second = client.fetch_articles("india", max_records=10)

    assert first.status == STATUS_SUCCESS
    assert second.status == STATUS_SUCCESS
    assert second.from_cache is True
    assert call.call_count == 1

    # Simulate cache expiry
    with GdeltClient._class_lock:
        for k, (_, val) in list(GdeltClient._query_cache.items()):
            GdeltClient._query_cache[k] = (time.time() - 400.0, val)

    with patch("src.ingestion.transport.get", return_value=FakeResponse(body=body)) as call2:
        third = client.fetch_articles("India", max_records=10)
    assert third.from_cache is False
    assert call2.call_count == 1


def test_gdelt_concurrent_identical_queries_coalesce(db):
    client = GdeltClient(min_interval_seconds=1.0, max_retries=0, db=db)
    entered = threading.Event()
    release = threading.Event()
    body = {
        "articles": [
            {
                "url": "https://example.com/coalesce",
                "title": "Coalesced Story",
                "seendate": "20261101T050000Z",
                "domain": "example.com",
            }
        ]
    }

    def _slow_get(*args, **kwargs):
        entered.set()
        release.wait(timeout=5.0)
        return FakeResponse(body=body)

    results = []
    with patch("src.ingestion.transport.get", side_effect=_slow_get) as call:
        t1 = threading.Thread(target=lambda: results.append(client.fetch_articles("Coalition")))
        t2 = threading.Thread(target=lambda: results.append(client.fetch_articles("Coalition")))
        t1.start()
        assert entered.wait(timeout=5.0)
        t2.start()
        time.sleep(0.05)
        release.set()
        t1.join(timeout=5.0)
        t2.join(timeout=5.0)

    assert call.call_count == 1
    assert len(results) == 2
    assert all(r.status == STATUS_SUCCESS for r in results)


# -------------------------------------------------------------------- NewsData


def test_newsdata_missing_key_reports_not_configured(db):
    runner = ProviderDiagnosticsRunner(db=db)
    with patch.object(settings, "NEWSDATA_API_KEY", ""), patch.dict("os.environ", {}, clear=False):
        import os

        os.environ.pop("NEWSDATA_API_KEY", None)
        report = runner.run_diagnostics("newsdata_io", full_ingestion_test=False)
    assert report.overall_status == "not_configured"
    assert report.failure_category == "missing_credentials"


def test_newsdata_network_diagnostic_consumes_zero_requests_and_credits(db):
    runner = ProviderDiagnosticsRunner(db=db)
    with (
        patch.object(settings, "NEWSDATA_API_KEY", "pub_super_secret_key_12345"),
        _mock_dns_tls(),
        patch("src.ingestion.transport.get") as http_call,
    ):
        report = runner.run_diagnostics("newsdata_io", full_ingestion_test=False)

    http_call.assert_not_called()
    assert report.overall_status == "healthy"
    assert "0 credits" in report.sanitized_message.lower()
    assert "not tested" in report.sanitized_message.lower()
    assert "pub_super_secret_key_12345" not in json.dumps(report.to_dict())

    quota = db.get_provider_quota_telemetry("newsdata_io", daily_budget=50)
    assert quota["daily_requests_used"] == 0


def test_newsdata_full_ingestion_diagnostic_reserves_and_finalizes_quota(db):
    runner = ProviderDiagnosticsRunner(db=db)
    ok_body = {
        "status": "success",
        "totalResults": 1,
        "results": [
            {
                "link": "https://example.com/in-1",
                "title": "India Tech",
                "pubDate": "2026-11-01 05:00:00",
                "source_id": "example",
            }
        ],
    }
    with (
        patch.object(settings, "NEWSDATA_API_KEY", "pub_super_secret_key_12345"),
        _mock_dns_tls(),
        patch("src.ingestion.transport.get", return_value=FakeResponse(body=ok_body)) as http_call,
    ):
        report = runner.run_diagnostics("newsdata_io", full_ingestion_test=True)

    assert http_call.call_count == 1
    assert report.overall_status == "healthy"
    assert "pub_super_secret_key_12345" not in json.dumps(report.to_dict())

    quota = db.get_provider_quota_telemetry("newsdata_io", daily_budget=50)
    assert quota["daily_requests_used"] == 1


def test_newsdata_probe_credentials_classifies_auth_and_quota_and_respects_budget(db):
    client = NewsDataClient(
        api_key="pub_secret_xyz",
        db=db,
        daily_budget=2,
        rolling_15m_budget=2,
        min_interval_seconds=0.0,
    )

    with patch("src.ingestion.transport.get", return_value=FakeResponse(status_code=401)):
        res_401 = client.probe_credentials()
    assert res_401.status == STATUS_AUTH_FAILED
    assert "pub_secret_xyz" not in (res_401.error_message or "")

    with patch("src.ingestion.transport.get", return_value=FakeResponse(status_code=403)):
        res_403 = client.probe_credentials()
    assert res_403.status == STATUS_FORBIDDEN

    # Daily budget (2) is now exhausted -> 3rd probe must refuse without HTTP call.
    with patch("src.ingestion.transport.get") as http_call:
        res_budget = client.probe_credentials()
    http_call.assert_not_called()
    assert res_budget.status == STATUS_QUOTA_EXCEEDED
    assert res_budget.requests_issued == 0


def test_legacy_ingestion_runs_table_migrates_stale_after_at_and_claims_run(tmp_path: Path):
    """Legacy DBs with older ingestion_runs schema must migrate cleanly via Migration 008."""
    import sqlite3

    from src.ingestion.contracts import IngestionExecution, RunStatus

    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_file))
    conn.execute("""
        CREATE TABLE schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
    """)
    for v in range(1, 8):
        conn.execute(
            "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
            (v, f"legacy_{v}", "2026-01-01T00:00:00Z"),
        )
    conn.execute("""
        CREATE TABLE ingestion_runs (
            execution_id TEXT PRIMARY KEY,
            scope TEXT NOT NULL,
            trigger TEXT NOT NULL,
            status TEXT NOT NULL,
            started_at TEXT NOT NULL,
            articles_received INTEGER DEFAULT 0,
            articles_inserted INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

    migrated_db = DatabaseManager(db_path=str(db_file))
    assert migrated_db.claim_ingestion_run("exec-legacy-1", scope="all") is True
    execution = IngestionExecution(execution_id="exec-legacy-1", scope="all")
    execution.status = RunStatus.SUCCESS
    migrated_db.finish_ingestion_run(execution)
    runs = migrated_db.list_ingestion_runs()
    assert len(runs) == 1
    assert runs[0]["status"] == "success"
