"""Safe SQLite backup, verification, and restore utilities for NewsLens.

The SQLite backup API produces a consistent snapshot that includes committed
WAL data. Restore must be run while the API process is stopped.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional



DEFAULT_DATABASE = Path(os.environ.get("NEWSLENS_DB_PATH", "data/newslens.db"))


def _connect_read_only(path: Path) -> sqlite3.Connection:
    """Open an existing database without creating or mutating it."""
    if not path.is_file():
        raise FileNotFoundError(f"SQLite database does not exist: {path}")
    uri = f"file:{path.resolve().as_posix()}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=10.0)


def verify_database(path: Path) -> str:
    """Run SQLite's full integrity check and return the result."""
    connection = _connect_read_only(path)
    try:
        result = connection.execute("PRAGMA integrity_check").fetchone()
        message = str(result[0]) if result else "integrity_check returned no result"
        if message.lower() != "ok":
            raise sqlite3.DatabaseError(f"SQLite integrity check failed: {message}")
        return message
    finally:
        connection.close()


def backup_database(source: Path, destination: Path, *, overwrite: bool = False) -> Path:
    """Create an atomic, consistent snapshot of an active SQLite database."""
    source = source.resolve()
    destination = destination.resolve()
    if source == destination:
        raise ValueError("Backup destination must differ from the live database path.")
    if destination.exists() and not overwrite:
        raise FileExistsError(f"Backup already exists: {destination}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        source_connection = _connect_read_only(source)
        destination_connection = sqlite3.connect(str(temporary), timeout=10.0)
        try:
            source_connection.backup(destination_connection)
            result = destination_connection.execute("PRAGMA integrity_check").fetchone()
            if not result or str(result[0]).lower() != "ok":
                raise sqlite3.DatabaseError("Created backup did not pass integrity_check.")
            destination_connection.commit()
        finally:
            destination_connection.close()
            source_connection.close()

        os.replace(temporary, destination)
        return destination
    finally:
        if temporary.exists():
            temporary.unlink()


def restore_database(backup: Path, target: Path, *, overwrite: bool = False) -> Optional[Path]:
    """Restore a verified snapshot, retaining a verified pre-restore safety copy.

    The application must be stopped first so there are no active SQLite handles
    or WAL writers while the target and its sidecar files are replaced.
    """
    backup = backup.resolve()
    target = target.resolve()
    if backup == target:
        raise ValueError("Restore source and target must be different files.")
    verify_database(backup)

    if target.exists() and not overwrite:
        raise FileExistsError(f"Restore target already exists: {target}")

    target.parent.mkdir(parents=True, exist_ok=True)
    safety_copy: Optional[Path] = None
    if target.exists():
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safety_copy = target.with_name(f"{target.name}.pre-restore-{timestamp}.sqlite3")
        backup_database(target, safety_copy)

    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".restore.tmp", dir=target.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        source_connection = _connect_read_only(backup)
        destination_connection = sqlite3.connect(str(temporary), timeout=10.0)
        try:
            source_connection.backup(destination_connection)
            result = destination_connection.execute("PRAGMA integrity_check").fetchone()
            if not result or str(result[0]).lower() != "ok":
                raise sqlite3.DatabaseError("Restored database did not pass integrity_check.")
            destination_connection.commit()
        finally:
            destination_connection.close()
            source_connection.close()

        # The app must be stopped: remove sidecars belonging to the old target
        # before atomically replacing the database file.
        Path(f"{target}-wal").unlink(missing_ok=True)
        Path(f"{target}-shm").unlink(missing_ok=True)
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()

    verify_database(target)
    return safety_copy


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    backup = commands.add_parser("backup", help="create a consistent database backup")
    backup.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_DATABASE,
        help=f"live SQLite file (default: {DEFAULT_DATABASE})",
    )
    backup.add_argument("--output", type=Path, help="backup file path")
    backup.add_argument("--overwrite", action="store_true", help="replace an existing backup")

    verify = commands.add_parser("verify", help="run SQLite integrity_check")
    verify.add_argument("--input", type=Path, required=True)

    restore = commands.add_parser("restore", help="restore a verified backup")
    restore.add_argument("--input", type=Path, required=True)
    restore.add_argument(
        "--target",
        type=Path,
        default=DEFAULT_DATABASE,
        help=f"target SQLite file (default: {DEFAULT_DATABASE})",
    )
    restore.add_argument("--overwrite", action="store_true", help="replace an existing database")

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "backup":
        output = args.output or Path("backups") / (
            f"newslens-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.sqlite3"
        )
        result = backup_database(args.source, output, overwrite=args.overwrite)
        print(f"Backup created and verified: {result}")
        return 0

    if args.command == "verify":
        print(f"Database integrity check passed: {args.input}")
        verify_database(args.input)
        return 0

    safety_copy = restore_database(
        args.input,
        args.target,
        overwrite=args.overwrite,
    )
    print(f"Database restored and verified: {args.target}")
    if safety_copy:
        print(f"Pre-restore safety copy retained: {safety_copy}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
