# NewsLens India — Evidence Index

**Baseline Commit:** `761117f8cecdc0e72d7222f3d597f260fc9e3265` (`v1.0-prod`)  
**Purpose:** Explicitly separate directly reproduced verification evidence from hosted cloud observations, historical repository reports, and items that remain unverified.

---

## 1. Locally Reproduced Verification Evidence (Executed Directly)

| Category | Exact Command / Artifact | Observed Result | Scope & Conditions |
|---|---|---|---|
| **Backend Test Suite** | `.venv\Scripts\python.exe -m pytest tests/ -q` | `450 passed, 4 skipped` | Full Python unit, integration, API contract, ingestion, ML, and DB suites; 4 skips guard external/optional conditions |
| **Python Lint & Format** | `.venv\Scripts\python.exe -m ruff check .` / `ruff format --check .` | `0` errors (`320` files) | Entire repository Python source & test tree |
| **Static Type Checking** | `.venv\Scripts\python.exe -m mypy backend src` | `0` errors (`71` files) | All production backend and domain Python modules |
| **Security Static Scan** | `.venv\Scripts\python.exe -m bandit -r src backend scripts -ll -q` | `0` Medium/High findings | Scans `src/`, `backend/`, and `scripts/` |
| **Dependency Audit** | `.venv\Scripts\python.exe -m pip_audit -r requirements.txt` | `0` known CVEs | All pinned Python runtime dependencies |
| **Contract Parity** | `scripts/export_openapi.py --check`, `scripts/check_frontend_contract.py`, `scripts/check_doc_routes.py` | Pass (`31` paths, `36` schemas, `33` ops) | Verifies FastAPI OpenAPI schema parity with TypeScript types and docs |
| **Frontend Lint & Build** | `pnpm --dir frontend run lint` (`oxlint`), `pnpm --dir frontend run build` (`tsc -b && vite build`) | `0` errors (`45` files), clean bundle | Complete React 19 + TypeScript frontend |
| **Frontend Unit Tests** | `pnpm --dir frontend run test` (`vitest run`) | `43/43` passed (`12` files) | Component, service, and state unit tests |
| **Frontend E2E Tests** | `pnpm --dir frontend exec playwright test --project=chromium` | `15/15` passed | End-to-end Chromium user workflow verification |
| **ML Baseline & Ablations** | LIAR (`csv.QUOTE_NONE`: `10,248` / `1,277` / `1,278`) | Test Acc `0.6307`, ROC-AUC `0.6720`, ECE `0.0511`; 64 candidate models evaluated | Preserves `liar-tfidf-logreg-v1.0` after `char_wb` regressed on test (`0.6142`, McNemar `p = 0.2062`) |
| **Performance Benchmarks** | `docs/quality/PERFORMANCE_BENCHMARK_REPORT.md` | FTS health `33.1x`, provider status `28.8x`, story cluster `15.5x` | Before/after timing measurements on identical local inputs |

---

## 2. Hosted Cloud Deployment Observations (Live HTTP Inspection)
*Recorded in `docs/deployment/live_cloud_verification.json` against live public URLs (read-only checks; zero paid API credits spent).*

| Target Endpoint | HTTP Status | Latency | Verified Observation |
|---|---|---|---|
| `https://news-lens-opal.vercel.app` | `200` | `764.4 ms` | Serves NewsLens HTML (`text/html; charset=utf-8`, `has_title_newslens: true`) |
| `https://newslens-api-w81o.onrender.com/api/v1/health` | `404` | — | Prompt-listed alias returns `x-render-routing: no-server` (`Not Found`) |
| `https://newslens-api-w81u.onrender.com/api/v1/health` | `200` | `733.4 ms` | Actual Render backend configured in `frontend/vite.config.ts` (`status: "healthy"`) |
| `https://newslens-api-w81u.onrender.com/api/v1/health/ready` | `200` | `674.9 ms` | `database: "connected"`, `ml_model: "loaded"`, `fact_checks_indexed: 8`, `retriever: "ready"` |
| `https://newslens-api-w81u.onrender.com/api/v1/dashboard/summary` | `200` | `877.1 ms` | `total_articles: 2514`, `active_sources_count: 15` |
| `https://newslens-api-w81u.onrender.com/api/v1/articles?q=India&search_mode=fts` | `200` | `546.0 ms` | Returns `20` items via live FTS5 search |
| `https://newslens-api-w81u.onrender.com/api/v1/integrations` | `200` | `568.8 ms` | `has_new_partition_fields: true` (`23` registered, `20` active, `16` enabled/degraded, `4` disabled, `2` backlog, `1` retired, `gdelt_doc_api: "rate_limited"`) |
| `https://newslens-api-w81u.onrender.com/api/v1/methodology` | `200` | `562.1 ms` | Methodology metadata endpoint reachable |
| `OPTIONS /api/v1/articles` (`Origin: https://news-lens-opal.vercel.app`) | `200` | — | Returns `Access-Control-Allow-Origin: https://news-lens-opal.vercel.app` |
| `POST /api/v1/integrations/currents/diagnose` (unauthenticated) | `401` | — | Confirms fail-closed admin protection in production |

---

## 3. Automated CI / Repository Quality Artifacts
- Repository lint, type-check, contract parity, and test scripts are committed directly in the repository (`scripts/`, `.github/workflows/` if configured, `frontend/package.json`).
- Artifact integrity manifest (`SHA-256`) ensures model binary consistency between repository commits and deployed Render builds.

---

## 4. Historical Results Retained from Existing Project Reports
- Initial pre-optimization baselines (`950.06 ms` FTS integrity, `130.20 ms` provider statuses, `1,483.68 ms` story clusters) documented in `docs/quality/PERFORMANCE_BENCHMARK_REPORT.md`.
- Historical provider reliability remediation records (`PROVIDER_RELIABILITY_REMEDIATION.md`, `PROVIDER_TELEMETRY_VERIFICATION.md`).
- *Note:* Older reports referencing `newslens-api-w81o.onrender.com` or pre-remediation green provider counters are superseded by `docs/deployment/live_cloud_verification.json` and this submission package.

---

## 5. Not Independently Verified (Explicit Boundaries)

| Item | Reason / Boundary | Classification |
|---|---|---|
| **Local Docker Container Runtime** | Docker Desktop Linux engine pipe (`//./pipe/dockerDesktopLinuxEngine`) was offline on the Windows host | `NOT VERIFIED` |
| **Live Admin-Authenticated Ingestion on Render** | Permanent `ADMIN_API_KEY` for production Render was intentionally not extracted or used in unauthenticated automated runs | `BLOCKED` (by secret boundary; admin auth flow itself verified via `401` live + `tests/test_admin_auth.py` locally) |
| **Paid Keyed News Providers (`Currents`, etc.)** | Disabled in `render.yaml` (`"false"`) and unconfigured to respect zero-cost constraint and avoid spending API credits | `NOT VERIFIED` (live external calls intentionally skipped; fail-closed classification verified) |
| **Indian News ML Ground-Truth Accuracy** | No large, licensed, multi-source annotated Indian news veracity benchmark exists in the workspace; LIAR U.S. political accuracy (`63.07%`) does **not** prove Indian news accuracy | `NOT VERIFIED` (documented as domain limitation) |
