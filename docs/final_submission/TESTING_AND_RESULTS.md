# Testing, Performance & Live Deployment Results — NewsLens India

## 1. Automated Verification Matrix

| Suite / Tool | Command | Outcome | Coverage Scope |
|---|---|---|---|
| **Backend Unit & Integration** | `.venv\Scripts\python.exe -m pytest tests/ -q` | **450 passed, 4 skipped** (`142.49s`) | 4 live-network opt-in tests skipped offline; covers API contracts, migrations `1..8`, SSRF/CORS/admin security, FTS5, ML integrity/eval, Story/Topic/Dossier V2, provider telemetry |
| **Backend Lint & Format** | `ruff check .` & `ruff format --check .` | **PASS** (`320` files, `0` errors) | Full repo |
| **Static Type Check** | `.venv\Scripts\python.exe -m mypy backend src` | **PASS** (`71` files, `0` errors) | Full `backend/` & `src/` |
| **SAST Security Scan** | `.venv\Scripts\python.exe -m bandit -r src backend scripts -ll -q` | **PASS** (`0` Med/High) | Full Python codebase |
| **Dependency Audit** | `.venv\Scripts\python.exe -m pip_audit -r requirements.txt` | **PASS** (`0` CVEs) | Production runtime dependencies |
| **Contract Parity** | `export_openapi.py --check`, `check_frontend_contract.py`, `check_doc_routes.py` | **PASS** (`31` paths, `36` schemas, `33` ops) | OpenAPI <-> TypeScript <-> Docs |
| **Frontend Lint & Build** | `pnpm --dir frontend run lint` & `build` | **PASS** (`0` warnings/errors, `45` files) | `tsc -b && vite build` clean |
| **Frontend Unit Tests** | `pnpm --dir frontend run test` | **PASS** (`12` files, `43 / 43` tests) | All pages, modals, admin session, security |
| **Playwright E2E** | `pnpm --dir frontend exec playwright test --project=chromium` | **PASS** (`15 / 15` tests) | 8 user journeys + 7 responsive viewports (`360px..1920px`) |

---

## 2. Measured Subsystem & Optimization Results (`data/newslens.db`, `n = 2,959` Articles)

| Metric / Component | Before Optimization | After Optimization | Improvement / Observation |
|---|---:|---:|---|
| `DatabaseManager.check_fts_integrity()` (`p50`) | `950.06 ms` | **`24.83 ms`** | **`38.3x` faster** (eliminated $O(N^2)$ FTS subquery) |
| `GET /api/v1/articles/search/health` (`p50`) | `954.36 ms` | **`28.82 ms`** | **`33.1x` faster** |
| `IntegrationManager.get_all_provider_statuses()` (`p50`) | `130.20 ms` | **`2.13 ms`** | **`61.1x` faster** (1 batched SQLite connection vs. ~92) |
| `GET /api/v1/integrations` (`p50`) | `136.92 ms` | **`4.75 ms`** | **`28.8x` faster** |
| `StoryIntelligenceEngine.build_story_clusters(250)` (`p50`) | `1,483.68 ms` | **`96.01 ms`** | **`15.5x` faster** (`O(N)` precomputed features) |
| `FactCheckRetriever` (BM25Plus) on `8` local claims | — | **`1.000` MRR**, `0.24 ms p95` | `0.0%` false-match rate on `3` unrelated distractors |
| `ArticleSearchEngine` FTS5 vs. LIKE (`5` labeled queries) | `0.000` MRR (`LIKE`) | **`0.600` MRR (`FTS5`)** | `0.5226` nDCG@5 (`p50 = 5.18 ms`) |
| Dossier Export (`JSON` / `CSV` / `PDF`) | — | **HTTP `200` on all 3** | Valid JSON (`9.3 KB`), CSV (`5` rows), `%PDF` (`5.0 KB`) |

---

## 3. Live Deployment & Keyless Ingestion Observations

- **Vercel Frontend (`https://news-lens-opal.vercel.app`):** Verified HTTP `200` (`764.4 ms`, `text/html`).
- **Prompt Reference URL (`https://newslens-api-w81o.onrender.com`):** Returned HTTP `404` (`x-render-routing: no-server`).
- **Actual Deployed Backend (`https://newslens-api-w81u.onrender.com`, verified against commit `761117f`):**
  - `/api/v1/health` (`200`), `/api/v1/health/ready` (`200`, `ready: true`, `database: "connected"`, `ml_model: "loaded"`, `fact_checks_indexed: 8`), `/api/v1/dashboard/summary` (`2,514` snapshot articles, `15` active RSS sources).
  - `/api/v1/integrations`: Exact 23-provider partition (`active=20, enabled=16, operational=0, degraded_or_failed=16 [15 stale RSS degraded + GDELT rate_limited], disabled=4, awaiting_credentials=0, backlog=2, retired=1`).
  - CORS preflight for `https://news-lens-opal.vercel.app` -> `200`; unauthenticated `POST /integrations/currents/diagnose` -> `401`.
- **Live Keyless Ingestion (Local Isolated DB):** `toi_national` (`20` fetched/stored -> `operational`, ETag re-refresh `0` new), `the_hindu_national` (`60` fetched/stored -> `operational`), `pib_english` (`20` fetched/stored -> `operational`), `gdelt_doc_api` (HTTP `429` -> `rate_limited`, circuit open `56s`).
