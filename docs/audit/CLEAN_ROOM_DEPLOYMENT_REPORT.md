# NewsLens 2.0 — Clean-Room Deployment Simulation Report

**Simulation Date:** 2026-12-08  
**Target:** Clean temporary SQLite database (`nl_cleanroom_d5412fdd/clean.db`), production `uvicorn` on `127.0.0.1:8011` (`APP_ENV=production`, `APP_DEBUG=false`, `REQUIRE_ADMIN_AUTH_FOR_INGESTION=true`)

## Executed Steps & Observed Outcomes

| Step | Action | Observed Result |
| :--- | :--- | :--- |
| 1 | Clean DB initialization (`python scripts/migrate.py`) | Applied migrations `001`–`006`; `SUCCESS: Database migration check and execution completed cleanly.` |
| 2 | Production `uvicorn` startup & readiness probe | `/api/v1/health/ready` returned `ready=true`, `database=connected`, `ml_model=loaded`, `fact_checks=8`. |
| 3 | Live smoke suite (`python scripts/smoke_test.py --base-url http://127.0.0.1:8011`) | All 6 endpoints (`/health`, `/health/ready`, `/dashboard/summary`, `/articles`, `/ingestion/status`, `/methodology`) returned HTTP 200 and passed secret leakage scan. |
| 4 | Unauthenticated ingestion rejection | `POST /api/v1/ingestion/refresh` without `X-Admin-Key` returned HTTP `401`. |
| 5 | Article creation, ML screening, & Evidence search | Created `manual_8611cd408db4983f`; `/analysis` succeeded; `/evidence/search` returned `5` matches. |
| 6 | Service restart persistence | Killed and restarted `uvicorn`; `GET /api/v1/articles/manual_8611cd408db4983f` returned persisted title. |
| 7 | Online backup & restore | `backup_db.py` verified snapshot (`articles=1, schema_version=6`); deleted DB; `restore_db.py` restored and verified `schema_version=6`. |

**Limitations:** This simulation validated the backend, database, ML artifacts, and API locally on Windows; Docker Compose container build/startup and live public hosting were not executed in this environment.
