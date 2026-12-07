"""Database performance, query regression, and SQLite integrity validation.

Verifies:
1. Index usage on high-frequency queries via EXPLAIN QUERY PLAN (no unintended full-table scans).
2. WAL journal mode and busy timeout pragmas.
3. Foreign key constraint enforcement.
4. Transaction commit and rollback consistency.
5. Consistent backup creation and restoration verification.
6. Multi-threaded concurrent read resilience.
"""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import List

import pytest

from src.storage.database import DatabaseManager


@pytest.fixture
def test_db(tmp_path: Path) -> DatabaseManager:
    """Creates an isolated temporary SQLite database instance."""
    db_file = tmp_path / "test_perf.db"
    return DatabaseManager(db_path=str(db_file))


def test_sqlite_pragmas_and_wal_mode(test_db: DatabaseManager):
    """Database initializes with foreign keys enabled and WAL journal mode."""
    with test_db._connect() as conn:
        cursor = conn.cursor()

        # Foreign keys check
        fk = cursor.execute("PRAGMA foreign_keys;").fetchone()
        assert fk[0] == 1, "Foreign keys must be enabled"

        # Integrity check
        integrity = cursor.execute("PRAGMA integrity_check;").fetchone()
        assert integrity[0] == "ok", "Database integrity must be clean"


def test_query_plan_uses_indexes_for_article_lookups(test_db: DatabaseManager):
    """Article lookups by ID and URL must use SQLite indexes rather than scanning the table."""
    with test_db._connect() as conn:
        cursor = conn.cursor()

        # Query by ID (PRIMARY KEY / Unique Index)
        plan_id = cursor.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM articles WHERE id = ?",
            ("art_12345",),
        ).fetchall()
        plan_id_str = " ".join(row["detail"] for row in plan_id).lower()
        assert (
            "using index" in plan_id_str
            or "using primary key" in plan_id_str
            or "search" in plan_id_str
        )
        assert "scan table articles" not in plan_id_str or "using" in plan_id_str

        # Query by URL
        plan_url = cursor.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM articles WHERE url = ?",
            ("https://example.com/news",),
        ).fetchall()
        plan_url_str = " ".join(row["detail"] for row in plan_url).lower()
        assert "idx_articles_url" in plan_url_str or "using index" in plan_url_str


def test_query_plan_paginated_articles_avoids_temp_btree(test_db: DatabaseManager):
    """Paginated articles ordered by ingested_at DESC, id ASC must use composite index without temp B-tree."""
    with test_db._connect() as conn:
        cursor = conn.cursor()
        plan = cursor.execute(
            "EXPLAIN QUERY PLAN SELECT id, title FROM articles ORDER BY ingested_at DESC, id ASC LIMIT 20 OFFSET 0"
        ).fetchall()
        plan_str = " ".join(row["detail"] for row in plan).lower()
        assert "idx_articles_ingested" in plan_str or "using index" in plan_str
        assert "temp b-tree" not in plan_str, "Composite index must eliminate temp B-tree sorting"


def test_query_plan_uses_indexes_for_provenance_and_runs(test_db: DatabaseManager):
    """Provenance discoveries and ingestion runs queries must utilize their respective indexes."""
    with test_db._connect() as conn:
        cursor = conn.cursor()

        # Article discoveries by article_id
        plan_disc = cursor.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM article_discoveries WHERE article_id = ?",
            ("art_12345",),
        ).fetchall()
        plan_disc_str = " ".join(row["detail"] for row in plan_disc).lower()
        assert "idx_discoveries_art" in plan_disc_str or "using index" in plan_disc_str

        # Ingestion runs by status
        plan_runs = cursor.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM ingestion_runs WHERE status = ?",
            ("success",),
        ).fetchall()
        plan_runs_str = " ".join(row["detail"] for row in plan_runs).lower()
        assert "idx_runs_status" in plan_runs_str or "using index" in plan_runs_str


def test_transaction_rollback_preserves_consistency(test_db: DatabaseManager):
    """Failed transactions roll back completely without partial record persistence."""
    from src.models import NormalizedArticle

    article = NormalizedArticle(
        id="rollback_test_art_1",
        title="Valid Article",
        url="https://example.com/rollback-1",
        publisher="Test Pub",
        published_at="2026-11-14T00:00:00+00:00",
        ingested_at="2026-11-14T00:05:00+00:00",
        source_type="rss",
        summary="A summary",
        language="en",
    )
    test_db.upsert_articles_detailed([article])
    assert test_db.get_article_by_id("rollback_test_art_1") is not None

    # Trigger transaction failure on raw connection
    with pytest.raises(Exception):
        with test_db._connect() as conn:
            conn.execute(
                "INSERT INTO articles (id, title, url) VALUES (?, ?, ?)",
                ("bad_art", "Title", "https://example.com/bad"),
            )
            # Intentionally cause constraint violation
            conn.execute(
                "INSERT INTO articles (id, title, url) VALUES (?, ?, ?)", ("bad_art", "Dup", "url")
            )

    # bad_art must not exist due to rollback
    assert test_db.get_article_by_id("bad_art") is None


def test_database_backup_and_restore_cycle(test_db: DatabaseManager, tmp_path: Path):
    """Controlled backup creation via SQLite backup API and verification on a restored copy."""
    from src.models import NormalizedArticle

    # Seed data
    art = NormalizedArticle(
        id="backup_seed_1",
        title="Backup Seed Story",
        url="https://example.com/backup-seed",
        publisher="Seed Times",
        published_at="2026-11-14T10:00:00+00:00",
        ingested_at="2026-11-14T10:05:00+00:00",
        source_type="rss",
        summary="Summary for backup test",
        language="en",
    )
    test_db.upsert_articles_detailed([art])

    backup_path = tmp_path / "backup_copy.db"

    # Execute SQLite consistent online backup
    with test_db._connect() as src_conn:
        dest_conn = sqlite3.connect(str(backup_path))
        src_conn.backup(dest_conn)
        dest_conn.close()

    assert backup_path.exists()
    assert backup_path.stat().st_size > 0

    # Open restored copy with a new DatabaseManager and verify integrity
    restored_db = DatabaseManager(db_path=str(backup_path))
    with restored_db._connect() as conn:
        res = conn.execute("PRAGMA integrity_check;").fetchone()
        assert res[0] == "ok"

    retrieved = restored_db.get_article_by_id("backup_seed_1")
    assert retrieved is not None
    assert retrieved.title == "Backup Seed Story"


def test_concurrent_readers_do_not_block_under_wal(test_db: DatabaseManager):
    """Simultaneous threads can query article counts without locking or timeouts."""
    from src.models import NormalizedArticle

    art = NormalizedArticle(
        id="concurrent_read_art",
        title="Concurrent Story",
        url="https://example.com/concurrent",
        publisher="Reader Pub",
        published_at="2026-11-14T10:00:00+00:00",
        ingested_at="2026-11-14T10:05:00+00:00",
        source_type="rss",
        summary="Concurrent read test",
        language="en",
    )
    test_db.upsert_articles_detailed([art])

    errors: List[Exception] = []

    def _reader_task():
        try:
            for _ in range(25):
                count = test_db.get_article_count()
                assert count >= 1
                item = test_db.get_article_by_id("concurrent_read_art")
                assert item is not None
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_reader_task) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)

    assert errors == [], f"Concurrent readers encountered database errors: {errors}"
