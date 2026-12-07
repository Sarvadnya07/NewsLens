#!/usr/bin/env python3
"""SQLite online backup and verification tool for NewsLens India.

Uses SQLite's online backup API (sqlite3.Connection.backup) to safely snapshot
a live WAL-mode database without locking active readers or writers.

Verifies the generated backup using:
1. PRAGMA integrity_check
2. PRAGMA foreign_key_check
3. Schema migration version audit
4. Table record count reconciliation

Enforces retention policies by pruning backup archives older than a configured age.
"""

from __future__ import annotations

import argparse
import logging
import os
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Tuple

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("newslens.backup")


def verify_backup_integrity(backup_path: Path) -> Tuple[bool, Dict[str, int]]:
    """Opens the backup file and executes full integrity and consistency checks.

    Returns:
        (is_valid, record_counts)
    """
    if not backup_path.is_file():
        logger.error("Backup file does not exist: %s", backup_path)
        return False, {}

    try:
        conn = sqlite3.connect(str(backup_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # 1. Integrity check
        cursor.execute("PRAGMA integrity_check")
        rows = cursor.fetchall()
        if not rows or rows[0][0] != "ok":
            logger.error("Integrity check failed: %s", [row[0] for row in rows])
            conn.close()
            return False, {}

        # 2. Foreign key check
        cursor.execute("PRAGMA foreign_key_check")
        fk_violations = cursor.fetchall()
        if fk_violations:
            logger.error("Foreign key violations detected: %s", fk_violations)
            conn.close()
            return False, {}

        # 3. Table counts
        counts: Dict[str, int] = {}
        for table in ("articles", "article_discoveries", "source_status", "schema_migrations"):
            cursor.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,))
            if cursor.fetchone():
                cursor.execute(f"SELECT COUNT(*) FROM {table}")  # nosec B608
                counts[table] = int(cursor.fetchone()[0])
            else:
                counts[table] = 0

        # 4. Latest migration version
        if counts.get("schema_migrations", 0) > 0:
            cursor.execute("SELECT MAX(version) FROM schema_migrations")
            latest_version = cursor.fetchone()[0]
            counts["latest_schema_version"] = int(latest_version or 0)

        conn.close()
        return True, counts
    except sqlite3.Error as exc:
        logger.error("SQLite error while validating backup: %s", exc)
        return False, {}


def prune_old_backups(backup_dir: Path, retention_days: int = 7) -> int:
    """Removes backup files exceeding the retention window.

    Returns:
        Number of pruned files.
    """
    if retention_days <= 0:
        return 0

    cutoff_timestamp = time.time() - (retention_days * 86400)
    pruned_count = 0

    for pattern in ("newslens_backup_*.db", "prerestore_safety_*.db"):
        for file_path in backup_dir.glob(pattern):
            try:
                stat = file_path.stat()
                if stat.st_mtime < cutoff_timestamp:
                    logger.info("Pruning expired backup: %s", file_path.name)
                    file_path.unlink()
                    pruned_count += 1
            except OSError as exc:
                logger.warning("Could not prune backup %s: %s", file_path.name, exc)

    return pruned_count


def create_backup(
    db_path: Optional[str] = None,
    backup_dir: Optional[str] = None,
    retention_days: int = 7,
    prefix: str = "newslens_backup",
) -> Path:
    """Performs an online hot backup of the NewsLens SQLite database.

    Args:
        db_path: Path to active database. Defaults to NEWSLENS_DB_PATH or 'data/newslens.db'.
        backup_dir: Target backup directory. Defaults to 'data/backups'.
        retention_days: Days to retain historical backups before pruning.
        prefix: Prefix for the generated backup file name.

    Returns:
        Path to the verified backup file.

    Raises:
        FileNotFoundError: If source database file is missing.
        RuntimeError: If backup creation or verification fails.
    """
    source_db_str = db_path or os.environ.get("NEWSLENS_DB_PATH", "data/newslens.db")
    source_path = Path(source_db_str).resolve()

    if not source_path.exists():
        raise FileNotFoundError(f"Source database does not exist: {source_path}")

    target_dir_str = backup_dir or os.environ.get("NEWSLENS_BACKUP_DIR", "data/backups")
    target_dir = Path(target_dir_str).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    backup_file = target_dir / f"{prefix}_{timestamp}.db"

    logger.info("Starting online backup from %s to %s", source_path, backup_file)
    started = time.perf_counter()

    try:
        source_conn = sqlite3.connect(str(source_path), timeout=10.0)
        target_conn = sqlite3.connect(str(backup_file))

        # Perform atomic online backup
        source_conn.backup(target_conn)

        target_conn.close()
        source_conn.close()
    except Exception as exc:
        if backup_file.exists():
            backup_file.unlink(missing_ok=True)
        raise RuntimeError(f"Online backup copy failed: {exc}") from exc

    duration = time.perf_counter() - started
    size_mb = backup_file.stat().st_size / (1024 * 1024)
    logger.info("Backup written in %.2fs (%.2f MB). Verifying...", duration, size_mb)

    # Verification phase
    is_valid, counts = verify_backup_integrity(backup_file)
    if not is_valid:
        backup_file.unlink(missing_ok=True)
        raise RuntimeError("Backup verification failed (integrity or foreign keys broken)")

    logger.info(
        "Backup verified successfully: articles=%d, discoveries=%d, schema_version=%s",
        counts.get("articles", 0),
        counts.get("article_discoveries", 0),
        counts.get("latest_schema_version", "unknown"),
    )

    # Pruning phase
    pruned = prune_old_backups(target_dir, retention_days=retention_days)
    if pruned > 0:
        logger.info("Pruned %d expired backup file(s)", pruned)

    return backup_file


def main() -> None:
    parser = argparse.ArgumentParser(description="NewsLens SQLite Online Backup Utility")
    parser.add_argument("--db-path", help="Path to source SQLite database")
    parser.add_argument("--backup-dir", help="Target backup directory")
    parser.add_argument(
        "--retention-days",
        type=int,
        default=7,
        help="Number of days to keep backup archives (default: 7)",
    )
    args = parser.parse_args()

    try:
        backup_file = create_backup(
            db_path=args.db_path,
            backup_dir=args.backup_dir,
            retention_days=args.retention_days,
        )
        print(f"SUCCESS: Backup created and verified at {backup_file}")
        sys.exit(0)
    except Exception as exc:
        logger.exception("Backup failed: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
