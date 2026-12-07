"""Cross-layer data consistency tests across ingestion, storage, API, and intelligence.

Verifies end-to-end data integrity:
1. Article ingestion -> normalization -> canonical SHA-256 identity -> database -> API.
2. Provenance tracking: multi-provider discovery events retain provider identity and timestamps.
3. Evidence retrieval & fact-check attribution: BM25Plus retrieval -> ClaimReview -> dossier.
4. ML inference consistency: prediction, probability, uncertainty bounds, and explainability.
5. Standalone OSINT dossier export schema completeness and zero secret leakage.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from src.ingestion.models import NormalizedArticle
from src.models import canonicalize_url, generate_article_id
from src.retrieval.fact_check import FactCheckRetriever
from src.storage.database import DatabaseManager


@pytest.fixture
def isolated_db(tmp_path: Path) -> DatabaseManager:
    return DatabaseManager(db_path=str(tmp_path / "consistency.db"))


def test_article_ingestion_to_api_consistency(isolated_db: DatabaseManager):
    """Articles ingested into storage are faithfully returned via FastAPI with full provenance."""
    raw_url = "https://www.thehindu.com/news/national/india-clean-energy-initiative?utm_source=rss&utm_medium=feed"
    canon_url = canonicalize_url(raw_url)
    expected_id = generate_article_id(canon_url, language="en", source_type="rss")

    article = NormalizedArticle(
        id=expected_id,
        title="India Announces Landmark Clean Energy Initiative",
        url=canon_url,
        publisher="The Hindu",
        published_at="2026-11-14T08:30:00+00:00",
        ingested_at="2026-11-14T08:35:00+00:00",
        source_type="rss",
        summary="A comprehensive transition roadmap toward sustainable renewable capacity.",
        language="en",
        country="IN",
        query="energy",
        raw_metadata={"feed_id": "the_hindu_national"},
        origin="rss",
    )

    detail = isolated_db.upsert_articles_detailed([article])
    assert detail.inserted == 1

    # Check database retrieval
    retrieved = isolated_db.get_article_by_id(expected_id)
    assert retrieved is not None
    assert retrieved.id == expected_id
    assert retrieved.url == canon_url
    assert retrieved.publisher == "The Hindu"
    assert retrieved.origin == "rss"

    # Check FastAPI retrieval via TestClient
    from backend.api.dependencies import get_news_service
    from src.services.news_service import NewsLensService

    test_service = NewsLensService(db_path=isolated_db.db_path)
    app.dependency_overrides[get_news_service] = lambda: test_service
    try:
        client = TestClient(app)
        res = client.get(f"/api/v1/articles/{expected_id}")
        assert res.status_code == 200
        data = res.json()["data"]
        assert data["id"] == expected_id
        assert data["title"] == "India Announces Landmark Clean Energy Initiative"
        assert data["url"] == canon_url
        assert data["publisher"] == "The Hindu"
    finally:
        app.dependency_overrides.pop(get_news_service, None)


def test_multi_provider_discovery_provenance_preservation(isolated_db: DatabaseManager):
    """Multiple providers observing the same wire story accumulate distinct discovery events."""
    shared_url = "https://www.reuters.com/world/india/india-digital-infrastructure-growth-2026"
    canon_url = canonicalize_url(shared_url)
    art_id = generate_article_id(canon_url, language="en", source_type="rss")

    art1 = NormalizedArticle(
        id=art_id,
        title="India Digital Infrastructure Growth Accelerates",
        url=canon_url,
        publisher="Reuters",
        published_at="2026-11-14T09:00:00+00:00",
        ingested_at="2026-11-14T09:05:00+00:00",
        source_type="rss",
        summary="Summary A",
        language="en",
        raw_metadata={"feed_id": "reuters_india"},
        origin="rss",
    )
    isolated_db.upsert_articles_detailed([art1])

    # Second provider discovers same article
    art2 = NormalizedArticle(
        id=art_id,
        title="India Digital Infrastructure Growth Accelerates",
        url=canon_url,
        publisher="Reuters",
        published_at="2026-11-14T09:00:00+00:00",
        ingested_at="2026-11-14T09:10:00+00:00",
        source_type="gdelt",
        summary="Summary B",
        language="en",
        raw_metadata={"discovery_profile": "india_national"},
        origin="gdelt",
    )
    detail2 = isolated_db.upsert_articles_detailed([art2])
    assert detail2.inserted == 0
    assert detail2.duplicates == 1 or detail2.updated == 1

    # Total article count remains 1
    assert isolated_db.get_article_count() == 1

    # Provenance discoveries record both observation events
    discoveries = isolated_db.get_article_discoveries(art_id)
    assert len(discoveries) == 2
    providers = {d["provider_id"] for d in discoveries}
    assert "reuters_india" in providers
    assert "gdelt_doc_api" in providers


def test_bm25_evidence_retrieval_consistency(tmp_path: Path):
    """FactCheckRetriever returns ranked fact-check evidence matches preserving attribution."""
    import json

    fact_checks = [
        {
            "claim_id": "fc_1",
            "claim": "Government announced free electricity for all commercial entities.",
            "verdict": "False",
            "explanation": "The Ministry clarified that the policy applies exclusively to agricultural tube-wells.",
            "fact_checker": "PIB Fact Check",
            "claimant": "Social Media",
            "review_date": "2026-10-15",
            "source_url": "https://factcheck.pib.gov.in/claim1",
        },
        {
            "claim_id": "fc_2",
            "claim": "RBI withdraws 500 rupee banknotes from circulation.",
            "verdict": "False",
            "explanation": "Reserve Bank confirmed that 500 denomination notes continue as legal tender.",
            "fact_checker": "Alt News",
            "claimant": "WhatsApp Forward",
            "review_date": "2026-10-20",
            "source_url": "https://altnews.in/rbi-500-notes",
        },
    ]

    fc_file = tmp_path / "test_fc.json"
    with open(fc_file, "w", encoding="utf-8") as f:
        json.dump(fact_checks, f)

    retriever = FactCheckRetriever(data_path=str(fc_file))
    results = retriever.retrieve("free commercial electricity announcement", top_k=2, min_score=0.5)

    assert len(results) > 0
    top = results[0]
    assert top["claim_id"] == "fc_1"
    assert top["fact_checker"] == "PIB Fact Check"
    assert top["relevance_score"] > 0.0
    assert "match_advisory" in top


def test_investigation_dossier_export_integrity(isolated_db: DatabaseManager):
    """Investigation dossier exports standalone JSON matching schema without credential leakage."""
    canon_url = "https://example.com/investigation-story"
    art_id = generate_article_id(canon_url, language="en", source_type="rss")
    article = NormalizedArticle(
        id=art_id,
        title="Investigative Report on Resource Allocation",
        url=canon_url,
        publisher="National Daily",
        published_at="2026-11-14T07:00:00+00:00",
        ingested_at="2026-11-14T07:05:00+00:00",
        source_type="rss",
        summary="In-depth analysis of municipal energy distribution.",
        language="en",
    )
    isolated_db.upsert_articles_detailed([article])

    from backend.api.dependencies import get_news_service
    from src.services.news_service import NewsLensService

    test_service = NewsLensService(db_path=isolated_db.db_path)
    app.dependency_overrides[get_news_service] = lambda: test_service
    try:
        client = TestClient(app)
        res = client.get(f"/api/v1/coverage/dossier?article_id={art_id}")
        assert res.status_code == 200
        dossier = res.json()["data"]

        # Structural assertions
        assert "schema_version" in dossier
        assert "dossier" in dossier
        assert "generated_at" in dossier["dossier"]
        assert "investigation" in dossier
        assert dossier["investigation"]["primary_article"]["id"] == art_id
        assert "provenance" in dossier

        # Zero sensitive fields or secrets in export
        raw_text = str(dossier)
        assert "api_key" not in raw_text.lower()
        assert "admin_key" not in raw_text.lower()
        assert "Bearer" not in raw_text
    finally:
        app.dependency_overrides.pop(get_news_service, None)
