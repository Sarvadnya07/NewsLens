# NewsLens 2.0 — Project Handover

## 1. Architecture & Technology Stack
- **Frontend:** React 19, TypeScript (`~7.0.2`), Vite (`^8.3.5`), Tailwind CSS (`^4.3.3`), TanStack Query, Axios, Cytoscape, Recharts (`frontend/`).
- **Backend:** Python `3.12` (`.python-version`), FastAPI, Pydantic v2, Uvicorn (`backend/`).
- **Domain Engine:** Ingestion orchestrator + SSRF-pinned HTTP transport (`src/ingestion/`), SQLite WAL + FTS5 (`src/storage/`, `src/search/`), deterministic graph deduplication (`src/processing/deduplication.py`), SHA-256-verified TF-IDF + Logistic Regression screening (`src/ml/predict.py`, `models/manifest.json`), BM25Plus + FTS5 fact-check retrieval (`src/retrieval/`, `src/search/fact_check_search.py`).

## 2. Running Locally
```bash
# Backend
python -m pip install -r requirements.txt
python scripts/migrate.py
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000

# Frontend
cd frontend
pnpm install --frozen-lockfile
pnpm run dev
```

## 3. Deploying & Configuring Secrets
1. Copy `.env.production.example` to `.env` and set `APP_ENV=production`, `APP_DEBUG=false`, a >= 16-char `ADMIN_API_KEY` (or `ADMIN_API_KEY_FILE`), `REQUIRE_ADMIN_AUTH_FOR_INGESTION=true`, `SERVER_NAME`, and explicit `CORS_ORIGINS`.
2. Deploy single-instance containers on a persistent-disk host: `docker compose up -d --build` (see `docs/deployment/PRODUCTION_GO_LIVE_REPORT.md` for full go-live steps and free-tier hosting constraints).
3. Verify: `python scripts/smoke_test.py --base-url https://<your-domain>`.

## 4. Database Management, Backup, Restore & Rollback
- **Migrate:** `python scripts/migrate.py`
- **Backup:** `python scripts/backup_db.py --db-path data/newslens.db --backup-dir data/backups`
- **Restore:** Stop `api`, run `python scripts/restore_db.py --target-db data/newslens.db <backup_file>`
- **FTS5 Integrity/Rebuild:** `python scripts/rebuild_fts.py --check-only` / `python scripts/rebuild_fts.py`
- **Rollback:** `docker compose stop api`, restore pre-release backup, `git checkout <previous-tag>`, `docker compose up -d --build`.

## 5. Ingestion & Diagnostics
- **Endpoints:** `GET /api/v1/health`, `GET /api/v1/health/ready`, `GET /api/v1/ingestion/status`, `GET /api/v1/articles/search/health`.
- **Admin Endpoints (require `X-Admin-Key` in production):** `POST /api/v1/ingestion/refresh`, `POST /api/v1/integrations/{provider_id}/test`, `POST /api/v1/integrations/{provider_id}/refresh`.
- **Incident Runbook:** See `docs/operations/INCIDENT_RESPONSE_RUNBOOK.md`.
