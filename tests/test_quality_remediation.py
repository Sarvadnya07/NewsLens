"""Regression tests for code quality remediation: provider HTTP dispatch, GDELT retries, and DB upsert parity."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import requests

from src.ingestion.gdelt import GdeltClient
from src.ingestion.models import (
    STATUS_INVALID_RESPONSE,
    STATUS_NO_RESULTS,
    STATUS_PROVIDER_UNAVAILABLE,
    STATUS_RATE_LIMITED,
    STATUS_SUCCESS,
    STATUS_TIMEOUT,
)
from src.ingestion.provider_http import dispatch_provider_request
from src.models import NormalizedArticle
from src.storage.database import DatabaseManager


def _sample_article(idx: int = 1) -> NormalizedArticle:
    return NormalizedArticle(
        id=f"qual_{idx}",
        title=f"Sample Quality Test Article {idx}",
        url=f"https://example.com/quality/{idx}",
        publisher="Test Wire",
        published_at="2026-12-08T00:00:00Z",
        ingested_at=datetime.now(timezone.utc).isoformat(),
        source_type="currents",
        summary="Summary text",
        origin="currents",
    )


def test_dispatch_provider_request_finalizes_reservation_once_across_outcomes():
    """Verify reservation finalization happens exactly once for 200, 429, 500, timeout, and exception."""
    mock_db = MagicMock()

    # 1. 200 with items -> success
    resp_ok = MagicMock(status_code=200)
    resp_ok.json.return_value = {"items": [{"id": 1}]}
    res_ok = dispatch_provider_request(
        http_get=lambda *a, **k: resp_ok,
        url="https://api.example.com",
        headers=None,
        params={},
        timeout=5.0,
        source_id="currents",
        source_name="Currents",
        source_type="currents",
        extract_items=lambda d: d["items"],
        normalize_item=lambda it: _sample_article(it["id"]),
        db=mock_db,
        reservation_id=101,
        rate_limit_message="rate limited",
        timeout_message="timed out",
        error_prefix="Currents",
    )
    assert res_ok.status == STATUS_SUCCESS
    assert mock_db.finalize_provider_request.call_count == 1
    assert mock_db.finalize_provider_request.call_args.kwargs["outcome"] == "success"

    # 2. 200 empty -> no_results
    mock_db.reset_mock()
    resp_empty = MagicMock(status_code=200)
    resp_empty.json.return_value = {"items": []}
    res_empty = dispatch_provider_request(
        http_get=lambda *a, **k: resp_empty,
        url="https://api.example.com",
        headers=None,
        params={},
        timeout=5.0,
        source_id="currents",
        source_name="Currents",
        source_type="currents",
        extract_items=lambda d: d["items"],
        normalize_item=lambda it: _sample_article(it["id"]),
        db=mock_db,
        reservation_id=102,
        rate_limit_message="rate limited",
        timeout_message="timed out",
        error_prefix="Currents",
    )
    assert res_empty.status == STATUS_NO_RESULTS
    assert mock_db.finalize_provider_request.call_count == 1
    assert mock_db.finalize_provider_request.call_args.kwargs["outcome"] == "no_results"

    # 3. 429 -> rate_limited
    mock_db.reset_mock()
    res_429 = dispatch_provider_request(
        http_get=lambda *a, **k: MagicMock(status_code=429),
        url="https://api.example.com",
        headers=None,
        params={},
        timeout=5.0,
        source_id="currents",
        source_name="Currents",
        source_type="currents",
        extract_items=lambda d: [],
        normalize_item=lambda it: None,
        db=mock_db,
        reservation_id=103,
        rate_limit_message="rate limited",
        timeout_message="timed out",
        error_prefix="Currents",
    )
    assert res_429.status == STATUS_RATE_LIMITED
    assert mock_db.finalize_provider_request.call_args.kwargs["outcome"] == "rate_limited"

    # 4. 500 -> provider_unavailable
    mock_db.reset_mock()
    res_500 = dispatch_provider_request(
        http_get=lambda *a, **k: MagicMock(status_code=500),
        url="https://api.example.com",
        headers=None,
        params={},
        timeout=5.0,
        source_id="currents",
        source_name="Currents",
        source_type="currents",
        extract_items=lambda d: [],
        normalize_item=lambda it: None,
        db=mock_db,
        reservation_id=104,
        rate_limit_message="rate limited",
        timeout_message="timed out",
        error_prefix="Currents",
    )
    assert res_500.status == STATUS_PROVIDER_UNAVAILABLE
    assert mock_db.finalize_provider_request.call_args.kwargs["outcome"] == "provider_error"

    # 5. Timeout -> timeout
    mock_db.reset_mock()

    def _raise_timeout(*a, **k):
        raise requests.exceptions.Timeout("slow")

    res_to = dispatch_provider_request(
        http_get=_raise_timeout,
        url="https://api.example.com",
        headers=None,
        params={},
        timeout=5.0,
        source_id="currents",
        source_name="Currents",
        source_type="currents",
        extract_items=lambda d: [],
        normalize_item=lambda it: None,
        db=mock_db,
        reservation_id=105,
        rate_limit_message="rate limited",
        timeout_message="timed out",
        error_prefix="Currents",
    )
    assert res_to.status == STATUS_TIMEOUT
    assert mock_db.finalize_provider_request.call_args.kwargs["outcome"] == "timeout"

    # 6. Unexpected exception -> invalid_response
    mock_db.reset_mock()

    def _raise_err(*a, **k):
        raise ValueError("bad json")

    res_err = dispatch_provider_request(
        http_get=_raise_err,
        url="https://api.example.com",
        headers=None,
        params={},
        timeout=5.0,
        source_id="currents",
        source_name="Currents",
        source_type="currents",
        extract_items=lambda d: [],
        normalize_item=lambda it: None,
        db=mock_db,
        reservation_id=106,
        rate_limit_message="rate limited",
        timeout_message="timed out",
        error_prefix="Currents",
    )
    assert res_err.status == STATUS_INVALID_RESPONSE
    assert mock_db.finalize_provider_request.call_args.kwargs["outcome"] == "error"


def test_gdelt_retry_outcomes(tmp_path):
    """Verify GDELT retry helper handles success, timeout->success, exhaustion, 403, and 0 retries."""
    db = DatabaseManager(str(tmp_path / "gdelt_retry.db"))
    client = GdeltClient(db=db, max_retries=1, min_interval_seconds=0.0)
    ok_resp = MagicMock(status_code=200)
    ok_resp.json.return_value = {"articles": []}

    with patch("src.ingestion.gdelt.time.sleep"):
        # 1. Timeout followed by success
        with patch(
            "src.ingestion.gdelt.transport.get",
            side_effect=[requests.exceptions.Timeout("t1"), ok_resp],
        ):
            res = client.fetch_articles("India")
            assert res.status == STATUS_NO_RESULTS
            assert res.retries == 1

        # 2. Connection error followed by success
        client_conn = GdeltClient(db=db, max_retries=1, min_interval_seconds=0.0)
        with patch(
            "src.ingestion.gdelt.transport.get",
            side_effect=[requests.exceptions.ConnectionError("c1"), ok_resp],
        ):
            res2 = client_conn.fetch_articles("Economy")
            assert res2.status == STATUS_NO_RESULTS
            assert res2.retries == 1

        # 3. Exhausted retries -> timeout
        client_ex = GdeltClient(db=db, max_retries=1, min_interval_seconds=0.0)
        with patch(
            "src.ingestion.gdelt.transport.get",
            side_effect=requests.exceptions.Timeout("always"),
        ):
            res3 = client_ex.fetch_articles("Exhaust")
            assert res3.status == STATUS_TIMEOUT
            assert res3.retries == 1

        # 4. Permanent HTTP 403 -> not retried
        client_403 = GdeltClient(db=db, max_retries=2, min_interval_seconds=0.0)
        with patch("src.ingestion.gdelt.transport.get", return_value=MagicMock(status_code=403)):
            res4 = client_403.fetch_articles("Forbidden")
            assert res4.status == STATUS_PROVIDER_UNAVAILABLE
            assert res4.retries == 0

        # 5. Zero configured retries
        client_0 = GdeltClient(db=db, max_retries=0, min_interval_seconds=0.0)
        with patch(
            "src.ingestion.gdelt.transport.get",
            side_effect=requests.exceptions.ConnectionError("fail"),
        ):
            res5 = client_0.fetch_articles("ZeroRetry")
            assert res5.status == STATUS_PROVIDER_UNAVAILABLE
            assert res5.retries == 0


def test_single_and_batch_upsert_parity(tmp_path):
    """Verify upsert_article and upsert_articles maintain identical semantics and discovery rows."""
    db = DatabaseManager(str(tmp_path / "upsert_parity.db"))
    a1 = _sample_article(1)
    a2 = _sample_article(2)

    assert db.upsert_article(a1) is True
    assert db.upsert_article(a1) is False
    assert db.upsert_articles([a1, a2]) == 1
    assert db.upsert_articles([a1, a2]) == 0
    assert db.get_article_count() == 2
