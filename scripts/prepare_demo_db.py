#!/usr/bin/env python3
"""Initializes the SQLite demo database on ephemeral hosts (e.g., Render Free).

If NEWSLENS_DB_PATH does not exist and deploy/demo_snapshot.db is present,
copies the preloaded snapshot to NEWSLENS_DB_PATH and ensures migrations are applied.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.storage.database import DatabaseManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("newslens.demo_init")

DEFAULT_SNAPSHOT = REPO_ROOT / "deploy" / "demo_snapshot.db"


def prepare_demo_database(
    target_db: str | None = None,
    snapshot_path: Path = DEFAULT_SNAPSHOT,
) -> Path:
    """Copies the demo snapshot if target_db does not exist, then verifies migrations."""
    db_path = Path(target_db or os.environ.get("NEWSLENS_DB_PATH", "data/newslens.db"))
    db_path.parent.mkdir(parents=True, exist_ok=True)

    if not db_path.exists() and snapshot_path.is_file():
        shutil.copy2(snapshot_path, db_path)
        logger.info("Seeded demo database from %s -> %s", snapshot_path, db_path)

    db = DatabaseManager(db_path=str(db_path))
    count = db.get_article_count()
    logger.info("Demo database ready at %s (%d articles).", db_path, count)
    return db_path


if __name__ == "__main__":
    prepare_demo_database()
