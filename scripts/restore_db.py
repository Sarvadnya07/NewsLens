#!/usr/bin/env python3
"""SQLite database restoration and verification tool for NewsLens India.

Ensures safe restoration of NewsLens databases:
1. Validates source backup file integrity before modifying the active system.
2. Creates an emergency pre-restore snapshot of the target database if it exists.
3. Restores through an intermediate temporary file to guarantee atomic replacement.
4. Removes orphaned -wal and -shm files to prevent stale WAL contamination.
5. Performs post-restore validation of integrity, foreign keys, and record counts.
"""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.backup_db import create_backup, verify_backup_integrity

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("newslens.restore")


def restore_database(
    backup_file: str,
    target_db_path: Optional[str] = None,
    create_safety_snapshot: bool = True,
) -> bool:
    """Restores a database from a verified backup archive.

    Args:
        backup_file: Path to verified backup file (.db).
        target_db_path: Destination database file path.
        create_safety_snapshot: Whether to back up current DB before replacing.

    Returns:
        True if restoration and post-verification succeed.
    """
    backup_path = Path(backup_file).resolve()
    if not backup_path.is_file():
        logger.error("Backup file not found: %s", backup_path)
        return False

    target_str = target_db_path or os.environ.get("NEWSLENS_DB_PATH", "data/newslens.db")
    target_path = Path(target_str).resolve()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Pre-restore validation of backup archive
    logger.info("Validating backup archive: %s", backup_path.name)
    is_valid, backup_counts = verify_backup_integrity(backup_path)
    if not is_valid:
        logger.error("Backup file failed integrity checks; aborting restore")
        return False

    # 2. Safety snapshot of existing target DB if present
    if target_path.exists() and create_safety_snapshot:
        logger.info("Creating safety snapshot of existing active database...")
        try:
            snapshot_file = create_backup(
                db_path=str(target_path),
                backup_dir=str(target_path.parent / "backups"),
                retention_days=14,
                prefix="prerestore_safety",
            )
            logger.info("Safety snapshot created at %s", snapshot_file.name)
        except Exception as exc:
            logger.warning("Could not create safety snapshot (continuing): %s", exc)

    # 3. Intermediate restore to temporary file
    temp_target = target_path.with_suffix(".restoring.tmp")
    if temp_target.exists():
        temp_target.unlink()

    logger.info("Copying backup archive to intermediate target: %s", temp_target.name)
    try:
        shutil.copy2(backup_path, temp_target)
    except OSError as exc:
        logger.error("Failed to copy backup archive: %s", exc)
        return False

    # Validate temporary restore copy
    temp_valid, temp_counts = verify_backup_integrity(temp_target)
    if not temp_valid or temp_counts.get("articles") != backup_counts.get("articles"):
        logger.error("Temporary restored copy failed consistency audit; aborting")
        temp_target.unlink(missing_ok=True)
        return False

    # 4. Atomic replacement of active database
    logger.info("Replacing active database at %s", target_path)

    # Clean up associated WAL/SHM files to avoid stale WAL replay
    wal_file = Path(f"{target_path}-wal")
    shm_file = Path(f"{target_path}-shm")
    try:
        if wal_file.exists():
            wal_file.unlink()
        if shm_file.exists():
            shm_file.unlink()
    except OSError as exc:
        logger.warning("Could not remove auxiliary WAL/SHM files: %s", exc)

    try:
        temp_target.replace(target_path)
    except OSError:
        # On Windows, replace can fail if target is locked; fall back to copy2
        try:
            shutil.copy2(temp_target, target_path)
            temp_target.unlink(missing_ok=True)
        except OSError as exc:
            logger.error("Failed to replace active database file: %s", exc)
            return False

    # 5. Post-restore verification of target database
    logger.info("Performing post-restore verification on active database...")
    post_valid, post_counts = verify_backup_integrity(target_path)
    if not post_valid:
        logger.error("Restored database failed final integrity check!")
        return False

    logger.info(
        "Restoration complete and verified: articles=%d, discoveries=%d, schema_version=%s",
        post_counts.get("articles", 0),
        post_counts.get("article_discoveries", 0),
        post_counts.get("latest_schema_version", "unknown"),
    )
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="NewsLens SQLite Database Restore Utility")
    parser.add_argument("backup_file", help="Path to verified backup .db file")
    parser.add_argument("--target-db", help="Destination path for restored database")
    parser.add_argument(
        "--no-safety-snapshot",
        action="store_true",
        help="Skip creating safety snapshot of existing database",
    )
    args = parser.parse_args()

    success = restore_database(
        backup_file=args.backup_file,
        target_db_path=args.target_db,
        create_safety_snapshot=not args.no_safety_snapshot,
    )
    if success:
        print(f"SUCCESS: Restored database from {args.backup_file}")
        sys.exit(0)
    else:
        print(f"FAILURE: Could not restore database from {args.backup_file}")
        sys.exit(1)


if __name__ == "__main__":
    main()
