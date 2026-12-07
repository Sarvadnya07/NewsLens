# NewsLens 2.0 — Database Recovery

**Verified Date:** 2026-12-08

## 1. Online Backup (`scripts/backup_db.py`)
- Uses `sqlite3.Connection.backup()` for consistent hot snapshots without blocking active WAL readers.
- Automatically runs `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, table count reconciliation, and `schema_migrations` version verification.
- Verified in clean-room simulation: `Backup verified successfully: articles=1, discoveries=1, schema_version=6`.

## 2. Database Restore (`scripts/restore_db.py`)
- Validates the archive before touching the live DB, stages to a temporary file, swaps atomically, and runs post-restore integrity checks.
- Verified in clean-room simulation after deleting the active DB: `Restoration complete and verified: articles=1, discoveries=1, schema_version=6`.

## 3. FTS5 Index Rebuild (`scripts/rebuild_fts.py`)
- Atomic `DELETE` + `INSERT ... SELECT` repopulation from canonical `articles` and `fact_check_claims` tables followed by `'optimize'`.
