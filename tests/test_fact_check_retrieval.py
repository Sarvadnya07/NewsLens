"""Tests for fact-check claim retrieval, evidence coverage semantics, and RRF fusion."""

from pathlib import Path

import pytest

from src.models import FactCheckClaimRecord
from src.search.fact_check_search import EvidenceCoverageStatus, FactCheckSearchEngine
from src.search.hybrid import reciprocal_rank_fusion
from src.storage.database import DatabaseManager


@pytest.fixture
def test_db(tmp_path: Path) -> DatabaseManager:
    """Creates an isolated temporary database with seeded fact-check claims."""
    db_file = str(tmp_path / "test_fc_db.db")
    db = DatabaseManager(db_path=db_file)
    return db


def test_fact_check_seeding_and_organization_attribution(test_db: DatabaseManager):
    """Seeded fact-checks from data/fact_checks.json must retain organization attribution."""
    engine = FactCheckSearchEngine(test_db)
    res = engine.search_fact_checks("free laptops tablets scheme", top_k=3)

    assert res["status"] in (
        EvidenceCoverageStatus.EXACT_MATCH.value,
        EvidenceCoverageStatus.RELATED_MATCH.value,
    )
    assert res["total_matches"] > 0
    top_match = res["matches"][0]
    assert "PIB Fact Check" in top_match.fact_checker
    assert top_match.verdict == "Fake"
    assert "pib.gov.in" in top_match.source_url
    assert "free laptops and tablets" in top_match.claim.lower()


def test_deterministic_exact_claim_match_semantics(test_db: DatabaseManager):
    """Normalized claim text match must return EXACT_MATCH status."""
    engine = FactCheckSearchEngine(test_db)
    exact_text = "RBI has withdrawn Rs 500 currency notes from circulation starting next month."
    res = engine.search_fact_checks(exact_text, top_k=1)

    assert res["status"] == EvidenceCoverageStatus.EXACT_MATCH.value
    assert len(res["matches"]) >= 1
    assert res["matches"][0].match_type == "exact"
    assert "pib_002" in res["matches"][0].claim_id


def test_fact_check_related_match_semantics(test_db: DatabaseManager):
    """A partially overlapping query should return RELATED_MATCH status."""
    engine = FactCheckSearchEngine(test_db)
    res = engine.search_fact_checks("railway concession senior citizen", top_k=3)

    assert res["status"] in (
        EvidenceCoverageStatus.EXACT_MATCH.value,
        EvidenceCoverageStatus.RELATED_MATCH.value,
    )
    assert res["total_matches"] > 0
    top = res["matches"][0]
    assert "BOOM Live" in top.fact_checker or "Indian Railways" in top.claim


def test_fact_check_no_match_semantics(test_db: DatabaseManager):
    """An unrelated query must return NO_MATCH without inventing claims."""
    engine = FactCheckSearchEngine(test_db)
    res = engine.search_fact_checks(
        "quantum computing superconductivity in cryogenic chambers", top_k=3
    )

    assert res["status"] == EvidenceCoverageStatus.NO_MATCH.value
    assert len(res["matches"]) == 0
    assert "No matching fact-checks" in res["advisory"]


def test_fact_check_insufficient_query_semantics(test_db: DatabaseManager):
    """Empty or ultra-short queries must return INSUFFICIENT_QUERY."""
    engine = FactCheckSearchEngine(test_db)

    res_empty = engine.search_fact_checks("")
    assert res_empty["status"] == EvidenceCoverageStatus.INSUFFICIENT_QUERY.value

    res_short = engine.search_fact_checks("hi")
    assert res_short["status"] == EvidenceCoverageStatus.INSUFFICIENT_QUERY.value

    res_punct = engine.search_fact_checks(" ? ! . ")
    assert res_punct["status"] == EvidenceCoverageStatus.INSUFFICIENT_QUERY.value


def test_dynamic_claim_upsert_and_fts_retrieval(test_db: DatabaseManager):
    """Adding a new verified claim must make it immediately discoverable via FTS5."""
    new_claim = FactCheckClaimRecord(
        id="alt_999",
        claim_text="Viral video claims Mumbai Coastal Road collapsed during monsoon.",
        claimant="Viral Twitter Video",
        claim_date="2026-11-15",
        rating_text="False / Old Footage",
        rating_standardized="false",
        publisher_name="Alt News",
        publisher_site="altnews.in",
        fact_check_url="https://altnews.in/mumbai-coastal-road-collapse-factcheck",
        review_date="2026-11-15",
        language_code="en",
        raw_metadata={"explanation": "The video is from a 2018 bridge collapse in Taiwan."},
    )
    test_db.insert_fact_check_claim(new_claim)

    engine = FactCheckSearchEngine(test_db)
    res = engine.search_fact_checks("Mumbai Coastal Road collapsed", top_k=2)

    assert res["total_matches"] > 0
    match = [m for m in res["matches"] if m.claim_id == "alt_999"]
    assert len(match) == 1
    assert match[0].fact_checker == "Alt News"
    assert match[0].verdict == "False / Old Footage"


def test_reciprocal_rank_fusion_logic():
    """Verify RRF combines two candidate lists without duplicate entries."""
    list_a = [
        {"id": "doc1", "title": "Doc 1"},
        {"id": "doc2", "title": "Doc 2"},
        {"id": "doc3", "title": "Doc 3"},
    ]
    list_b = [
        {"id": "doc2", "title": "Doc 2"},
        {"id": "doc4", "title": "Doc 4"},
        {"id": "doc1", "title": "Doc 1"},
    ]

    fused = reciprocal_rank_fusion([list_a, list_b], k=60, top_k=4)

    assert len(fused) == 4
    # doc1 and doc2 appear in both lists and must have higher RRF scores than doc3 or doc4
    top_ids = [fused[0]["id"], fused[1]["id"]]
    assert "doc1" in top_ids
    assert "doc2" in top_ids
    assert all("rrf_score" in doc for doc in fused)
