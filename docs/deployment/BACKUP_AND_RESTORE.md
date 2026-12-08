# NewsLens 2.0 — Backup and Restore Procedures

## 1. Online SQLite Backup
`scripts/backup_db.py` uses Python's `sqlite3.Connection.backup()` online backup API so backups succeed safely while the WAL-mode database is serving reads and writes, and immediately runs `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, and schema version verification.

```bash
python scripts/backup_db.py --db-path data/newslens.db --backup-dir data/backups --retention-days 7
```

## 2. Database Restore
Stop the backend writer (`docker compose stop api`), then run:

```bash
python scripts/restore_db.py --target-db data/newslens.db data/backups/<backup_file>.db
```

`scripts/restore_db.py` validates the backup archive before copying it to a temporary staging file, creates a safety snapshot of the existing target (unless `--no-safety-snapshot` is passed), atomically replaces the target database, and runs post-restore integrity checks.

## 3. FTS5 Index Recovery
If FTS5 virtual tables become desynchronized from canonical tables:
```bash
python scripts/rebuild_fts.py --check-only
python scripts/rebuild_fts.py
```
