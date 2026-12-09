"""Regression tests for Provider & Ingestion Reliability Remediation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import yaml
from fastapi.testclient import TestClient

from backend.main import app
from src.ingestion.models import (
    STATUS_PROVIDER_UNAVAILABLE,
    STATUS_RATE_LIMITED,
    STATUS_SUCCESS,
    ProviderFetchResult,
)
from src.ingestion.registry import CANONICAL_GDELT_ID, CANONICAL_NEWSDATA_ID
from src.services.integration_service import IntegrationManager
from src.storage.database import DatabaseManager


def test_render_yaml_enables_free_keyless_providers_and_keeps_keyed_disabled() -> None:
    render_cfg = yaml.safe_load(Path("render.yaml").read_text(encoding="utf-8"))
    env_map = {item["key"]: item.get("value") for item in render_cfg["services"][0]["envVars"]}
    for key in ("GDELT_ENABLED", "PIB_ENABLED", "ABP_RSS_ENABLED", "AMAR_UJALA_RSS_ENABLED"):
        assert env_map[key] == "true", f"{key} should be enabled in render.yaml"
    for key in (
        "NEWSDATA_ENABLED",
        "GOOGLE_FACTCHECK_ENABLED",
        "GUARDIAN_ENABLED",
        "CURRENTS_ENABLED",
    ):
        assert env_map[key] == "false", (
            f"{key} requires API key and must default false in render.yaml"
        )


def test_reachability_probe_never_forges_ingestion_last_success_or_operational(
    tmp_path: Path,
) -> None:
    db = DatabaseManager(db_path=str(tmp_path / "probe.db"))
    mgr = IntegrationManager(db=db)

    with patch("src.ingestion.rss.RssIngestionService.fetch_feed_result") as mock_fetch:
        mock_fetch.return_value = ProviderFetchResult(
            source_id="toi_national",
            source_name="The Times of India (National)",
            source_type="rss",
            status=STATUS_SUCCESS,
            articles=[],
            items_count=5,
            http_status=200,
        )
        res = mgr.test_provider_connection("toi_national")
        assert res["success"] is True

    status_after_probe = mgr.get_provider_status("toi_national")
    assert status_after_probe is not None
    assert status_after_probe["last_attempt_at"] is not None
    assert status_after_probe["last_attempt_status"] == STATUS_SUCCESS
    assert status_after_probe["last_success_at"] is None
    assert status_after_probe["status_label"] == "configured_not_tested"

    # Real ingestion sets last_success_at and yields operational
    db.record_source_status(
        source_name="The Times of India (National)",
        source_type="rss",
        status=STATUS_SUCCESS,
        items_fetched=5,
        new_items_inserted=5,
        is_ingestion=True,
    )
    status_after_ingest = mgr.get_provider_status("toi_national")
    assert status_after_ingest is not None
    assert status_after_ingest["last_success_at"] is not None
    assert status_after_ingest["status_label"] == "operational"


def test_stale_ingestion_with_recent_failed_attempt_is_not_operational(tmp_path: Path) -> None:
    db = DatabaseManager(db_path=str(tmp_path / "stale.db"))
    mgr = IntegrationManager(db=db)

    stale_ts = (datetime.now(timezone.utc) - timedelta(hours=72)).isoformat()
    recent_ts = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    with db._connect() as conn:
        conn.execute(
            """
            INSERT INTO source_status (
                source_name, source_type, last_refresh_at, status, items_fetched,
                last_attempt_at, last_attempt_status, last_successful_refresh_at, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                "The Times of India (National)",
                "rss",
                recent_ts,
                STATUS_SUCCESS,
                10,
                recent_ts,
                STATUS_SUCCESS,
                stale_ts,
            ),
        )
        conn.commit()

    st = mgr.get_provider_status("toi_national")
    assert st is not None
    assert st["status_label"] == "degraded"

    # Failed latest attempt on keyless GDELT preserves rate_limited rather than not_configured
    db.record_source_status(
        source_name="GDELT 2.0 Doc API",
        source_type="gdelt",
        status=STATUS_RATE_LIMITED,
        http_status=429,
        error_message="429 rate limited",
        is_ingestion=True,
    )
    gdelt_st = mgr.get_provider_status(CANONICAL_GDELT_ID)
    assert gdelt_st is not None
    assert gdelt_st["status_label"] == "rate_limited"

    # Misconfigured diagnostics never overwrite source_status with fake 500 error
    with patch("backend.config.settings.NEWSDATA_API_KEY", None):
        diag = mgr.diagnose_provider(CANONICAL_NEWSDATA_ID)
        assert diag["overall_status"] in ("misconfigured", "not_configured")
    assert db.get_source_status("NewsData.io") is None

    # Historical failure cleared by successful real ingestion
    db.record_source_status(
        source_name="GDELT 2.0 Doc API",
        source_type="gdelt",
        status=STATUS_PROVIDER_UNAVAILABLE,
        http_status=503,
        is_ingestion=True,
    )
    db.record_source_status(
        source_name="GDELT 2.0 Doc API",
        source_type="gdelt",
        status=STATUS_SUCCESS,
        items_fetched=3,
        new_items_inserted=3,
        is_ingestion=True,
    )
    recovered = mgr.get_provider_status(CANONICAL_GDELT_ID)
    assert recovered is not None
    assert recovered["status_label"] == "operational"


def test_integrations_overview_summary_counters_are_exact_partition() -> None:
    client = TestClient(app)
    with (
        patch("backend.config.settings.CURRENTS_ENABLED", False),
        patch("backend.config.settings.CURRENTS_API_KEY", None),
        patch("backend.config.settings.NEWSDATA_API_KEY", None),
    ):
        resp = client.get("/api/v1/integrations")
        assert resp.status_code == 200
        data = resp.json()["data"]

        partition_sum = (
            data["operational_count"]
            + data["degraded_or_failed_count"]
            + data["configured_not_tested_count"]
            + data["awaiting_credentials_count"]
            + data["disabled_count"]
            + data["backlog_count"]
            + data["retired_count"]
        )
        assert partition_sum == data["total_registered"]
        assert (
            data["active_count"] + data["backlog_count"] + data["retired_count"]
            == data["total_registered"]
        )

        # Disabled provider without API key must be in disabled_count, not double-counted in awaiting
        currents_item = next(p for p in data["providers"] if p["id"] == "currents")
        assert currents_item["status_label"] == "disabled"


def test_production_admin_session_lifecycle_and_revocation() -> None:
    client = TestClient(app)
    with (
        patch("backend.config.settings.APP_ENV", "production"),
        patch("backend.config.settings.ADMIN_API_KEY", "prod_secret_key_123456"),
    ):
        # Missing auth -> 401
        assert client.post("/api/v1/integrations/currents/diagnose").status_code == 401
        assert (
            client.post("/api/v1/ingestion/refresh", json={"source_type": "rss"}).status_code == 401
        )

        # Exchange permanent key for short-lived session token
        sess_resp = client.post(
            "/api/v1/admin/session",
            headers={"X-Admin-Key": "prod_secret_key_123456"},
        )
        assert sess_resp.status_code == 200
        token = sess_resp.json()["data"]["access_token"]
        assert token

        # Use X-Admin-Session on privileged diagnose endpoint
        with (
            patch("socket.gethostbyname", return_value="127.0.0.1"),
            patch("socket.create_connection", return_value=MagicMock()),
        ):
            diag_resp = client.post(
                "/api/v1/integrations/currents/diagnose",
                headers={"X-Admin-Session": token},
            )
            assert diag_resp.status_code == 200

        # Revoke session -> subsequent requests with old token fail with 401
        del_resp = client.delete(
            "/api/v1/admin/session",
            headers={"X-Admin-Session": token},
        )
        assert del_resp.status_code == 200
        assert del_resp.json()["data"]["revoked"] is True

        assert (
            client.post(
                "/api/v1/integrations/currents/diagnose",
                headers={"X-Admin-Session": token},
            ).status_code
            == 401
        )
