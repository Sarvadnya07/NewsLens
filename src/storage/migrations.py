"""Database schema migration engine for NewsLens India.

Provides versioned, additive, idempotent migrations with provenance tracking
in the `schema_migrations` table.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from datetime import datetime, timezone
from typing import Callable, List, Tuple

logger = logging.getLogger(__name__)


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    """Checks if a table exists in SQLite master."""
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    return cursor.fetchone() is not None


def _get_table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    """Returns set of column names for a given SQLite table."""
    cursor = conn.cursor()
    try:
        cursor.execute(f"PRAGMA table_info({table_name})")
        return {row[1] for row in cursor.fetchall()}
    except sqlite3.Error:
        return set()


def _migration_001_add_origin_and_telemetry(conn: sqlite3.Connection) -> None:
    """Migration 001:
    - Add persistent 'origin' column to articles with index if table exists.
    - Backfill 'origin' from source_type and preserve manual submissions.
    - Add operational telemetry columns to source_status table if table exists.
    - Mark retired sources (e.g. Deccan Herald) as inactive (is_active=0).
    """
    cursor = conn.cursor()

    # 1. Update articles table if present
    if _table_exists(conn, "articles"):
        article_cols = _get_table_columns(conn, "articles")
        if "origin" not in article_cols:
            logger.info("Adding 'origin' column to articles table")
            cursor.execute("ALTER TABLE articles ADD COLUMN origin TEXT NOT NULL DEFAULT 'unknown'")

        # Backfill origin with explicit, validated source_type mapping
        cursor.execute("""
            UPDATE articles
            SET origin = CASE
                WHEN source_type = 'rss' THEN 'rss'
                WHEN source_type = 'gdelt' THEN 'gdelt'
                WHEN source_type = 'manual' THEN 'manual'
                ELSE 'unknown'
            END
            WHERE origin IS NULL OR origin = 'unknown' OR origin = ''
        """)
        # Specifically protect manual user submissions
        cursor.execute("""
            UPDATE articles
            SET origin = 'manual'
            WHERE id LIKE 'manual_%' OR source_type = 'manual'
        """)

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_articles_origin ON articles(origin)")

    # 2. Update source_status table if present
    if _table_exists(conn, "source_status"):
        source_cols = _get_table_columns(conn, "source_status")
        telemetry_columns = [
            ("last_attempt_at", "TEXT"),
            ("last_attempt_status", "TEXT"),
            ("last_successful_refresh_at", "TEXT"),
            ("last_http_status", "INTEGER"),
            ("last_latency_ms", "REAL"),
            ("new_items_inserted", "INTEGER DEFAULT 0"),
            ("is_active", "INTEGER DEFAULT 1"),
        ]

        for col_name, col_def in telemetry_columns:
            if col_name not in source_cols:
                logger.info("Adding '%s' column to source_status table", col_name)
                cursor.execute(f"ALTER TABLE source_status ADD COLUMN {col_name} {col_def}")

        # Backfill telemetry fields from existing columns
        cursor.execute("""
            UPDATE source_status
            SET last_attempt_at = COALESCE(last_attempt_at, last_refresh_at)
            WHERE last_attempt_at IS NULL
        """)
        cursor.execute("""
            UPDATE source_status
            SET last_attempt_status = COALESCE(last_attempt_status, status)
            WHERE last_attempt_status IS NULL
        """)
        cursor.execute("""
            UPDATE source_status
            SET last_successful_refresh_at = CASE
                WHEN status = 'success' THEN COALESCE(last_successful_refresh_at, last_refresh_at)
                ELSE last_successful_refresh_at
            END
            WHERE last_successful_refresh_at IS NULL AND status = 'success'
        """)
        cursor.execute("""
            UPDATE source_status
            SET is_active = CASE
                WHEN source_name LIKE '%Deccan%' THEN 0
                ELSE 1
            END
        """)


def _migration_002_add_discoveries_and_quotas(conn: sqlite3.Connection) -> None:
    """Migration 002:
    - Add 'article_discoveries' table for multi-provider provenance tracking.
    - Add 'provider_request_log' table for persistent quota governance.
    - Backfill initial discovery events for existing articles.
    """
    cursor = conn.cursor()

    # 1. Multi-provider provenance table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS article_discoveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id TEXT NOT NULL,
            provider_id TEXT NOT NULL,
            provider_article_id TEXT,
            discovery_profile TEXT NOT NULL DEFAULT 'default',
            discovered_at TEXT NOT NULL,
            metadata_json TEXT,
            FOREIGN KEY(article_id) REFERENCES articles(id) ON DELETE CASCADE
        )
    """)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_discoveries_art ON article_discoveries(article_id)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_discoveries_prov ON article_discoveries(provider_id)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_discoveries_prof ON article_discoveries(discovery_profile)"
    )
    cursor.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_discoveries_unique_event ON article_discoveries(article_id, provider_id, discovery_profile)"
    )

    # 2. Persistent quota request log
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS provider_request_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            provider_id TEXT NOT NULL,
            profile TEXT NOT NULL,
            requested_at TEXT NOT NULL,
            status_code INTEGER,
            outcome TEXT NOT NULL,
            credits_consumed INTEGER DEFAULT 1,
            latency_ms REAL
        )
    """)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_reqlog_prov_time ON provider_request_log(provider_id, requested_at)"
    )

    # 3. Additive backfill for existing articles
    if _table_exists(conn, "articles"):
        cursor.execute("""
            INSERT INTO article_discoveries (article_id, provider_id, provider_article_id, discovery_profile, discovered_at, metadata_json)
            SELECT
                id,
                CASE
                    WHEN origin = 'rss' THEN 'rss_syndicate'
                    WHEN origin = 'gdelt' THEN 'gdelt_doc_api'
                    WHEN origin = 'newsdata' THEN 'newsdata_io'
                    WHEN origin = 'manual' THEN 'manual_submission'
                    ELSE origin
                END,
                id,
                'initial_ingest',
                ingested_at,
                '{}'
            FROM articles
            WHERE id NOT IN (SELECT article_id FROM article_discoveries)
        """)


def _migration_003_add_fact_check_claims(conn: sqlite3.Connection) -> None:
    """Migration 003:
    - Add 'fact_check_claims' table for storing ClaimReview evidence records independently of news articles.
    """
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS fact_check_claims (
            id TEXT PRIMARY KEY,
            claim_text TEXT NOT NULL,
            claimant TEXT,
            claim_date TEXT,
            rating_text TEXT,
            rating_standardized TEXT,
            publisher_name TEXT NOT NULL,
            publisher_site TEXT,
            fact_check_url TEXT NOT NULL,
            review_date TEXT,
            language_code TEXT,
            matched_article_id TEXT,
            retrieved_at TEXT NOT NULL,
            raw_metadata TEXT,
            FOREIGN KEY(matched_article_id) REFERENCES articles(id) ON DELETE SET NULL
        )
    """)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_fc_matched ON fact_check_claims(matched_article_id)"
    )
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_fc_pub ON fact_check_claims(publisher_name)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_fc_time ON fact_check_claims(retrieved_at)")


def _migration_004_add_effective_date_index(conn: sqlite3.Connection) -> None:
    """Migration 004:
    - Add an expression index matching the effective-date ordering used by every
      article listing. Without it, ORDER BY falls back to a full scan plus a
      temporary B-tree, which grows linearly with the article ledger.
    - Add index on articles(url) to accelerate canonical URL lookups and deduplication.
    """
    cursor = conn.cursor()
    if _table_exists(conn, "articles"):
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_articles_effective_date "
            "ON articles(COALESCE(NULLIF(published_at, ''), ingested_at) DESC, id ASC)"
        )
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_articles_url ON articles(url)")


def _migration_005_add_runtime_tables(conn: sqlite3.Connection) -> None:
    """Migration 005:
    - Add 'provider_runtime_state' table for circuit breaker and rate limiting.
    - Add 'ingestion_runs' table for orchestration tracking.
    - Add 'feed_cache' table for RSS conditional request caching.
    """
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS provider_runtime_state (
            provider_id TEXT PRIMARY KEY,
            circuit_state TEXT NOT NULL DEFAULT 'closed',
            consecutive_failures INTEGER NOT NULL DEFAULT 0,
            circuit_until TEXT,
            last_request_at TEXT,
            last_outcome TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ingestion_runs (
            execution_id TEXT PRIMARY KEY,
            scope TEXT NOT NULL,
            trigger TEXT NOT NULL,
            started_at TEXT NOT NULL,
            stale_after_at TEXT,
            status TEXT NOT NULL DEFAULT 'running',
            duration_seconds REAL,
            detail TEXT,
            articles_received INTEGER DEFAULT 0,
            articles_inserted INTEGER DEFAULT 0
        )
    """)
    run_cols = _get_table_columns(conn, "ingestion_runs")
    for col_name, col_def in (
        ("stale_after_at", "TEXT"),
        ("duration_seconds", "REAL"),
        ("detail", "TEXT"),
        ("articles_received", "INTEGER DEFAULT 0"),
        ("articles_inserted", "INTEGER DEFAULT 0"),
    ):
        if col_name not in run_cols:
            logger.info("Adding '%s' column to ingestion_runs table", col_name)
            cursor.execute(f"ALTER TABLE ingestion_runs ADD COLUMN {col_name} {col_def}")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ingestion_runs_status ON ingestion_runs(status)")
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS feed_cache (
            url TEXT PRIMARY KEY,
            etag TEXT,
            status TEXT NOT NULL,
            last_modified TEXT,
            fetched_at TEXT NOT NULL
        )
    """)


def _seed_fact_check_claims_from_json(conn: sqlite3.Connection) -> None:
    """Seeds historical accredited fact-check claims from data/fact_checks.json into SQLite."""
    data_path = os.environ.get(
        "NEWSLENS_FACT_CHECKS_PATH", os.path.join("data", "fact_checks.json")
    )
    if not os.path.exists(data_path):
        return
    try:
        with open(data_path, "r", encoding="utf-8") as f:
            records = json.load(f)
        if not isinstance(records, list):
            return

        cursor = conn.cursor()
        now_iso = datetime.now(timezone.utc).isoformat()
        for item in records:
            claim_id = str(item.get("claim_id", "")).strip()
            if not claim_id:
                continue
            claim_text = str(item.get("claim", "")).strip()
            if not claim_text:
                continue
            verdict = str(item.get("verdict", "")).strip()
            claimant = str(item.get("claimant", "")).strip() or None
            fact_checker = str(item.get("fact_checker", "")).strip() or "Unknown Watchdog"
            review_date = str(item.get("review_date", "")).strip() or None
            source_url = str(item.get("source_url", "")).strip() or ""
            explanation = str(item.get("explanation", "")).strip()

            meta = {
                "explanation": explanation,
                "seeded_from": "data/fact_checks.json",
            }
            cursor.execute(
                """
                INSERT OR IGNORE INTO fact_check_claims (
                    id, claim_text, claimant, claim_date, rating_text,
                    rating_standardized, publisher_name, publisher_site,
                    fact_check_url, review_date, language_code,
                    matched_article_id, retrieved_at, raw_metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    claim_id,
                    claim_text,
                    claimant,
                    review_date,
                    verdict,
                    verdict.lower(),
                    fact_checker,
                    None,
                    source_url,
                    review_date,
                    "en",
                    None,
                    now_iso,
                    json.dumps(meta),
                ),
            )
    except Exception as exc:
        logger.warning("Could not seed fact_check_claims from JSON: %s", exc)


def _migration_006_add_fts5_search(conn: sqlite3.Connection) -> None:
    """Migration 006:
    - Verify FTS5 extension availability in runtime SQLite.
    - Create 'articles_fts' virtual table with unicode61 tokenizer.
    - Create insert, update, and delete triggers keeping 'articles_fts' synchronized with 'articles'.
    - Backfill all existing articles into 'articles_fts'.
    - Create 'fact_check_claims_fts' virtual table with unicode61 tokenizer.
    - Create insert, update, and delete triggers keeping 'fact_check_claims_fts' synchronized with 'fact_check_claims'.
    - Seed 'fact_check_claims' from data/fact_checks.json if available.
    - Backfill 'fact_check_claims_fts'.
    """
    cursor = conn.cursor()

    # 1. Verify FTS5 capability in runtime
    try:
        cursor.execute("CREATE VIRTUAL TABLE IF NOT EXISTS _test_fts5 USING fts5(x)")
        cursor.execute("DROP TABLE _test_fts5")
    except sqlite3.OperationalError as exc:
        logger.error("SQLite FTS5 extension is not available in runtime: %s", exc)
        raise RuntimeError(
            "SQLite FTS5 is required but not supported by the runtime SQLite library"
        ) from exc

    # 2. Setup articles_fts
    if _table_exists(conn, "articles"):
        cursor.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS articles_fts USING fts5(
                id UNINDEXED,
                title,
                summary,
                publisher,
                tokenize = 'unicode61 remove_diacritics 2'
            )
        """)

        # Triggers for articles_fts
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS trg_articles_ai AFTER INSERT ON articles BEGIN
                INSERT INTO articles_fts(id, title, summary, publisher)
                VALUES (new.id, new.title, COALESCE(new.summary, ''), COALESCE(new.publisher, ''));
            END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS trg_articles_au AFTER UPDATE ON articles BEGIN
                DELETE FROM articles_fts WHERE id = old.id;
                INSERT INTO articles_fts(id, title, summary, publisher)
                VALUES (new.id, new.title, COALESCE(new.summary, ''), COALESCE(new.publisher, ''));
            END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS trg_articles_ad AFTER DELETE ON articles BEGIN
                DELETE FROM articles_fts WHERE id = old.id;
            END
        """)

        # Backfill existing articles into articles_fts
        cursor.execute("""
            INSERT INTO articles_fts(id, title, summary, publisher)
            SELECT id, title, COALESCE(summary, ''), COALESCE(publisher, '')
            FROM articles
            WHERE id NOT IN (SELECT id FROM articles_fts)
        """)

    # 3. Setup fact_check_claims_fts
    if _table_exists(conn, "fact_check_claims"):
        cursor.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS fact_check_claims_fts USING fts5(
                id UNINDEXED,
                claim_text,
                claimant,
                explanation,
                publisher_name,
                tokenize = 'unicode61 remove_diacritics 2'
            )
        """)

        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS trg_fact_check_claims_ai AFTER INSERT ON fact_check_claims BEGIN
                INSERT INTO fact_check_claims_fts(id, claim_text, claimant, explanation, publisher_name)
                VALUES (
                    new.id,
                    new.claim_text,
                    COALESCE(new.claimant, ''),
                    COALESCE(json_extract(new.raw_metadata, '$.explanation'), ''),
                    COALESCE(new.publisher_name, '')
                );
            END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS trg_fact_check_claims_au AFTER UPDATE ON fact_check_claims BEGIN
                DELETE FROM fact_check_claims_fts WHERE id = old.id;
                INSERT INTO fact_check_claims_fts(id, claim_text, claimant, explanation, publisher_name)
                VALUES (
                    new.id,
                    new.claim_text,
                    COALESCE(new.claimant, ''),
                    COALESCE(json_extract(new.raw_metadata, '$.explanation'), ''),
                    COALESCE(new.publisher_name, '')
                );
            END
        """)
        cursor.execute("""
            CREATE TRIGGER IF NOT EXISTS trg_fact_check_claims_ad AFTER DELETE ON fact_check_claims BEGIN
                DELETE FROM fact_check_claims_fts WHERE id = old.id;
            END
        """)

        # Seed fact_check_claims from data/fact_checks.json
        _seed_fact_check_claims_from_json(conn)

        # Backfill fact_check_claims_fts
        cursor.execute("""
            INSERT INTO fact_check_claims_fts(id, claim_text, claimant, explanation, publisher_name)
            SELECT
                id,
                claim_text,
                COALESCE(claimant, ''),
                COALESCE(json_extract(raw_metadata, '$.explanation'), ''),
                COALESCE(publisher_name, '')
            FROM fact_check_claims
            WHERE id NOT IN (SELECT id FROM fact_check_claims_fts)
        """)


def _migration_007_add_story_topic_dossier_tables(conn: sqlite3.Connection) -> None:
    """Migration 007:
    - Add normalized tables for Story Intelligence V2, Topic & Narrative Intelligence,
      and Advanced Investigation Dossiers with foreign-key constraints and indexes.
    """
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS story_clusters (
            cluster_id TEXT PRIMARY KEY,
            canonical_title TEXT NOT NULL,
            summary TEXT NOT NULL DEFAULT '',
            primary_article_id TEXT REFERENCES articles(id) ON DELETE SET NULL,
            article_count INTEGER NOT NULL DEFAULT 0,
            distinct_publisher_count INTEGER NOT NULL DEFAULT 0,
            estimated_origin_count INTEGER NOT NULL DEFAULT 0,
            first_observed_at TEXT,
            latest_observed_at TEXT,
            explanation TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        )
    """)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_story_clusters_latest ON story_clusters(latest_observed_at)"
    )

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS story_cluster_articles (
            cluster_id TEXT NOT NULL REFERENCES story_clusters(cluster_id) ON DELETE CASCADE,
            article_id TEXT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
            is_primary INTEGER NOT NULL DEFAULT 0,
            similarity_score REAL NOT NULL DEFAULT 0.0,
            title_similarity REAL NOT NULL DEFAULT 0.0,
            description_similarity REAL NOT NULL DEFAULT 0.0,
            keyword_overlap REAL NOT NULL DEFAULT 0.0,
            relationship_type TEXT NOT NULL,
            relationship_confidence REAL NOT NULL DEFAULT 0.0,
            evidence_json TEXT NOT NULL DEFAULT '{}',
            PRIMARY KEY (cluster_id, article_id)
        )
    """)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_sca_article ON story_cluster_articles(article_id)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_sca_rel ON story_cluster_articles(relationship_type)"
    )

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS topics (
            topic_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            normalized_slug TEXT NOT NULL UNIQUE,
            keywords_json TEXT NOT NULL DEFAULT '[]',
            entities_json TEXT NOT NULL DEFAULT '[]',
            first_observed_at TEXT,
            latest_observed_at TEXT,
            total_articles INTEGER NOT NULL DEFAULT 0,
            distinct_publishers INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_topics_latest ON topics(latest_observed_at)")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS topic_articles (
            topic_id TEXT NOT NULL REFERENCES topics(topic_id) ON DELETE CASCADE,
            article_id TEXT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
            relevance_score REAL NOT NULL DEFAULT 0.0,
            matched_terms_json TEXT NOT NULL DEFAULT '[]',
            PRIMARY KEY (topic_id, article_id)
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ta_article ON topic_articles(article_id)")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS topic_story_clusters (
            topic_id TEXT NOT NULL REFERENCES topics(topic_id) ON DELETE CASCADE,
            cluster_id TEXT NOT NULL REFERENCES story_clusters(cluster_id) ON DELETE CASCADE,
            relevance_score REAL NOT NULL DEFAULT 0.0,
            PRIMARY KEY (topic_id, cluster_id)
        )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_tsc_cluster ON topic_story_clusters(cluster_id)")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS investigations (
            investigation_id TEXT PRIMARY KEY,
            source_type TEXT NOT NULL,
            source_id TEXT NOT NULL,
            title TEXT NOT NULL,
            dossier_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_inv_source ON investigations(source_type, source_id)"
    )


def _migration_008_reconcile_ingestion_runs_columns(conn: sqlite3.Connection) -> None:
    """Migration 008: Ensure ingestion_runs has columns required by DatabaseManager."""
    if not _table_exists(conn, "ingestion_runs"):
        return
    cursor = conn.cursor()
    run_cols = _get_table_columns(conn, "ingestion_runs")
    for col_name, col_def in (
        ("stale_after_at", "TEXT"),
        ("duration_seconds", "REAL"),
        ("detail", "TEXT"),
        ("articles_received", "INTEGER DEFAULT 0"),
        ("articles_inserted", "INTEGER DEFAULT 0"),
    ):
        if col_name not in run_cols:
            logger.info("Migration 008: Adding '%s' column to ingestion_runs", col_name)
            cursor.execute(f"ALTER TABLE ingestion_runs ADD COLUMN {col_name} {col_def}")


MIGRATION_REGISTRY: List[Tuple[int, str, Callable[[sqlite3.Connection], None]]] = [
    (1, "001_add_origin_and_telemetry", _migration_001_add_origin_and_telemetry),
    (2, "002_add_discoveries_and_quotas", _migration_002_add_discoveries_and_quotas),
    (3, "003_add_fact_check_claims", _migration_003_add_fact_check_claims),
    (4, "004_add_effective_date_index", _migration_004_add_effective_date_index),
    (5, "005_add_runtime_tables", _migration_005_add_runtime_tables),
    (6, "006_add_fts5_search", _migration_006_add_fts5_search),
    (7, "007_add_story_topic_dossier_tables", _migration_007_add_story_topic_dossier_tables),
    (8, "008_reconcile_ingestion_runs_columns", _migration_008_reconcile_ingestion_runs_columns),
]


def init_migration_table(conn: sqlite3.Connection) -> None:
    """Ensures the schema_migrations tracking table exists."""
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
    """)


def get_applied_migrations(conn: sqlite3.Connection) -> List[int]:
    """Returns list of migration versions already applied to the database."""
    init_migration_table(conn)
    cursor = conn.cursor()
    cursor.execute("SELECT version FROM schema_migrations ORDER BY version ASC")
    return [row[0] for row in cursor.fetchall()]


def run_migrations(conn: sqlite3.Connection) -> List[int]:
    """Runs all pending migrations in order under a single write lock.

    Concurrent startups (several workers, or a restart overlapping another
    process) must not both decide a migration is unapplied. ``BEGIN IMMEDIATE``
    makes the applied-version read and the DDL one critical section, so a second
    process waits, then observes the committed versions and skips them.

    Returns list of migration versions applied in this invocation.
    """
    init_migration_table(conn)

    # Release any implicitly opened transaction so the lock can be taken explicitly.
    if conn.in_transaction:
        conn.commit()

    conn.execute("BEGIN IMMEDIATE")
    try:
        applied = set(get_applied_migrations(conn))
        applied_now: List[int] = []

        for version, name, migration_func in MIGRATION_REGISTRY:
            if version in applied:
                continue

            logger.info("Applying database migration %03d: %s", version, name)
            now_iso = datetime.now(timezone.utc).isoformat()
            cursor = conn.cursor()
            cursor.execute(f"SAVEPOINT migration_{version}")
            try:
                migration_func(conn)
                cursor.execute(
                    "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                    (version, name, now_iso),
                )
                cursor.execute(f"RELEASE SAVEPOINT migration_{version}")
                applied.add(version)
                applied_now.append(version)
            except Exception:
                cursor.execute(f"ROLLBACK TO SAVEPOINT migration_{version}")
                logger.exception("Migration %03d (%s) failed and was rolled back", version, name)
                raise

        conn.commit()
        return applied_now
    except Exception:
        conn.rollback()
        raise
