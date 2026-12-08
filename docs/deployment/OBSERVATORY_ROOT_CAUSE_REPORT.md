# NewsLens 2.0 — Observatory Synchronization Failure: Root-Cause Report

**Investigation Date:** 2026-12-08  
**Remediation Branch:** `fix/observatory-sync-remediation` (from `origin/main` `763832f`)  
**Render Backend:** `https://newslens-api-w81u.onrender.com`  
**Vercel Project:** `news-lens` (`prj_r131inCoyEmkWKvCYBFp2TOHijeV`)  
**Vercel Domains:** `https://news-lens-sarvadnya07s-projects.vercel.app`, `https://news-lens-git-main-sarvadnya07s-projects.vercel.app`

---

## 1. Executive Summary

The **"Observatory Synchronization Failure"** on the deployed Vercel frontend is **not** caused by a broken SQLite database or a missing ML model on Render. Both `/api/v1/health` and `/api/v1/health/ready` on Render return **HTTP 200** with `database: "connected"`, `ml_model: "loaded"`, `fact_checks_indexed: 8`, and `retriever: "ready"` once the Render Free service wakes from spin-down.

Instead, the failure is caused by a chain of **deployment configuration, routing, CORS, and frontend error-handling defects**:

1. **Missing `VITE_API_BASE_URL` on Vercel (Category 1)** + **Relative `/api/v1` fallback (Category 13)** + **Root `vercel.json` FastAPI rewrite (Category 15):** The live Vercel bundle resolves `baseURL` to `"/api/v1"`, routing API calls back to the Vercel origin where root `vercel.json` invokes a broken FastAPI serverless target (`HTTP 500 FUNCTION_INVOCATION_FAILED`).
2. **Vercel Project Settings & Runtime Mismatch (Categories 2, 3, 4):** Vercel project `news-lens` is configured with `framework: "fastapi"`, `rootDirectory: null` (repo root instead of `frontend`), and `nodeVersion: "26.x"`, causing PR #8 deployment `2FHbeQAunrD7kCiM2neNcVxHf4GD` to fail at `buildStep` (`BUILD_UTILS_SPAWN_1`: `Command "cd frontend && pnpm install --frozen-lockfile" exited with 1`). Root `.nvmrc` also still specifies `20` instead of `24`.
3. **CORS Origin Mismatch on Render (Category 7):** Live `GET` and `OPTIONS` preflight requests to Render with `Origin: https://news-lens-sarvadnya07s-projects.vercel.app` receive no `Access-Control-Allow-Origin` header and `HTTP 400 Bad Request` on preflight.
4. **Render Free Cold Start (>60s) & Frontend Health/Error Defect (Categories 5, 17):** Initial cold-start request timed out at `60,323.9ms`. `AppLayout.tsx` uses `.catch(() => null)` on `newsApi.getHealth()`, swallowing errors instead of reporting degraded/offline/waking-up states, and `DashboardPage.tsx` displays a generic database/backend failure banner for any request failure.

---

## 2. Live Probe Evidence

### A. Render Backend (`https://newslens-api-w81u.onrender.com`)

- **Initial cold-start probe:** `GET /api/v1/health` -> `TimeoutError` at `60323.9ms`.
- **Warm probes (with `Origin: https://news-lens-sarvadnya07s-projects.vercel.app`):**

| Endpoint | HTTP Status | Duration | Content-Type | `Access-Control-Allow-Origin` | `X-Request-ID` | Summary Payload |
|---|---:|---:|---|---|---|---|
| `GET /api/v1/health` | `200` | `326.8ms` | `application/json` | `None` | `a606ce3b17104e9fbb1f83deb4e52d8b` | `{"success":true,"data":{"status":"healthy","service":"NewsLens India API"}}` |
| `GET /api/v1/health/ready` | `200` | `205.1ms` | `application/json` | `None` | `15a6216974b34875b1cbd6fdefa3b509` | `{"ready":true,"database":"connected","ml_model":"loaded","fact_checks_indexed":8,"retriever":"ready"}` |
| `GET /api/v1/articles?page=1&page_size=2` | `200` | `229.5ms` | `application/json` | `None` | `a215023b95534437a6c76e30396bd92f` | Valid JSON article list |
| `GET /api/v1/dashboard/summary` | `200` | `375.8ms` | `application/json` | `None` | `a7d15f18b6834efca25b325b51c15ec1` | `total_articles: 2514`, `active_sources_count: 15`, `fact_check_matches_count: 8` |
| `OPTIONS /api/v1/health/ready` | `400` | — | — | `None` | — | Rejected by Starlette `CORSMiddleware` |

### B. Vercel Frontend (`https://news-lens-sarvadnya07s-projects.vercel.app`)

- **Project metadata (`prj_r131inCoyEmkWKvCYBFp2TOHijeV`):** `framework: "fastapi"`, `nodeVersion: "26.x"`, `rootDirectory: null`, `ssoProtection: enabled (all_except_custom_domains)`.
- **Environment variables (`filter_project_envs`):** `VITE_API_BASE_URL` is **not configured**; only legacy backend variables (`APP_ENV`, `APP_DEBUG`, `NEWSLENS_DB_PATH`, etc.) exist.
- **Live JS bundle (`/assets/index-BEQyCGPI.js`):** Contains `resolveApiBaseUrl(undefined) -> "/api/v1"` and `has onrender.com: False`.
- **Same-origin API call (`GET /api/v1/health/ready` on Vercel):** Returns `HTTP 500 Internal Server Error` with `x-vercel-error: FUNCTION_INVOCATION_FAILED`.
- **Failed PR #8 deployment (`dpl_2FHbeQAunrD7kCiM2neNcVxHf4GD`):** `state: "ERROR"`, `errorCode: "BUILD_UTILS_SPAWN_1"`, `errorMessage: "Command \"cd frontend && pnpm install --frozen-lockfile\" exited with 1"`, `errorStep: "buildStep"`.

---

## 3. Ruled-Out Categories

- **6 (Render service unavailable):** Ruled out — `/api/v1/health` returns `200 OK`.
- **8 & 9 (Database init / SQLite unavailable):** Ruled out — `/api/v1/health/ready` reports `database: "connected"` and `/api/v1/dashboard/summary` returns `total_articles: 2514`.
- **10 & 11 (ML artifact / checksum mismatch / 503 readiness):** Ruled out — `/api/v1/health/ready` reports `ml_model: "loaded"`, `fact_checks_indexed: 8`, `retriever: "ready"`.
- **14 (API path construction):** Ruled out — `/api/v1/...` routes match FastAPI OpenAPI paths.

---

## 4. Required Remediation

1. **Frontend API Configuration (`frontend/src/services/api.ts`):**
   - Reject missing/relative/localhost/non-HTTPS `VITE_API_BASE_URL` in Vercel production builds (`VERCEL_ENV === 'production'` or explicit strict production check) while keeping local dev proxy (`/api/v1`) and ordinary CI builds working cleanly.
   - Normalize `VITE_API_BASE_URL` (strip trailing slashes, avoid duplicating `/api/v1`, reject invalid protocols).
   - Provide a dedicated `getHealth` timeout (`70000ms` / `70s`) to accommodate >45s Render Free cold starts without globally inflating all endpoints, plus `AbortSignal` cancellation support.
2. **Cold-Start & Readiness State Machine (`frontend/src/components/layout/AppLayout.tsx`, `frontend/src/pages/DashboardPage.tsx`):**
   - Stop swallowing errors with `.catch(() => null)`.
   - Distinguish network/timeout errors (backend waking up vs offline), HTTP 503 readiness payloads (`database`, `ml_model`), degraded states, and `Connection restored`.
   - Use bounded exponential backoff retries and ensure `Retry Connection` triggers a real live refetch.
3. **Vercel & Node Alignment:**
   - Remove the stale multi-service root `vercel.json` FastAPI rewrite (or align root config / docs so Vercel strictly builds `frontend/` as a Vite SPA) and align `.nvmrc` to `24`.
   - Update Vercel Project Settings in the Vercel dashboard (`Root Directory = frontend`, `Framework = Vite`, `Node.js = 24.x`, `VITE_API_BASE_URL = https://newslens-api-w81u.onrender.com/api/v1`).
4. **Render CORS Configuration:**
   - Ensure `CORS_ORIGINS` on Render includes `https://news-lens-sarvadnya07s-projects.vercel.app` (and any approved production/custom domain, comma-separated, no trailing slash, no `*`).
5. **Verification & Documentation:**
   - Add `scripts/verify_public_deployment.py` and update `docs/deployment/*.md`.
