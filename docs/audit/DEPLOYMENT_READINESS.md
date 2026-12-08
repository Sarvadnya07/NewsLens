# NewsLens 2.0 — Deployment Readiness

**Assessment Date:** 2026-12-07

---

## 1. Deployment Artifacts Present

- **Backend Container:** `Dockerfile` (Python 3.12)
- **Frontend & Proxy Container:** `frontend/Dockerfile`, `frontend/Caddyfile`, `Caddyfile`
- **Orchestration:** `compose.yaml`, `Makefile`
- **Runtime Toolchain Pins:** `.python-version` (`3.12`), `.nvmrc` (`20`), `requirements-lock.txt`, `frontend/pnpm-lock.yaml`
- **Environment Templates:** `.env.example`, `.env.production.example`
- **Operational Scripts:** `scripts/migrate.py`, `scripts/backup_db.py`, `scripts/restore_db.py`, `scripts/wal_checkpoint.py`, `scripts/rebuild_fts.py`, `scripts/smoke_test.py`

---

## 2. Production Configuration Checklist

Before starting the backend with `APP_ENV=production`:
1. Set `APP_ENV=production` and `APP_DEBUG=false`.
2. Set `ADMIN_API_KEY` (or `ADMIN_API_KEY_FILE`) to a high-entropy secret of at least 16 characters.
3. Set `REQUIRE_ADMIN_AUTH_FOR_INGESTION=true`, `REQUIRE_ADMIN_AUTH_IN_DEV=true`, `ALLOW_UNAUTHENTICATED_ADMIN_IN_DEV=false`.
4. Restrict `CORS_ORIGINS` to explicit HTTPS origins (no `*` wildcard).
5. Ensure `models/manifest.json`, `models/classifier.joblib`, and `models/tfidf_vectorizer.joblib` are present and unmodified.
6. Run `python scripts/migrate.py` and verify `/api/v1/health/ready` returns `200`.

---

## 3. Rollback & Recovery Procedures

- **Database Backup:** `python scripts/backup_db.py` (creates consistent online SQLite backup).
- **Database Restore:** `python scripts/restore_db.py <backup_file>`
- **FTS5 Index Recovery:** `python scripts/rebuild_fts.py` (atomic repopulation from canonical tables).
- **Application Rollback:** Revert to the previous container image tag / Git commit (`git checkout <previous-tag>`) and restore the pre-deployment SQLite snapshot if a schema migration must be rolled back.
