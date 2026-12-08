# NewsLens 2.0 — Database Recovery Audit

**Audit Date:** 2026-12-08

## Verified Capabilities
- **Schema & Migrations:** 6 atomic migrations (`001`–`006`) tracked in `schema_migrations`, including FTS5 virtual tables and 6 sync triggers.
- **Online Backup (`scripts/backup_db.py`):** Uses `sqlite3.Connection.backup()` with automatic `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, and `schema_migrations` validation. Verified in clean-room simulation (`0.01s`, `0.19 MB`, `articles=1, schema_version=6`).
- **Restore (`scripts/restore_db.py`):** Pre-validates backup archive, stages atomically, and runs post-restore integrity checks. Verified in clean-room simulation after deleting the active DB.
- **FTS5 Recovery (`scripts/rebuild_fts.py`):** Atomic transactional repopulation from canonical tables + `'optimize'`.

## Limitations
- Single-writer SQLite WAL architecture requires local persistent disk/volume (`newslens_data` in `compose.yaml`); incompatible with ephemeral serverless filesystems.
