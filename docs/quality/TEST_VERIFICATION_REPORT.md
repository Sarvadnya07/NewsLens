# NewsLens India — Final Test Verification Report & Demonstration Runbook

**Milestone:** H — Academic Readiness (`Sections 5–7`)  
**Verification Date:** 2026-12-09  
**Branch:** `docs/milestone-h-academic-readiness`  
**Cumulative Branch Stack:** `fix/provider-reliability-remediation (1bdfe76)` -> `docs/milestone-a-feature-inventory (3ba6fff)` -> `fix/milestone-b-functional-completion (7b4aabe)` -> `ml/milestone-c-baseline-evaluation (4aec51c)` -> `ml/milestone-d-optimization-experiments (446bba5)` -> `docs/milestone-e-application-metrics (5fac427)` -> `perf/milestone-f-optimization (9e3f6c6)` -> `ops/milestone-g-deployment-verification (06d9181)` -> `docs/milestone-h-academic-readiness`

---

## 1. Complete Verification Gate Matrix

All gates below were executed **after the final code optimization in Milestone F** with zero weakened assertions or skipped quality checks:

| Gate / Suite | Command | Result | Scope & Notes |
|---|---|---|---|
| **Backend Pytest Suite** | `.venv\Scripts\python.exe -m pytest tests/ -q` | **445 passed, 4 skipped** (`193.66s`) | `4` live-provider opt-in tests (`test_live_ingestion.py`) skipped offline; covers API contracts, SQLite migrations `1..8`, SSRF/CORS/admin security, FTS5 search, ML integrity/eval/leakage, Story/Topic/Dossier V2 |
| **Backend Lint (`ruff`)** | `.venv\Scripts\python.exe -m ruff check .` | **PASS** (`0` issues) | Clean across all source, script, and test files |
| **Backend Format (`ruff`)** | `.venv\Scripts\python.exe -m ruff format --check .` | **PASS** (`318` files) | Clean formatting |
| **Static Type Check (`mypy`)** | `.venv\Scripts\python.exe -m mypy backend src` | **PASS** (`0` errors, `71` files) | Clean across `backend/` and `src/` |
| **SAST Security (`bandit`)** | `.venv\Scripts\python.exe -m bandit -r src backend scripts -ll -q` | **PASS** (`0` Med/High) | Verified `src/`, `backend/`, `scripts/` |
| **Dependency Audit (`pip-audit`)** | `.venv\Scripts\python.exe -m pip_audit -r requirements.txt` | **PASS** (`0` CVEs) | `No known vulnerabilities found` |
| **OpenAPI Contract Parity** | `.venv\Scripts\python.exe scripts/export_openapi.py --check` | **PASS** (`31` paths) | `docs/openapi.json` matches FastAPI schema |
| **Frontend Type Parity** | `.venv\Scripts\python.exe scripts/check_frontend_contract.py` | **PASS** (`36` schemas) | Covers `CoverageCluster`, Story/Topic/Dossier V2, and `IngestionExecutionSummary` |
| **Doc Routes Parity** | `.venv\Scripts\python.exe scripts/check_doc_routes.py` | **PASS** (`33` ops) | `docs/API.md` (`33`) and `README.md` (`19`) synchronized |
| **Frontend Lint (`oxlint`)** | `pnpm --dir frontend run lint` | **PASS** (`0` errors, `45` files) | Built in `98 ms` |
| **Frontend Build (`tsc -b && vite build`)** | `pnpm --dir frontend run build` | **PASS** (`1.16 s`) | Zero TS errors; lazy route chunking verified |
| **Frontend Unit / UI (`vitest run`)** | `pnpm --dir frontend run test` | **PASS** (`12` files, `43 / 43`) | Includes Milestone B regressions (`DashboardPage`, `MethodologyPage`, `AnalyzeArticlePage`, `adminSession`) |
| **Playwright E2E (Mocked API)** | `pnpm --dir frontend exec playwright test --project=chromium` | **PASS** (`15 / 15`, `22.7 s`) | `8` user journeys + `7` viewport overflow checks (`360px..1920px`) |
| **Production-Mode Boot (`uvicorn`)** | `.venv\Scripts\python.exe scripts/verify_production_boot.py` | **PASS** (`2.77 s` cold start) | `APP_ENV=production`, `deploy/demo_snapshot.db` upgraded `[1..8]`, CORS + headers + `X-Admin-Session` + 10 routes HTTP `200` |

---

## 2. Repeatable 15-Step Project Demonstration Sequence

Start backend and frontend locally in two terminals:
- **Terminal 1 (Backend):** `.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`
- **Terminal 2 (Frontend):** `pnpm --dir frontend run dev`

| Step | Action in Application / Browser | Backend Verification / Expected UI Behavior | Caveats / Limitations |
|---|---|---|---|
| **1. Open Application** | Visit `http://localhost:5173` (`/`) | Overview Dashboard loads with KPI cards, source distribution, and Top-10 curated feed | First load uses `data/newslens.db` (`2,959` articles) |
| **2. Verify Backend Readiness** | Inspect top header readiness pill | Calls `GET /api/v1/health/ready`; displays database connected + ML model loaded | Degrades to error banner if API stopped |
| **3. Inspect Provider Status** | Navigate to **Integrations** (`/integrations`) | Lists `23` registered providers (`15` RSS operational, `1` GDELT rate-limited, `3` configured/untested, `4` disabled/backlog) | API keys not set in `.env` appear honestly as unconfigured/not tested |
| **4. Retrieve / Refresh News** | Click **Refresh Sources** on `/` or **Test / Diagnose / Refresh** on `/integrations` | Triggers `POST /api/v1/ingestion/refresh` (`X-Admin-Session` when unlocked in prod); surfaces status banner + execution summary | Live upstream fetches require internet access; GDELT respects `15s` durable rate gate |
| **5. Search & Filter Articles** | Navigate to **News Monitor** (`/monitor`) or press `Ctrl/Cmd+K` (`GlobalSearchModal`) | Queries `GET /api/v1/articles?search_mode=fts`; filters by source/publisher/date with `<mark>` snippet highlights | Sort modes: `Relevance`, `Recency`, `Oldest` |
| **6. Open Article Details** | Click any headline card on `/` or `/monitor` | Opens `ArticleDetailModal` showing full headline, publisher, timestamp, summary, and provenance link | Cross-links directly to `/analyze?text=...` and `/evidence?article_id=...` |
| **7. Execute Linguistic Screening** | Navigate to **Analyze Article** (`/analyze`) and submit a claim or news excerpt | Calls `POST /api/v1/analysis`; returns Higher/Lower-veracity linguistic score (`liar-tfidf-logreg-v1.0`) | Heuristic linguistic cue only — never advertised as Indian fact verification |
| **8. Inspect Uncertainty & Tokens** | Review **Decision Boundary** badge and **Influential Tokens** table on `/analyze` | Highlights `is_uncertain` (`margin < 0.15` or `insufficient_signal` when OOV) + top positive/negative TF-IDF weights | Regional non-ASCII text triggers `insufficient_signal` safely |
| **9. Retrieve Related Coverage** | Navigate to **Evidence & Coverage** (`/evidence`) and select an article or cluster | Calls `GET /api/v1/coverage/clusters?limit=5` & `/graph`; renders interactive Cytoscape CoSE cluster graph & matrix | Clicking nodes opens attribution drawer |
| **10. Retrieve Historical Fact-Check Evidence** | Inspect Cross-Index panel on `/evidence` or Fact-Check card on `/analyze` | Calls `POST /api/v1/evidence/search` (`BM25Plus + FTS5`) against `data/fact_checks.json` (`8` curated claims) | Local archive has 8 claims; live expansion requires `GOOGLE_FACTCHECK_API_KEY` |
| **11. Inspect Story & Topic Intelligence V2** | Open the **Story Intelligence V2** and **Topics & Spikes** tabs in `IntelligenceWorkspacePanel` on `/evidence` | Calls `GET /api/v1/coverage/stories` & `/topics`; shows duplicate vs syndication confidence, timelines, and spike ratios | Pairwise clustering accuracy not measured against external labeled Indian ground truth |
| **12. Generate Investigation Dossier V2** | Open **Dossier V2 & Exports** tab on `/evidence` and synthesize dossier | Calls `POST /api/v1/coverage/investigations`; displays 15-section structured dossier | Persists in SQLite `investigations` table (`migration 007`) |
| **13. Verify Export Workflows** | Click **Export JSON**, **Export CSV**, and **Export PDF** in Dossier V2 tab | Calls `GET /api/v1/coverage/investigations/{id}/export?format=json\|csv\|pdf`; downloads valid structured exports | PDF validated with `%PDF` header |
| **14. Inspect Subsystem & ML Metrics** | Review `/methodology` (`GET /api/v1/methodology`) and [PROJECT_QUALITY_BASELINE.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/quality/PROJECT_QUALITY_BASELINE.md) | Normalized `[0, 1]` metric bars (`Accuracy 63.1%`, `Macro F1 62.6%`) on canonical US LIAR benchmark; whitepaper export revokes Blob URL cleanly | — |
| **15. Explain Model Methodology & Limitations** | Present [MODEL_CARD.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/ml/MODEL_CARD.md), [MODEL_COMPARISON_REPORT.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/ml/MODEL_COMPARISON_REPORT.md), and [MODEL_ERROR_ANALYSIS.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/ml/MODEL_ERROR_ANALYSIS.md) | Demonstrates why `liar-tfidf-logreg-v1.0` was retained over `char_wb` (`test Acc 63.0%` vs `61.4%`, `McNemar p=0.206`), spurious US partisan weights (`obama`, `wisconsin`, `percent`), and Indian domain shift | Explicitly discloses absence of an open contemporary verified Indian news test benchmark |

*Unsupported / API-Only Feature Note:* Manual article submission (`POST /api/v1/articles`) and `src/search/hybrid.py` (`reciprocal_rank_fusion`) remain API/library-only under feature freeze (no UI form exists).
