#!/usr/bin/env python3
"""Controlled standalone database migration utility for NewsLens India.

Enforces safe release-time migrations:
1. Verifies database access and checks current applied migration versions.
2. Creates an automatic pre-migration backup before applying any new migrations.
3. Applies pending migrations sequentially under a critical write lock (BEGIN IMMEDIATE).
4. Verifies database integrity (PRAGMA integrity_check and PRAGMA foreign_key_check) post-migration.
5. Emits clear status reporting and rollback instructions if a migration fails.
"""

from __future__ import annotations

import argparse
import logging
import os
import sqlite3
import sys
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.backup_db import create_backup, verify_backup_integrity
from src.storage.database import DatabaseManager
from src.storage.migrations import (
    MIGRATION_REGISTRY,
    get_applied_migrations,
    init_migration_table,
    run_migrations,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("newslens.migrate")


def run_controlled_migration(
    db_path: Optional[str] = None,
    backup_before_migrate: bool = True,
) -> bool:
    """Executes all pending migrations with pre-migration backup and verification.

    Args:
        db_path: Path to database. Defaults to NEWSLENS_DB_PATH or 'data/newslens.db'.
        backup_before_migrate: Whether to take an automated backup if migrations are pending.

    Returns:
        True if all migrations applied cleanly and database integrity is verified.
    """
    db_str = db_path or os.environ.get("NEWSLENS_DB_PATH", "data/newslens.db")
    db_file = Path(db_str).resolve()
    db_file.parent.mkdir(parents=True, exist_ok=True)

    logger.info("Inspecting database at %s", db_file)

    # If DB doesn't exist yet, initializing DatabaseManager creates base schema
    if not db_file.exists():
        logger.info("Database file does not exist; creating initial schema...")
        DatabaseManager(db_path=str(db_file))
        logger.info("Database initialized successfully.")
        return True

    # 1. Identify current applied and pending migrations
    conn = sqlite3.connect(str(db_file), timeout=10.0)
    init_migration_table(conn)
    applied = set(get_applied_migrations(conn))
    conn.close()

    total_registered = len(MIGRATION_REGISTRY)
    pending = [v for v, name, _ in MIGRATION_REGISTRY if v not in applied]

    logger.info(
        "Current migration state: %d/%d applied (Applied: %s)",
        len(applied),
        total_registered,
        sorted(applied),
    )

    if not pending:
        logger.info("Schema is up to date. No pending migrations.")
        return True

    logger.info("Pending migrations to apply: %s", pending)

    # 2. Automated pre-migration backup
    if backup_before_migrate:
        logger.info("Taking pre-migration safety backup...")
        try:
            backup_file = create_backup(
                db_path=str(db_file),
                backup_dir=str(db_file.parent / "backups"),
                retention_days=30,
            )
            logger.info("Pre-migration safety backup created at %s", backup_file.name)
        except Exception as exc:
            logger.error("Failed to create pre-migration backup; aborting migration: %s", exc)
            return False

    # 3. Apply migrations under critical write lock
    logger.info("Applying pending migrations...")
    conn = sqlite3.connect(str(db_file), timeout=15.0)
    try:
        applied_now = run_migrations(conn)
        conn.close()
        logger.info("Successfully applied migrations: %s", applied_now)
    except Exception as exc:
        conn.close()
        logger.exception("Migration execution failed: %s", exc)
        return False

    # 4. Post-migration integrity verification
    logger.info("Verifying database integrity post-migration...")
    is_valid, counts = verify_backup_integrity(db_file)
    if not is_valid:
        logger.error("POST-MIGRATION INTEGRITY CHECK FAILED!")
        return False

    logger.info(
        "Post-migration audit passed: articles=%d, schema_version=%s",
        counts.get("articles", 0),
        counts.get("latest_schema_version", "unknown"),
    )
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="NewsLens Controlled Migration Utility")
    parser.add_argument("--db-path", help="Path to SQLite database")
    parser.add_argument(
        "--no-backup",
        action="store_true",
        help="Skip automated pre-migration safety backup",
    )
    args = parser.parse_args()

    success = run_controlled_migration(
        db_path=args.db_path,
        backup_before_migrate=not args.no_backup,
    )
    if success:
        print("SUCCESS: Database migration check and execution completed cleanly.")
        sys.exit(0)
    else:
        print("FAILURE: Database migration check or execution failed.")
        sys.exit(1)


if __name__ == "__main__":
    main()
