# NewsLens India — B.Tech Project Presentation Outline

**Project:** NewsLens India  
**Baseline Commit:** `761117f8cecdc0e72d7222f3d597f260fc9e3265` (`v1.0-prod`)  
**Format:** 15-Slide Technical Presentation (Markdown)  
> *Note: `python-pptx` is not installed in the project environment; under feature/dependency freeze, this complete slide-by-slide deck is provided directly in Markdown without adding external packages. All metrics and architecture claims trace directly to verified repository artifacts and live deployment observations.*

---

## Slide 1: Title Slide
**Title:** NewsLens India: Multi-Source News Intelligence, Linguistic Screening & Fact-Check Retrieval  
**Subtitle:** B.Tech Final-Year Engineering Project  
**Candidate(s):** `[Placeholder: Student Name(s) & Roll Number(s)]`  
**Supervisor:** `[Placeholder: Guide Name & Designation]`  
**Department & Institution:** `[Placeholder: Department of Computer Science & Engineering, Institution Name]`  
**Live Deployment:** Frontend (`https://news-lens-opal.vercel.app`) | Backend (`https://newslens-api-w81u.onrender.com`)

---

## Slide 2: Problem Statement
- **Information Overload & Fragmentation:** Indian readers face high-volume, fast-moving news across dozens of national, regional, and official (PIB) outlets.
- **Duplicate & Syndicated Noise:** Wire syndication and tracking URLs flood feeds with near-identical articles.
- **Misleading "Fake News Detector" Claims:** Many academic prototypes claim "95% accuracy" using leaked/unrealistic datasets and output overconfident binary verdicts without evidence or uncertainty.
- **Core Problem:** How to build an accessible, zero-cost-first system that aggregates, deduplicates, clusters, and retrieves fact-check evidence for Indian news while keeping ML linguistic screening calibrated and honest?

---

## Slide 3: Motivation & Objectives
- **Motivation:** Support media literacy and journalistic triage with transparent provenance rather than opaque black-box scores.
- **Project Objectives:**
  1. Reliable keyless Indian RSS & GDELT news ingestion with accurate provider telemetry.
  2. URL canonicalization, SHA-256 deduplication, and SQLite FTS5 sub-30 ms full-text search.
  3. Cross-publisher story clustering and coverage diversity analysis.
  4. Historical fact-check evidence retrieval via `BM25Plus`.
  5. Reproducible, calibrated ML linguistic screening (`TF-IDF + Logistic Regression`) with explicit abstention.
  6. Production-grade security (`X-Admin-Session`), automated testing, and honest cloud deployment.

---

## Slide 4: Existing Systems vs. Proposed Solution
| Dimension | Typical Aggregators | Naive ML "Fake News" Projects | **NewsLens India (Proposed)** |
|---|---|---|---|
| **Aggregation** | Headlines only, duplicates | Static CSV only | Live RSS/GDELT + URL/hash deduplication |
| **Search** | Basic `LIKE` / slow | None | SQLite `WAL` + `FTS5` (`28.82 ms` health check) |
| **Evidence** | None | None | `BM25Plus` historical fact-check retrieval |
| **ML Honesty** | N/A | Claims "truth detection" | Linguistic screening + abstention (`|p1-p0|<0.15`) |
| **Security & Ops** | Often unauthenticated | Local script only | Ephemeral `X-Admin-Session`, Vercel + Render |

---

## Slide 5: System Architecture
```
[React 19 + TypeScript + Vite (Vercel)]
                 │  HTTPS / REST JSON (CORS verified)
                 ▼
[FastAPI + Python 3.12 Backend (Render: newslens-api-w81u.onrender.com)]
   ├── Auth Layer: ADMIN_API_KEY -> POST /api/v1/admin/session -> X-Admin-Session
   ├── Ingestion Registry: Keyless Indian RSS + GDELT (rate-gated)
   ├── Persistence: SQLite (WAL + FTS5, 2,514 snapshot articles)
   ├── Story Engine: Cross-publisher clustering & timeline
   ├── Evidence Retriever: rank_bm25.BM25Plus over fact-checks
   └── ML Screener: TF-IDF + Logistic Regression (SHA-256 manifest)
```
*(See `docs/final_submission/SYSTEM_ARCHITECTURE.md` for 8 detailed Mermaid diagrams.)*

---

## Slide 6: Data Ingestion & Provider Telemetry Pipeline
- **Flow:** Reachability/HTTP Fetch → XML/JSON Validation → Normalization → URL Canonicalization → SHA-256 Deduplication → SQLite Persistence → Source Telemetry Update.
- **23 Tracked Providers:** `20` active (`16` enabled keyless RSS + GDELT, `4` disabled awaiting keys), `2` backlog, `1` retired.
- **Critical Reliability Fix:** Separated reachability probes (`is_ingestion=False`) from actual ingestion (`is_ingestion=True`) so `last_success_at` never fakes operational health, and GDELT cooldowns remain `rate_limited`.

---

## Slide 7: Backend, Database & Performance Optimization
- **Database Design:** SQLite `WAL` mode + `FTS5` virtual table for full-text search; `2,514` articles in `deploy/demo_snapshot.db`.
- **Measured Before → After Optimizations:**
  - `check_fts_integrity`: `950.06 ms` → **`24.83 ms`** (`38.3x` faster)
  - `GET /api/v1/articles/search/health`: `954.36 ms` → **`28.82 ms`** (`33.1x` faster)
  - `get_all_provider_statuses`: `130.20 ms` → **`2.13 ms`** (`61.1x` faster)
  - `GET /api/v1/integrations`: `136.92 ms` → **`4.75 ms`** (`28.8x` faster)
  - `build_story_clusters(250)`: `1,483.68 ms` → **`96.01 ms`** (`15.5x` faster)

---

## Slide 8: ML / NLP Methodology (`liar-tfidf-logreg-v1.0`)
- **Dataset:** LIAR (`csv.QUOTE_NONE`): `10,248` clean train / `1,277` valid / `1,278` official test.
- **Binary Grouping:**
  - Class `1` (Higher-veracity linguistic group, `56.21%`): `{half-true, mostly-true, true}` *(explicitly disclosed: includes `half-true`)*
  - Class `0` (Lower-veracity linguistic group, `43.79%`): `{pants-fire, false, barely-true}`
- **Pipeline:** `TfidfVectorizer` + L2 `LogisticRegression` (`5.06 ms` warm inference, `4.3 MB` peak RAM).
- **Explainability & Safety:** Token-level weight contributions ($w_i \cdot x_i$) + abstention when `|p1 - p0| < 0.15` or insufficient ASCII signal.

---

## Slide 9: ML Evaluation & Candidate Benchmarking
- **Official Test Results (`n = 1,278`):**
  - Accuracy: **`63.07%`** (`95%` CI `[60.56%, 65.65%]`) | Balanced Accuracy: **`62.72%`** | Macro F1: **`62.62%`**
  - MCC: **`0.2531`** | ROC-AUC: **`0.6720`** | PR-AUC (Class 1): **`0.7172`**
  - Calibration: ECE **`0.0511`**, Brier **`0.2260`**, Log Loss **`0.6429`**
  - Abstention (`margin < 0.15`): Flags `35.45%` uncertain; retained selective accuracy rises to **`67.03%`**.
- **Why 64 Candidate Models Did Not Replace Baseline:** Best validation candidate (`char_wb`: `63.51%` valid) dropped to `61.42%` on test (McNemar `p = 0.2062`) and weakened regional non-ASCII safety (`34.85%` vs `52.01%`).

---

## Slide 10: Fact-Check Retrieval & Investigation Workflows
- **BM25Plus Retriever:** Matches article claims against indexed historical fact-checks (`8` records indexed in demo readiness check) with source attribution and URL provenance.
- **Story Intelligence:** Clusters multi-publisher coverage, visualizes publisher diversity, and builds timelines.
- **Dossier & Export:** Compiles screening verdicts, influential tokens, fact-check matches, and coverage context into downloadable JSON/CSV/report artifacts.

---

## Slide 11: Live Application Workflows (Demo Preview)
1. **Dashboard:** Displays `2,514` snapshot articles, `15` active sources, and recent coverage metrics.
2. **Search & Filter:** Sub-30 ms FTS5 keyword search (`GET /api/v1/articles?q=India&search_mode=fts`).
3. **Article Detail & ML Screening:** Shows calibrated probability, uncertainty margin/abstention badge, and influential tokens.
4. **Evidence & Story View:** Displays related coverage clusters and BM25Plus fact-check matches.
5. **Integrations & Admin Console:** Shows honest partitioned provider counters (`23` total) and `X-Admin-Session` auth protection.

---

## Slide 12: Testing & Quality Verification
- **Backend Automated Suite:**
  - `pytest tests/ -q`: **`450 passed, 4 skipped`**
  - `ruff check` & `format`: **`0` errors** (`320` files)
  - `mypy backend src`: **`0` errors** (`71` files)
  - `bandit` (`0` Med/High) & `pip_audit` (`0` CVEs)
- **Contract Parity:** `31` OpenAPI paths, `36` schemas, `33` ops verified across backend, frontend, and docs.
- **Frontend Automated Suite:**
  - `oxlint`: **`0` errors** (`45` files) | `tsc -b && vite build`: **Clean**
  - `vitest`: **`43/43` passed** (`12` files) | Playwright E2E: **`15/15` passed**

---

## Slide 13: Deployment Architecture & Live Cloud Verification
- **Frontend:** Vercel (`https://news-lens-opal.vercel.app`) — HTTP `200 OK` (`764.4 ms`).
- **Backend:** Render (`https://newslens-api-w81u.onrender.com`) — Commit `761117f` live:
  - `/api/v1/health`: `200 OK` (`733.4 ms`)
  - `/api/v1/health/ready`: `200 OK` (`database=connected`, `ml_model=loaded`, `fact_checks_indexed=8`, `retriever=ready`)
  - `/api/v1/dashboard/summary`: `200 OK` (`total_articles=2514`, `active_sources_count=15`)
  - `/api/v1/integrations`: `200 OK` (`total_registered=23, enabled=16, degraded=16`)
  - Unauthenticated `POST /api/v1/integrations/currents/diagnose`: `401 Unauthorized` (fail-closed)
  - CORS `OPTIONS`: `200 OK` for Vercel origin.

---

## Slide 14: Honest Limitations & Ethical Considerations
1. **Domain Shift:** LIAR (`63.07%` accuracy) is U.S. political PolitiFact data—**never** advertised as Indian news truth accuracy.
2. **Screening vs. Fact Verification:** Model identifies linguistic patterns only; `half-true` is in Class `1`; uncertain predictions abstain.
3. **Ephemeral Cloud Persistence:** Render uses `/tmp/newslens.db` seeded from `deploy/demo_snapshot.db`; live synced articles reset on container sleep/redeploy.
4. **Fact-Check Corpus Size:** `8` indexed demo fact-checks limit real-world recall.
5. **Local Docker Boundary:** Docker Desktop daemon was unavailable on the Windows test host (`NOT VERIFIED`).

---

## Slide 15: Conclusion, Future Scope & Q&A
- **Conclusion:** NewsLens India delivers a verified, tested (`508` automated tests passing across backend/frontend/E2E), performance-optimized, and academically honest news intelligence platform.
- **Future Scope:**
  1. Persistent external database (PostgreSQL / LibSQL / Render Persistent Disk) for durable live ingestion.
  2. Manually annotated Indian-news benchmark dataset with inter-annotator agreement ($\kappa$).
  3. Expanded Indian fact-check corpus ingestion (e.g., PIB Fact Check, BoomLive, AltNews partnerships/RSS).
- **Thank You — Questions & Live Demonstration**
