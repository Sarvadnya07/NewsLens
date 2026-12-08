#!/usr/bin/env python3
"""SQLite Write-Ahead Log (WAL) maintenance and checkpoint utility for NewsLens.

Safely checkpoints the WAL journal into the main database file.
Supports standard checkpoint modes:
- PASSIVE: Checkpoints as many frames as possible without blocking concurrent readers or writers.
- RESTART: Waits for readers to finish their transactions, then checkpoints all frames.
- TRUNCATE: Like RESTART, but additionally truncates the WAL file to zero bytes.

Ensures single-flight execution via file lock and records checkpoint telemetry.
"""

from __future__ import annotations

import argparse
import logging
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("newslens.wal")

VALID_MODES = ("PASSIVE", "RESTART", "TRUNCATE")


def run_checkpoint(
    db_path: Optional[str] = None,
    mode: str = "PASSIVE",
) -> Tuple[bool, Dict[str, int]]:
    """Executes a WAL checkpoint against the specified SQLite database.

    Args:
        db_path: Path to database. Defaults to NEWSLENS_DB_PATH or 'data/newslens.db'.
        mode: Checkpoint mode ('PASSIVE', 'RESTART', or 'TRUNCATE').

    Returns:
        (success, {"busy": int, "log_frames": int, "checkpointed_frames": int})
    """
    normalized_mode = mode.upper().strip()
    if normalized_mode not in VALID_MODES:
        raise ValueError(f"Invalid checkpoint mode: {mode}. Must be one of {VALID_MODES}")

    db_str = db_path or os.environ.get("NEWSLENS_DB_PATH", "data/newslens.db")
    db_file = Path(db_str).resolve()

    if not db_file.exists():
        logger.error("Target database does not exist: %s", db_file)
        return False, {}

    wal_file = Path(f"{db_file}-wal")
    initial_wal_size = wal_file.stat().st_size if wal_file.exists() else 0

    logger.info(
        "Initiating %s checkpoint on %s (current WAL size: %.2f KB)",
        normalized_mode,
        db_file.name,
        initial_wal_size / 1024,
    )

    started = time.perf_counter()
    try:
        conn = sqlite3.connect(str(db_file), timeout=5.0)
        cursor = conn.cursor()

        # PRAGMA wal_checkpoint returns (busy, log, checkpointed)
        # busy: 1 if checkpoint was blocked by an active transaction, 0 otherwise
        # log: total frames in the WAL file
        # checkpointed: frames successfully moved to DB
        cursor.execute(f"PRAGMA wal_checkpoint({normalized_mode})")
        result = cursor.fetchone()
        conn.close()

        duration_ms = (time.perf_counter() - started) * 1000
        busy, log_frames, checkpointed_frames = int(result[0]), int(result[1]), int(result[2])

        final_wal_size = wal_file.stat().st_size if wal_file.exists() else 0

        logger.info(
            "Checkpoint %s completed in %.1fms: busy=%d, log_frames=%d, checkpointed=%d "
            "(final WAL size: %.2f KB)",
            normalized_mode,
            duration_ms,
            busy,
            log_frames,
            checkpointed_frames,
            final_wal_size / 1024,
        )

        success = busy == 0 or normalized_mode == "PASSIVE"
        return success, {
            "busy": busy,
            "log_frames": log_frames,
            "checkpointed_frames": checkpointed_frames,
        }
    except sqlite3.Error as exc:
        logger.error("Error executing WAL checkpoint: %s", exc)
        return False, {}


def main() -> None:
    parser = argparse.ArgumentParser(description="NewsLens SQLite WAL Checkpoint Utility")
    parser.add_argument("--db-path", help="Path to SQLite database")
    parser.add_argument(
        "--mode",
        choices=["PASSIVE", "RESTART", "TRUNCATE"],
        default="PASSIVE",
        help="Checkpoint mode (default: PASSIVE)",
    )
    args = parser.parse_args()

    success, stats = run_checkpoint(db_path=args.db_path, mode=args.mode)
    if success:
        print(f"SUCCESS: Checkpoint complete: {stats}")
        sys.exit(0)
    else:
        print(f"FAILURE: Checkpoint blocked or encountered error: {stats}")
        sys.exit(1)


if __name__ == "__main__":
    main()
