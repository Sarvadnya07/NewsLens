# NewsLens 2.0 — Database Recovery Validation

**Validation Date:** 2026-12-08

## 1. Local Clean-Room Recovery Evidence
- **Backup (`scripts/backup_db.py`):** Executed against a live clean-room SQLite WAL database (`nl_cleanroom_d5412fdd/clean.db`). Completed in `0.01s` (`0.19 MB`) and passed `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, and `schema_version=6` verification.
- **Restore (`scripts/restore_db.py`):** Executed after deleting `clean.db`. Restored and verified `articles=1, discoveries=1, schema_version=6`.
- **Restart Persistence:** Stopped and restarted `uvicorn`; previously created article (`manual_8611cd408db4983f`) remained readable via `GET /api/v1/articles/manual_8611cd408db4983f`.

## 2. Live Deployed Database Status
- **BLOCKED / UNVERIFIED:** No public production database or hosting volume was accessible in this session. Recovery time and volume persistence on the live host remain unverified.
