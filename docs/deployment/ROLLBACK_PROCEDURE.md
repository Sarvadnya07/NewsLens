# NewsLens 2.0 — Rollback Procedure

## 1. Trigger Conditions
Initiate rollback if post-deployment smoke tests (`scripts/smoke_test.py`), `/api/v1/health/ready`, or error-rate monitoring fail after a release.

## 2. Application & Database Rollback Steps
1. **Stop incoming writes / backend container:**
   ```bash
   docker compose stop api
   ```
2. **Restore pre-deployment database snapshot (if schema/data changed):**
   ```bash
   python scripts/restore_db.py --target-db /app/data/newslens.db /app/data/backups/<pre_release_backup>.db
   ```
3. **Revert application code/image to previous verified release tag:**
   ```bash
   git checkout <previous-verified-tag>
   docker compose up -d --build
   ```
4. **Verify post-rollback health:**
   ```bash
   python scripts/smoke_test.py --base-url http://localhost
   ```
