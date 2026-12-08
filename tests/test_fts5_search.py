"""Comprehensive tests for SQLite FTS5 search index, synchronization, and ranking."""

from pathlib import Path

import pytest

from src.models import NormalizedArticle
from src.search.engine import ArticleSearchEngine
from src.storage.database import DatabaseManager


@pytest.fixture
def test_db(tmp_path: Path) -> DatabaseManager:
    """Creates an isolated temporary database with all migrations applied."""
    db_file = str(tmp_path / "test_fts5.db")
    db = DatabaseManager(db_path=db_file)
    return db


def test_fts5_virtual_table_creation_and_integrity(test_db: DatabaseManager):
    """Verify that articles_fts and fact_check_claims_fts are initialized and healthy."""
    report = test_db.check_fts_integrity()
    assert report["all_healthy"] is True
    assert report["articles_fts_healthy"] is True
    assert report["fact_checks_fts_healthy"] is True


def test_article_insert_trigger_synchronization(test_db: DatabaseManager):
    """Inserting into 'articles' must immediately synchronize into 'articles_fts'."""
    art = NormalizedArticle(
        id="test_art_001",
        title="ISRO Launches Advanced Meteorological Satellite",
        url="https://example.com/isro-sat",
        publisher="The Hindu",
        published_at="2026-11-15T00:00:00Z",
        ingested_at="2026-11-15T00:05:00Z",
        source_type="rss",
        summary="Sriharikota witnessed the successful launch of Insat-3DS.",
    )
    test_db.upsert_article(art)

    engine = ArticleSearchEngine(test_db)
    res = engine.search_articles(query="ISRO")
    assert res["total_matching"] == 1
    assert res["items"][0].id == "test_art_001"
    assert "ISRO" in res["items"][0].title


def test_article_update_trigger_synchronization(test_db: DatabaseManager):
    """Updating an article title/summary must update articles_fts without duplicates."""
    art = NormalizedArticle(
        id="test_art_002",
        title="Cyclone Alert Issued for Coastal Andhra",
        url="https://example.com/cyclone",
        publisher="NDTV",
        published_at="2026-11-15T00:00:00Z",
        ingested_at="2026-11-15T00:05:00Z",
        source_type="rss",
        summary="Heavy rain forecast across coastal districts.",
    )
    test_db.upsert_article(art)

    engine = ArticleSearchEngine(test_db)
    assert engine.search_articles(query="Cyclone")["total_matching"] == 1

    # Update article title
    art.title = "Severe Cyclone Warning Downgraded for Andhra"
    test_db.upsert_article(art)

    # Search for new title term
    res_new = engine.search_articles(query="Downgraded")
    assert res_new["total_matching"] == 1
    assert res_new["items"][0].title == "Severe Cyclone Warning Downgraded for Andhra"

    # Verify no duplicate entries exist in FTS
    with test_db._connect() as conn:
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM articles_fts WHERE id = 'test_art_002'")
        assert c.fetchone()[0] == 1


def test_article_delete_trigger_synchronization(test_db: DatabaseManager):
    """Deleting an article from 'articles' must remove it from 'articles_fts'."""
    art = NormalizedArticle(
        id="test_art_003",
        title="Temporary Story to Delete",
        url="https://example.com/delete-me",
        publisher="Indian Express",
        published_at="2026-11-15T00:00:00Z",
        ingested_at="2026-11-15T00:05:00Z",
        source_type="rss",
        summary="This text will be purged.",
    )
    test_db.upsert_article(art)

    engine = ArticleSearchEngine(test_db)
    assert engine.search_articles(query="Temporary")["total_matching"] == 1

    with test_db._connect() as conn:
        conn.execute("DELETE FROM articles WHERE id = 'test_art_003'")

    assert engine.search_articles(query="Temporary")["total_matching"] == 0


def test_phrase_and_boolean_search(test_db: DatabaseManager):
    """Test exact phrase matching, boolean AND, and boolean NOT."""
    art1 = NormalizedArticle(
        id="art_phr_1",
        title="High Speed Rail Project Approved in Gujarat",
        url="https://example.com/rail-1",
        publisher="The Hindu",
        published_at="2026-11-15T00:00:00Z",
        ingested_at="2026-11-15T00:05:00Z",
        source_type="rss",
        summary="Bullet train corridor construction accelerated.",
    )
    art2 = NormalizedArticle(
        id="art_phr_2",
        title="Metro Rail Phase 2 Inauguration in Bengaluru",
        url="https://example.com/rail-2",
        publisher="Deccan Herald",
        published_at="2026-11-15T00:00:00Z",
        ingested_at="2026-11-15T00:05:00Z",
        source_type="rss",
        summary="New metro stations open to public.",
    )
    test_db.upsert_articles([art1, art2])
    engine = ArticleSearchEngine(test_db)

    # 1. Exact phrase search
    res_phrase = engine.search_articles(query='"High Speed Rail"')
    assert res_phrase["total_matching"] == 1
    assert res_phrase["items"][0].id == "art_phr_1"

    # 2. Boolean NOT search
    res_not = engine.search_articles(query="Rail NOT Bengaluru")
    assert res_not["total_matching"] == 1
    assert res_not["items"][0].id == "art_phr_1"


def test_weighted_bm25_ranking(test_db: DatabaseManager):
    """Title matches must rank higher (more relevant) than summary-only matches."""
    art_title_match = NormalizedArticle(
        id="rank_title",
        title="Semiconductor Fabrication Facility Announced in Dholera",
        url="https://example.com/semi-1",
        publisher="The Hindu",
        published_at="2026-11-15T00:00:00Z",
        ingested_at="2026-11-15T00:05:00Z",
        source_type="rss",
        summary="General tech investment across multiple states.",
    )
    art_summary_match = NormalizedArticle(
        id="rank_summary",
        title="Gujarat Industrial Investment Overview",
        url="https://example.com/semi-2",
        publisher="Times of India",
        published_at="2026-11-15T00:00:00Z",
        ingested_at="2026-11-15T00:05:00Z",
        source_type="rss",
        summary="The state attracts semiconductor investment in Dholera.",
    )
    test_db.upsert_articles([art_title_match, art_summary_match])
    engine = ArticleSearchEngine(test_db)

    res = engine.search_articles(query="Semiconductor", sort_order="Relevance")
    assert res["total_matching"] == 2
    # Title match must be first
    assert res["items"][0].id == "rank_title"
    assert res["items"][1].id == "rank_summary"


def test_xss_safe_snippet_highlighting(test_db: DatabaseManager):
    """Snippet formatting must strictly HTML-escape untrusted article text."""
    art_xss = NormalizedArticle(
        id="art_xss",
        title="Clean Title",
        url="https://example.com/xss",
        publisher="Security Wire",
        published_at="2026-11-15T00:00:00Z",
        ingested_at="2026-11-15T00:05:00Z",
        source_type="rss",
        summary="<script>alert('pwned')</script> Critical vulnerability found in biometric voting systems.",
    )
    test_db.upsert_article(art_xss)
    engine = ArticleSearchEngine(test_db)

    res = engine.search_articles(query="biometric", enable_snippets=True)
    assert res["total_matching"] == 1
    snip = res["items"][0].matching_snippet
    assert snip is not None
    # Script tag must be escaped to &lt;script&gt;
    assert "<script>" not in snip
    assert "&lt;script&gt;" in snip
    # But mark tags for highlighting should be preserved
    assert "<mark" in snip
    assert "</mark>" in snip


def test_rebuild_fts_indexes_operation(test_db: DatabaseManager):
    """Rebuild maintenance command must successfully re-index all underlying records."""
    for i in range(10):
        art = NormalizedArticle(
            id=f"rebuild_art_{i}",
            title=f"Sample Article Number {i}",
            url=f"https://example.com/{i}",
            publisher="The Hindu",
            published_at="2026-11-15T00:00:00Z",
            ingested_at="2026-11-15T00:05:00Z",
            source_type="rss",
            summary=f"Summary for index rebuild validation test {i}.",
        )
        test_db.upsert_article(art)

    res = test_db.rebuild_fts_indexes()
    assert res["success"] is True
    assert res["articles_fts_rebuilt"] is True

    report = test_db.check_fts_integrity()
    assert report["all_healthy"] is True
    assert report["articles_indexed_count"] == 10


def test_missing_and_orphaned_record_detection_and_repair(test_db: DatabaseManager):
    """Test that check_fts_integrity detects missing/orphaned records and rebuild repairs them."""
    # Insert 5 articles
    for i in range(5):
        art = NormalizedArticle(
            id=f"art_sync_{i}",
            title=f"Article Title {i}",
            url=f"https://example.com/sync/{i}",
            publisher="The Hindu",
            published_at="2026-11-15T00:00:00Z",
            ingested_at="2026-11-15T00:05:00Z",
            source_type="rss",
            summary=f"Summary {i}",
        )
        test_db.upsert_article(art)

    # Artificially delete an FTS record directly to simulate missing FTS entry
    with test_db._connect() as conn:
        conn.execute("DELETE FROM articles_fts WHERE id = 'art_sync_0'")
        # Insert an orphan record directly into FTS
        conn.execute(
            "INSERT INTO articles_fts (id, title, summary, publisher) VALUES ('orphan_id', 'Orphan', '', '')"
        )

    # Integrity check must detect inconsistency
    report = test_db.check_fts_integrity()
    assert report["all_healthy"] is False
    assert report["articles_missing_count"] == 1
    assert report["articles_orphaned_count"] == 1

    # Rebuild indexes
    rebuild = test_db.rebuild_fts_indexes()
    assert rebuild["success"] is True

    # Post-rebuild must be 100% clean
    clean_report = test_db.check_fts_integrity()
    assert clean_report["all_healthy"] is True
    assert clean_report["articles_missing_count"] == 0
    assert clean_report["articles_orphaned_count"] == 0
    assert clean_report["articles_indexed_count"] == 5


def test_publisher_mutation_triggers(test_db: DatabaseManager):
    """Updating publisher in articles table must update publisher in articles_fts."""
    art = NormalizedArticle(
        id="art_pub_change",
        title="Exclusive Investigation into Water Infrastructure",
        url="https://example.com/water",
        publisher="Regional Wire",
        published_at="2026-11-15T00:00:00Z",
        ingested_at="2026-11-15T00:05:00Z",
        source_type="rss",
        summary="Water distribution in rural areas.",
    )
    test_db.upsert_article(art)
    engine = ArticleSearchEngine(test_db)

    # Search by publisher name
    assert engine.search_articles(query="Regional")["total_matching"] == 1

    # Mutate publisher
    art.publisher = "National Bureau"
    test_db.upsert_article(art)

    # Old publisher must not match
    assert engine.search_articles(query="Regional")["total_matching"] == 0
    # New publisher must match
    assert engine.search_articles(query="National")["total_matching"] == 1


def test_unicode_latin_diacritics_and_indic_same_script(test_db: DatabaseManager):
    """Verifies that unicode61 diacritic stripping works for Latin diacritics,
    and same-script Indic text matches, while clarifying that transliteration across
    scripts is NOT performed by FTS5."""
    art = NormalizedArticle(
        id="art_diacritic",
        title="Archaeological findings at Śiva Temple in Mahārāṣṭra",
        url="https://example.com/arch",
        publisher="Culture Daily",
        published_at="2026-11-15T00:00:00Z",
        ingested_at="2026-11-15T00:05:00Z",
        source_type="rss",
        summary="Devanagari title also mentioned: महाराष्ट्र पुरातत्व विभाग.",
    )
    test_db.upsert_article(art)
    engine = ArticleSearchEngine(test_db)

    # 1. Latin diacritic stripping (remove_diacritics 2): "Siva" matches "Śiva"
    res_latin = engine.search_articles(query="Siva")
    assert res_latin["total_matching"] == 1

    # 2. Same-script Indic matching: "महाराष्ट्र" matches "महाराष्ट्र"
    res_indic = engine.search_articles(query="महाराष्ट्र")
    assert res_indic["total_matching"] == 1

    # 3. Cross-script transliteration limitation: "Maharashtra" does NOT match "महाराष्ट्र"
    # (unless the English text itself contains "Maharashtra", which it does as Mahārāṣṭra)
    res_devanagari_only = engine.search_articles(query="पुरातत्व")
    assert res_devanagari_only["total_matching"] == 1

    # Searching in Latin script for a Devanagari-only word does NOT match
    res_cross = engine.search_articles(query="puratattva")
    assert res_cross["total_matching"] == 0


def test_search_fallback_on_corrupt_or_missing_fts(test_db: DatabaseManager):
    """When FTS table is dropped or unavailable, engine must gracefully fall back to relational LIKE."""
    art = NormalizedArticle(
        id="art_fallback",
        title="Renewable Solar Energy Capacity Expands in Rajasthan",
        url="https://example.com/solar",
        publisher="Solar Watch",
        published_at="2026-11-15T00:00:00Z",
        ingested_at="2026-11-15T00:05:00Z",
        source_type="rss",
        summary="Thar desert solar parks add 2000 MW grid capacity.",
    )
    test_db.upsert_article(art)
    engine = ArticleSearchEngine(test_db)

    # Primary FTS search works
    assert engine.search_articles(query="Solar")["total_matching"] == 1

    # Drop FTS virtual table to simulate index corruption or unavailability
    with test_db._connect() as conn:
        conn.execute("DROP TABLE articles_fts")

    # Engine must not raise an unhandled exception; it must fall back to SQL LIKE
    res_fallback = engine.search_articles(query="Solar")
    assert res_fallback["total_matching"] == 1
    assert res_fallback["items"][0].id == "art_fallback"
