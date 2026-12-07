# NewsLens 2.0 — Pre-Deployment Release Gate (Vercel + Render)

**Gate Date:** 2026-12-08  
**Branch:** `release/newslens-2.0-remediation`  
**Recommendation:** **GO** *(Approved for authorized push to GitHub and Vercel Hobby + Render Free deployment, followed by post-deploy live URL verification)*

---

## 1. Investigation of Previously Failed Commands

| Original Command | Root Cause of Failure | Resolution & Evidence |
| :--- | :--- | :--- |
| `Create compacted demo SQLite snapshot` | PowerShell 5.1 rejected `&&` (`The token '&&' is not a valid statement separator in this version`). | Replaced `&&` with `;`; `deploy/demo_snapshot.db` was created cleanly (`5,963,776` bytes). |
| `Verify demo DB init, CORS parsing, and contract tests` | `pydantic_settings`'s `EnvSettingsSource.prepare_field_value()` invokes `json.loads()` on `List[str]` before `field_validator(..., mode="before")`, raising `SettingsError` on comma-separated `CORS_ORIGINS`. | Annotated `CORS_ORIGINS: Annotated[List[str], NoDecode]` in `src/config.py`. Re-tested comma-separated parsing (`CORS_COMMA_OK`) and `28 passed` in `test_api_contract.py` + `test_model_integrity.py`. |

---

## 2. Demo Snapshot Audit (`deploy/demo_snapshot.db`)

During independent inspection of `deploy/demo_snapshot.db`, **5 leftover `origin='manual'` test rows** (e.g., `post-restart-head-check`, `Automated Unit Test Headline for Verification`) were discovered and scrubbed (`DELETE` + `VACUUM` + `rebuild_fts_indexes()` + `PRAGMA journal_mode=DELETE`).

| Check | Result | Observed Evidence |
| :--- | :--- | :--- |
| SQLite `PRAGMA integrity_check` | **PASS** | `[('ok',)]` |
| SQLite `PRAGMA foreign_key_check` | **PASS** | `[]` (0 violations) |
| Journal mode / WAL sidecar independence | **PASS** | `journal_mode: delete` (single self-contained file) |
| Schema migrations (`schema_migrations`) | **PASS** | Versions `1` through `6` present |
| Article & fact-check counts | **PASS** | `2,514` `rss` articles (`0` `manual` test rows), `8` `fact_check_claims` |
| FTS5 bidirectional integrity (`check_fts_integrity`) | **PASS** | `articles_fts=2514` (`0` missing, `0` orphaned); `fact_checks_fts=8` (`0` missing, `0` orphaned); `all_healthy=True` |
| Secret pattern scan (`ADMIN_API_KEY`, `Bearer`, `api_key=`) | **PASS** | `0` hits |

---

## 3. Deployment Configuration Verification

| Check | Result | Observed Evidence |
| :--- | :--- | :--- |
| `frontend/vercel.json` SPA routing & build settings | **PASS** | `framework: vite`, `installCommand: pnpm install --frozen-lockfile`, `buildCommand: pnpm run build`, `outputDirectory: dist`, SPA rewrite `/(.*) -> /index.html`. Root `vercel.json` preserved untouched. |
| `frontend/src/services/api.ts` URL & timeout | **PASS** | `resolveApiBaseUrl()` appends `/api/v1` if omitted; `timeout: 45000` handles Render Free cold starts. |
| `render.yaml` & `scripts/prepare_demo_db.py` | **PASS** | `plan: free`, `APP_ENV=production`, `APP_DEBUG=false`, `NEWSLENS_DB_PATH=/tmp/newslens.db`, `healthCheckPath: /api/v1/health`, all live ingestion providers disabled (`false`), `ADMIN_API_KEY` & `CORS_ORIGINS` `sync: false`. |
| `src/config.py` CORS parsing | **PASS** | Accepts JSON arrays and comma-separated origin lists via `NoDecode`; strips trailing slashes. |
| Frontend bundle secret isolation | **PASS** | `0` occurrences of `ADMIN_API_KEY` in `frontend/dist/assets/*.js`. |
| `pnpm install --frozen-lockfile` | **NOT TESTED** | Local `node_modules` already populated; `pnpm run lint`, `pnpm run build`, and `pnpm run test` all executed cleanly. |

---

## 4. Clean-Room Render Production Simulation & Frontend Verification

Executed against a fresh temp database seeded by `scripts/prepare_demo_db.py` and started with `uvicorn backend.main:app --host 127.0.0.1 --port 8012 --timeout-graceful-shutdown 15` (`APP_ENV=production`, `APP_DEBUG=false`, `CORS_ORIGINS=https://newslens-demo.vercel.app`, `REQUIRE_ADMIN_AUTH_FOR_INGESTION=true`, all providers `false`):

| Check | Result | Observed Evidence |
| :--- | :--- | :--- |
| Demo DB initialization (`scripts/prepare_demo_db.py`) | **PASS** | Seeded `2,514` articles cleanly. |
| `/api/v1/health` & `/api/v1/health/ready` | **PASS** | `200 OK`; `ready=True`, `database=connected`, `ml_model=loaded`, `fact_checks_indexed=8`. |
| CORS preflight (`OPTIONS /api/v1/articles`) | **PASS** | `Access-Control-Allow-Origin: https://newslens-demo.vercel.app`. |
| Article listing (`GET /api/v1/articles`) | **PASS** | `200 OK`, `total_items: 2514`. |
| FTS5 search & health (`search_mode=fts`, `/search/health`) | **PASS** | `1,759` matches for `India`, `all_healthy: True`. |
| ML inference (`POST /api/v1/analysis`) | **PASS** | `200 OK`, `label: Higher-veracity linguistic pattern`. |
| Evidence retrieval (`POST /api/v1/evidence/search`) | **PASS** | `200 OK`, `5` matches returned. |
| Admin route protection (`POST /ingestion/refresh`, `/integrations/gdelt/test`) | **PASS** | Both returned HTTP `401` without `X-Admin-Key`. |
| Restart verification | **PASS** | Killed and restarted `uvicorn`; `total_items: 2514`. |
| Frontend `pnpm run lint` (`oxlint`) | **PASS** | `0` warnings, `0` errors (41 files). |
| Frontend `pnpm run build` (`tsc -b && vite build`) | **PASS** | Built cleanly in `574 ms`. |
| Frontend `pnpm run test` (`vitest run`) | **PASS** | `28 passed` (9 test files). |
| Live Vercel + Render public URLs & cold-start wake | **BLOCKED** | Not yet pushed/deployed to Render or Vercel (awaiting user authorization). |

---

## 5. Final Recommendation

**GO** — All local pre-deployment checks, snapshot integrity audits, configuration checks, clean-room production simulation, and frontend build/tests passed. You may safely authorize pushing to GitHub and deploying the Render Free backend and Vercel Hobby frontend, then verify `/api/v1/health/ready` and end-to-end UI workflows on the live public URLs.
