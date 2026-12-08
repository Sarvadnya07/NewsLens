"""Comprehensive test suite for Story Intelligence V2, Topic & Narrative Intelligence,
and Advanced Investigation Dossiers (including Migration 007 & query-plan checks)."""

from __future__ import annotations

import csv
import io
import sqlite3
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from backend.api.dependencies import get_news_service
from backend.main import create_app
from src.intelligence.dossier_engine import export_dossier_csv, export_dossier_pdf
from src.intelligence.story_engine import (
    RELATIONSHIP_CONFIRMED_DUPLICATE,
    RELATIONSHIP_PROBABLE_SYNDICATION,
    RELATIONSHIP_UNKNOWN,
    StoryIntelligenceEngine,
    compute_article_similarity,
)
from src.intelligence.topic_engine import TopicIntelligenceEngine
from src.models import NormalizedArticle
from src.services.news_service import NewsLensService
from src.storage.migrations import get_applied_migrations


def _make_article(
    aid: str,
    title: str,
    publisher: str = "The Hindu",
    summary: str = "",
    published_at: str = "2026-12-01T10:00:00Z",
    url: str = "",
    query: str = "economy",
) -> NormalizedArticle:
    return NormalizedArticle(
        id=aid,
        title=title,
        publisher=publisher,
        url=url or f"https://example.com/{aid}",
        published_at=published_at,
        ingested_at="2026-12-01T10:05:00Z",
        source_type="rss",
        summary=summary,
        language="en",
        country="in",
        query=query,
    )


def test_story_v2_similarity_and_classification():
    a1 = _make_article(
        "a1",
        "RBI keeps repo rate unchanged at 6.5 percent amid inflation watch",
        publisher="The Hindu",
        summary="Reserve Bank of India Governor cited food price volatility in policy review.",
        url="https://news.example.com/rbi-policy?utm_source=x",
    )
    # Exact duplicate via URL & headline
    a2 = _make_article(
        "a2",
        "RBI keeps repo rate unchanged at 6.5 percent amid inflation watch",
        publisher="Indian Express",
        summary="Reserve Bank of India Governor cited food price volatility in policy review.",
        url="https://news.example.com/rbi-policy",
    )
    # Probable syndication via PTI tag
    a3 = _make_article(
        "a3",
        "PTI: RBI holds repo rate steady at 6.5% on inflation concerns",
        publisher="Deccan Chronicle",
        summary="PTI report on Reserve Bank of India monetary policy review.",
    )
    # Unrelated story
    a4 = _make_article(
        "a4",
        "ISRO schedules PSLV satellite launch from Sriharikota",
        publisher="Mint",
        summary="Space agency prepares orbital payload deployment mission.",
    )
    # Missing metadata
    a5 = _make_article(
        "a5",
        "Completely separate local weather bulletin for coastal districts",
        publisher="Unknown",
        summary="",
        published_at="",
    )

    sim_exact = compute_article_similarity(a1, a2)
    assert sim_exact["relationship_type"] == RELATIONSHIP_CONFIRMED_DUPLICATE
    assert sim_exact["is_deterministic_fact"] is True
    assert sim_exact["combined_score"] == 1.0

    sim_pti = compute_article_similarity(a1, a3)
    assert sim_pti["relationship_type"] in (
        RELATIONSHIP_PROBABLE_SYNDICATION,
        RELATIONSHIP_CONFIRMED_DUPLICATE,
    )
    assert sim_pti["shared_keywords"]

    sim_unrel = compute_article_similarity(a1, a4)
    assert sim_unrel["combined_score"] < 0.35

    sim_unk = compute_article_similarity(a1, a5)
    assert sim_unk["relationship_type"] == RELATIONSHIP_UNKNOWN

    engine = StoryIntelligenceEngine()
    clusters_a = engine.build_story_clusters([a1, a2, a3, a4, a5])
    clusters_b = engine.build_story_clusters([a5, a4, a3, a2, a1])
    assert [c["cluster_id"] for c in clusters_a] == [c["cluster_id"] for c in clusters_b]

    rbi_cluster = next(c for c in clusters_a if c["total_article_count"] >= 2)
    assert rbi_cluster["distinct_publisher_count"] >= 2
    assert rbi_cluster["identifiable_origin_count"] <= rbi_cluster["total_article_count"]
    assert rbi_cluster["timeline"][0]["event_type"] == "first_observed"
    assert rbi_cluster["first_observed_at"] is not None

    # Missing timestamp must not fabricate a published_at
    unk_cluster = next(c for c in clusters_a if c["primary_article"].id == "a5")
    assert unk_cluster["timeline"][0]["published_at"] is None


def test_topic_intelligence_deduplicated_spike_and_sparse_history():
    now = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
    articles = []
    # Baseline days (5 days ago..3 days ago): 1 unique story/day on RBI
    for day_offset in (5, 4, 3):
        ts = (now - timedelta(days=day_offset)).strftime("%Y-%m-%dT10:00:00Z")
        articles.append(
            _make_article(
                f"base_{day_offset}",
                f"RBI inflation outlook update day {day_offset}",
                publisher="The Hindu",
                published_at=ts,
                query="RBI",
            )
        )
    # Recent window: 4 distinct RBI stories across 4 publishers -> genuine spike
    distinct_headlines = [
        (
            "RBI hikes priority sector lending target for renewable energy projects",
            "Solar and wind financing caps raised.",
        ),
        (
            "RBI launches cross-border UPI settlement corridor with Singapore banks",
            "Instant retail remittances go live.",
        ),
        (
            "RBI expands wholesale digital rupee pilot to corporate bond clearing",
            "CBDC settlement tests begin this week.",
        ),
        (
            "RBI tightens unsecured retail loan risk weights for NBFCs",
            "Capital adequacy buffers increased by 25 percent.",
        ),
    ]
    for idx, (headline, summ) in enumerate(distinct_headlines):
        ts = (now - timedelta(hours=idx * 4)).strftime("%Y-%m-%dT10:00:00Z")
        articles.append(
            _make_article(
                f"rec_{idx}",
                headline,
                publisher=f"Publisher {idx}",
                summary=summ,
                published_at=ts,
                query="RBI",
            )
        )

    # Duplicate-only topic: 5 identical copies on same day -> must NOT spike!
    for idx in range(5):
        articles.append(
            _make_article(
                f"dup_{idx}",
                "Monsoon cyclone alert issued for Tamil Nadu coast",
                publisher=f"Mirror {idx}",
                published_at=now.strftime("%Y-%m-%dT09:00:00Z"),
                query="cyclone",
            )
        )

    story_engine = StoryIntelligenceEngine()
    clusters = story_engine.build_story_clusters(articles)
    topic_engine = TopicIntelligenceEngine()
    result = topic_engine.extract_and_analyze(articles, clusters, recent_days=2, baseline_days=7)

    assert topic_engine.extract_and_analyze([], [])["topics"] == []

    rbi_topic = next(t for t in result["topics"] if "rbi" in t["normalized_slug"])
    assert rbi_topic["spike_analysis"]["is_spike"] is True
    assert rbi_topic["emerging_status"] == "increasing_coverage"

    cyclone_topic = next(t for t in result["topics"] if "cyclone" in t["normalized_slug"])
    assert cyclone_topic["spike_analysis"]["is_spike"] is False
    assert cyclone_topic["emerging_status"] == "insufficient_data"


def test_migration_007_and_end_to_end_api_and_exports(tmp_path):
    db_file = tmp_path / "intel.db"
    service = NewsLensService(db_path=str(db_file), fact_checks_path="data/fact_checks.json")

    with sqlite3.connect(str(db_file)) as conn:
        applied = get_applied_migrations(conn)
        assert 7 in applied
        plan = conn.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM story_cluster_articles WHERE article_id = ?",
            ("a1",),
        ).fetchall()
        assert any("idx_sca_article" in str(row) or "SEARCH" in str(row) for row in plan)

    sample_articles = [
        _make_article(
            "s1",
            "ISRO Gaganyaan crew module recovery trial succeeds off Chennai coast",
            publisher="The Hindu",
            summary="ISRO and Indian Navy completed sea recovery trials for Gaganyaan.",
            published_at="2026-12-06T08:00:00Z",
            query="ISRO",
        ),
        _make_article(
            "s2",
            "PTI: ISRO Gaganyaan crew module recovery trial succeeds off Chennai coast",
            publisher="NDTV",
            summary="PTI dispatch confirming ISRO and Navy sea recovery trial.",
            published_at="2026-12-06T09:30:00Z",
            query="ISRO",
        ),
        _make_article(
            "s3",
            "ISRO schedules next Gaganyaan unmanned orbital flight test",
            publisher="Indian Express",
            summary="Follow-up coverage on Gaganyaan orbital flight readiness.",
            published_at="2026-12-07T11:00:00Z",
            query="ISRO",
        ),
    ]
    service.db.upsert_articles(sample_articles)

    app = create_app()
    app.dependency_overrides[get_news_service] = lambda: service
    client = TestClient(app)

    # 1. Story Intelligence V2 endpoint
    stories_resp = client.get("/api/v1/coverage/stories")
    assert stories_resp.status_code == 200
    stories = stories_resp.json()["data"]["items"]
    assert len(stories) >= 1
    cluster_id = stories[0]["cluster_id"]

    # 2. Topic Intelligence endpoints
    topics_resp = client.get("/api/v1/coverage/topics")
    assert topics_resp.status_code == 200
    topics = topics_resp.json()["data"]["items"]
    assert len(topics) >= 1
    topic_id = topics[0]["topic_id"]

    topic_detail = client.get(f"/api/v1/coverage/topics/{topic_id}")
    assert topic_detail.status_code == 200
    assert topic_detail.json()["data"]["topic_id"] == topic_id

    assert client.get("/api/v1/coverage/topics/top_missing").status_code == 404

    # 3. Investigations from article, story, and topic + JSON/CSV/PDF exports
    for src_type, src_id in [("article", "s1"), ("story", cluster_id), ("topic", topic_id)]:
        inv_resp = client.post(
            "/api/v1/coverage/investigations",
            json={"source_type": src_type, "source_id": src_id},
        )
        assert inv_resp.status_code == 200
        dossier = inv_resp.json()["data"]
        inv_id = dossier["investigation_id"]
        assert dossier["source_type"] == src_type
        assert "executive_overview" in dossier
        assert "story_context" in dossier
        assert "chronological_timeline" in dossier
        assert "publisher_analysis" in dossier
        assert "evidence_and_fact_checks" in dossier
        assert "source_provenance" in dossier
        assert "topic_context" in dossier
        assert "methodology_and_limitations" in dossier

        fetched = client.get(f"/api/v1/coverage/investigations/{inv_id}")
        assert fetched.status_code == 200

        json_exp = client.get(f"/api/v1/coverage/investigations/{inv_id}/export?format=json")
        assert json_exp.status_code == 200
        assert json_exp.json()["data"]["investigation_id"] == inv_id

        csv_exp = client.get(f"/api/v1/coverage/investigations/{inv_id}/export?format=csv")
        assert csv_exp.status_code == 200
        assert "text/csv" in csv_exp.headers["content-type"]
        rows = list(csv.reader(io.StringIO(csv_exp.text)))
        assert rows[0][0] == "record_section"
        assert len(rows) >= 2

        pdf_exp = client.get(f"/api/v1/coverage/investigations/{inv_id}/export?format=pdf")
        assert pdf_exp.status_code == 200
        assert pdf_exp.headers["content-type"] == "application/pdf"
        assert pdf_exp.content.startswith(b"%PDF-1.4")
        assert b"%%EOF" in pdf_exp.content

    # CSV formula injection guard & direct PDF helper
    raw_csv = export_dossier_csv(
        {
            "source_provenance": {
                "article_references": [
                    {
                        "article_id": "=CMD()",
                        "title": "+1+1",
                        "publisher": "@evil",
                        "relationship_type": "test",
                        "similarity": 0.5,
                        "url": "https://example.com",
                    }
                ]
            }
        }
    )
    assert "'=CMD()" in raw_csv
    assert "'+1+1" in raw_csv
    assert "'@evil" in raw_csv
    assert export_dossier_pdf({"executive_overview": {"title": "Test"}}).startswith(b"%PDF-1.4")
