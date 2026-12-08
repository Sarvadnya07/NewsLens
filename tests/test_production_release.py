"""Production release engineering verification test suite.

Validates the release management operations:
1. Online SQLite database backup creation and verification.
2. Safe database restoration with integrity checking.
3. WAL maintenance checkpoint execution.
4. Standalone migration runner execution.
5. Production secret loading via `_FILE` convention.
6. Smoke test secret leakage detection heuristics.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.backup_db import create_backup, verify_backup_integrity
from scripts.migrate import run_controlled_migration
from scripts.restore_db import restore_database
from scripts.smoke_test import audit_for_secrets
from scripts.wal_checkpoint import run_checkpoint
from src.config import Settings
from src.storage.database import DatabaseManager


@pytest.fixture
def temp_db(tmp_path: Path):
    """Provides an isolated initialized NewsLens database."""
    db_file = tmp_path / "test_production.db"
    db_mgr = DatabaseManager(db_path=str(db_file))
    # Insert test article
    with db_mgr._connect() as conn:
        conn.execute(
            """
            INSERT INTO articles (id, title, url, publisher, published_at, ingested_at, source_type, origin)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "prod_test_001",
                "Production Engineering Test Article",
                "https://thehindu.com/news/production-test",
                "The Hindu",
                "2026-11-15T00:00:00Z",
                "2026-11-15T00:00:00Z",
                "rss",
                "rss",
            ),
        )
    return db_file


def test_backup_and_verify_integrity(temp_db: Path, tmp_path: Path):
    """Verifies that create_backup creates a consistent, verified SQLite snapshot."""
    backup_dir = tmp_path / "backups"
    backup_file = create_backup(
        db_path=str(temp_db),
        backup_dir=str(backup_dir),
        retention_days=7,
    )

    assert backup_file.is_file()
    assert backup_file.name.startswith("newslens_backup_")

    is_valid, counts = verify_backup_integrity(backup_file)
    assert is_valid is True
    assert counts.get("articles") == 1
    assert counts.get("latest_schema_version", 0) >= 5


def test_restore_database_lifecycle(temp_db: Path, tmp_path: Path):
    """Verifies safe database restoration into an active target."""
    backup_dir = tmp_path / "backups"
    backup_file = create_backup(
        db_path=str(temp_db),
        backup_dir=str(backup_dir),
        retention_days=7,
    )

    # Modify source DB by adding a canary article
    db_mgr = DatabaseManager(db_path=str(temp_db))
    with db_mgr._connect() as conn:
        conn.execute(
            """
            INSERT INTO articles (id, title, url, publisher, published_at, ingested_at, source_type, origin)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "canary_post_backup",
                "Canary Article Added After Backup",
                "https://thehindu.com/news/canary",
                "The Hindu",
                "2026-11-15T01:00:00Z",
                "2026-11-15T01:00:00Z",
                "rss",
                "rss",
            ),
        )
        count = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
        assert count == 2

    # Restore from the original backup (which had 1 article)
    success = restore_database(
        backup_file=str(backup_file),
        target_db_path=str(temp_db),
        create_safety_snapshot=True,
    )
    assert success is True

    # Verify that the restored DB now has exactly 1 article (canary rolled back)
    with db_mgr._connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
        assert count == 1
        row = conn.execute("SELECT id FROM articles WHERE id = 'canary_post_backup'").fetchone()
        assert row is None


def test_wal_checkpoint_execution(temp_db: Path):
    """Verifies that WAL checkpoint runs cleanly on an active database."""
    success, stats = run_checkpoint(db_path=str(temp_db), mode="PASSIVE")
    assert success is True
    assert "log_frames" in stats
    assert "checkpointed_frames" in stats


def test_controlled_migration_runner(tmp_path: Path):
    """Verifies that run_controlled_migration initializes a fresh DB cleanly."""
    fresh_db = tmp_path / "fresh_migration.db"
    assert not fresh_db.exists()

    success = run_controlled_migration(db_path=str(fresh_db), backup_before_migrate=False)
    assert success is True
    assert fresh_db.exists()

    is_valid, counts = verify_backup_integrity(fresh_db)
    assert is_valid is True
    assert counts.get("latest_schema_version", 0) >= 5


def test_secret_loading_from_file(tmp_path: Path, monkeypatch):
    """Verifies that Settings loads credentials via the _FILE convention."""
    secret_file = tmp_path / "admin_key.txt"
    secret_file.write_text("very_secure_admin_key_12345\n", encoding="utf-8")

    monkeypatch.setenv("ADMIN_API_KEY_FILE", str(secret_file))
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)

    s = Settings()
    assert s.ADMIN_API_KEY == "very_secure_admin_key_12345"


def test_smoke_test_secret_leak_audit():
    """Verifies that audit_for_secrets flags unredacted credentials and accepts safe responses."""
    safe_body = '{"status": "ok", "items": [{"id": "1", "title": "Headline"}]}'
    assert audit_for_secrets(safe_body) == []

    leaked_bearer = '{"token": "Bearer abcdef1234567890xyz"}'
    violations = audit_for_secrets(leaked_bearer)
    assert len(violations) > 0

    leaked_api_key = '{"url": "https://api.example.com?api-key=supersecretkey999"}'
    violations = audit_for_secrets(leaked_api_key)
    assert len(violations) > 0
