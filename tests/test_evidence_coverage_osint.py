"""Tests for NewsLens Evidence & Coverage OSINT investigation workspace."""

import pytest
from fastapi.testclient import TestClient

from backend.api.dependencies import get_news_service
from backend.main import create_app
from src.models import NormalizedArticle
from src.services.news_service import NewsLensService


@pytest.fixture
def service():
    return get_news_service()


@pytest.fixture(autouse=True)
def seed_case_study_articles(service: NewsLensService):
    """Seed the case study article and cluster into the isolated test database."""
    case_study_article = NormalizedArticle(
        id="rss_0b223a0e7b5b97c8",
        title="Chennai school holiday update, weather IMD alert: Severe cyclonic storm Murasu latest news - Details",
        url="https://www.livemint.com/news/india/chennai-school-holiday-update-weather-imd-alert-severe-cyclonic-storm-murasu-latest-news-details-11730521053456.html",
        publisher="Livemint (National & Economy)",
        published_at="2026-11-02T04:37:33Z",
        ingested_at="2026-11-02T05:00:00Z",
        source_type="rss",
        summary="Chennai school holiday update: The regional meteorological department issued an alert due to cyclonic storm Murasu.",
        language="en",
        country="IN",
        origin="rss",
    )
    related_article = NormalizedArticle(
        id="rss_hindu_cyclone_01",
        title="IMD issues orange alert for Chennai as Cyclone Murasu approaches",
        url="https://www.thehindu.com/news/national/tamil-nadu/cyclone-murasu-chennai-alert.html",
        publisher="The Hindu (National)",
        published_at="2026-11-02T05:10:00Z",
        ingested_at="2026-11-02T05:15:00Z",
        source_type="rss",
        summary="Schools declared holiday in Chennai as Cyclone Murasu brings heavy rains.",
        language="en",
        country="IN",
        origin="rss",
    )
    service.db.upsert_articles([case_study_article, related_article])


@pytest.fixture
def client():
    app = create_app()
    return TestClient(app)


def test_get_article_by_id_exists(service: NewsLensService):
    """Verifies that an existing article can be retrieved by its canonical ID."""
    art = service.get_article_by_id("rss_0b223a0e7b5b97c8")
    assert art is not None
    assert "Chennai school holiday update" in art.title
    assert art.publisher == "Livemint (National & Economy)"
    assert art.source_type == "rss"


def test_extract_wire_agency_strict_attribution(service: NewsLensService):
    """Verifies that wire agencies are only identified when explicitly mentioned."""
    # Mainstream publisher article without wire attribution
    art_plain = NormalizedArticle(
        id="test_plain",
        title="Cyclone Murasu intensifies in Bay of Bengal",
        url="https://example.com/plain",
        publisher="The Hindu (National)",
        published_at="2026-11-02T01:00:00Z",
        ingested_at="2026-11-02T01:00:00Z",
        source_type="rss",
        summary="A cyclone warning was issued by the regional meteorological center.",
    )
    wire = service.extract_wire_agency(art_plain)
    assert wire is None, "Standard reporting must not be classified as wire agency"

    # Explicit PTI attribution
    art_pti = NormalizedArticle(
        id="test_pti",
        title="Government issues flood warning in Andhra: PTI",
        url="https://example.com/pti",
        publisher="Press Trust of India",
        published_at="2026-11-02T01:00:00Z",
        ingested_at="2026-11-02T01:00:00Z",
        source_type="rss",
        summary="Officials confirmed rescue measures, reports Press Trust of India.",
    )
    assert service.extract_wire_agency(art_pti) == "Press Trust of India (PTI)"

    # Explicit ANI attribution
    art_ani = NormalizedArticle(
        id="test_ani",
        title="Schools closed in coastal districts (ANI)",
        url="https://example.com/ani",
        publisher="Daily News",
        published_at="2026-11-02T01:00:00Z",
        ingested_at="2026-11-02T01:00:00Z",
        source_type="rss",
        summary="Asian News International reports heavy showers.",
    )
    assert service.extract_wire_agency(art_ani) == "Asian News International (ANI)"


def test_case_study_investigation_dossier_structure(service: NewsLensService):
    """Validates the case study investigation dossier for the Cyclone Murasu Chennai lead story."""
    inv = service.get_article_investigation("rss_0b223a0e7b5b97c8")
    assert inv is not None

    # Investigation metadata
    assert inv["investigation_id"].startswith("DOSSIER-NL-")
    assert "Chennai school holiday update" in inv["primary_article"].title
    assert inv["primary_article"].publisher == "Livemint (National & Economy)"

    # Related coverage & distinct publisher counts
    assert inv["distinct_publishers_count"] >= 1
    assert inv["total_coverage_count"] >= 1
    assert "Livemint (National & Economy)" in inv["distinct_publishers"]

    # Graph elements
    graph = inv["graph"]
    assert graph["article_count"] >= 1
    assert graph["publisher_count"] >= 1
    assert any(n["type"] == "article" and n["data"].get("is_primary") for n in graph["nodes"])
    assert any(n["type"] == "publisher" for n in graph["nodes"])

    # Fact checks and state
    assert inv["fact_check_state"] in ("MATCH FOUND", "NO MATCH", "CONFLICTING ASSESSMENTS")

    # ML screening
    assert "label" in inv["ml_screening"]

    # Export document conforms to required JSON schema
    dossier = inv["dossier_export"]
    assert dossier["schema_version"] == "1.0"
    assert "dossier" in dossier
    assert "investigation" in dossier
    assert "provenance" in dossier
    assert "ml_screening" in dossier
    assert "limitations" in dossier
    assert "data_quality" in dossier
    assert dossier["provenance"]["database_engine"] == "SQLite WAL Mode"


def test_coverage_investigation_api_endpoint(client: TestClient):
    """Tests the /api/v1/coverage/investigation FastAPI endpoint."""
    res = client.get("/api/v1/coverage/investigation?article_id=rss_0b223a0e7b5b97c8")
    assert res.status_code == 200
    data = res.json()["data"]

    assert data["investigation_id"].startswith("DOSSIER-NL-")
    assert "Chennai school holiday" in data["primary_article"]["title"]
    assert data["primary_article"]["publisher"] == "Livemint (National & Economy)"
    assert data["distinct_publishers_count"] >= 1
    assert "graph" in data
    assert len(data["graph"]["nodes"]) >= 2
    assert "dossier_export" in data


def test_investigation_dossier_export_api_endpoint(client: TestClient):
    """Tests the /api/v1/coverage/dossier FastAPI endpoint for standalone JSON dossier export."""
    res = client.get("/api/v1/coverage/dossier?article_id=rss_0b223a0e7b5b97c8")
    assert res.status_code == 200
    dossier = res.json()["data"]

    assert dossier["schema_version"] == "1.0"
    assert "investigation" in dossier
    assert "primary_article" in dossier["investigation"]
    assert "limitations" in dossier
    assert len(dossier["limitations"]) >= 2

    # Verify absence of secrets or internal tokens in export
    json_text = res.text
    assert "NEWSDATA_API_KEY" not in json_text
    assert "admin_secret" not in json_text
    assert "password" not in json_text
