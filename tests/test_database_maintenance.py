"""Tests for consistent SQLite database backup and restore operations."""

import sqlite3

from scripts.database_maintenance import backup_database, restore_database, verify_database


def _create_database(path, value: str) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute("CREATE TABLE sample (value TEXT NOT NULL)")
        connection.execute("INSERT INTO sample (value) VALUES (?)", (value,))
        connection.commit()
    finally:
        connection.close()


def _read_value(path) -> str:
    connection = sqlite3.connect(path)
    try:
        return str(connection.execute("SELECT value FROM sample").fetchone()[0])
    finally:
        connection.close()


def test_backup_is_a_verified_snapshot(tmp_path):
    source = tmp_path / "live.sqlite3"
    backup = tmp_path / "backups" / "snapshot.sqlite3"
    _create_database(source, "committed source row")

    created = backup_database(source, backup)

    assert created == backup
    assert verify_database(backup) == "ok"
    assert _read_value(backup) == "committed source row"


def test_restore_retains_pre_restore_safety_copy(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    target = tmp_path / "live.sqlite3"
    _create_database(source, "restored value")
    _create_database(target, "previous live value")
    backup_database(source, backup)

    safety_copy = restore_database(backup, target, overwrite=True)

    assert safety_copy is not None
    assert safety_copy.is_file()
    assert _read_value(safety_copy) == "previous live value"
    assert _read_value(target) == "restored value"
    assert verify_database(target) == "ok"


def test_backup_rejects_overwriting_without_explicit_flag(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    _create_database(source, "value")
    backup_database(source, backup)

    try:
        backup_database(source, backup)
    except FileExistsError:
        pass
    else:
        raise AssertionError("Existing backup should not be overwritten implicitly")
