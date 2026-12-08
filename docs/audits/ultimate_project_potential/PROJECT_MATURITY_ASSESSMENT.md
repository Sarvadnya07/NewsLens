# NewsLens: Project Maturity Assessment (14 Dimensions)

**Audit Date:** November 15, 2026  
**Auditor:** Multidisciplinary Technical Evaluation Board  
**Scoring Rubric:**
- **Level 1 (Ad-Hoc / Fragile):** Minimal or broken implementation, no tests, unstable runtime.
- **Level 2 (Emerging / Incomplete):** Working prototype, partial tests, noticeable functional gaps.
- **Level 3 (Functional / Stable):** Fully working implementation, passing automated test suite, handles primary use cases.
- **Level 4 (Advanced / Hardened):** Production-quality, high test coverage, robust edge-case handling, observable, performant.
- **Level 5 (Exemplary / World-Class):** State-of-the-art architecture, zero-cost resilience, academic reproducibility, industry benchmark.

---

## 1. Comprehensive Maturity Scoring Table

| # | Dimension | Current Score (1-5) | Status Summary | Target Score (Phase 4) | Primary Action to Reach Target |
| :-: | :--- | :-: | :--- | :-: | :--- |
| **1** | Architecture & Design | **4.0** | Clean modular FastAPI + SQLite architecture; clear boundaries. | **5.0** | Decouple async ingestion workers with in-memory task queues. |
| **2** | Code Quality & Maintainability | **4.5** | 100% clean Ruff linting & formatting, strict typing, zero warnings. | **5.0** | Expand docstrings and add Mypy strict typecheck gates. |
| **3** | Ingestion & Data Pipeline | **3.8** | Verified RSS, GDELT, and NewsData.io with circuit breakers. | **4.8** | Add PIB official adapter, Trafilatura body extraction, and RSS sitemaps. |
| **4** | Search, Retrieval & Discovery | **2.8** | Basic SQL `LIKE` wildcard search; BM25Plus limited to 8 claims. | **4.8** | Implement SQLite FTS5 full-text search and hybrid dense vector RRF. |
| **5** | Machine Learning & NLP | **2.5** | Rigorous TF-IDF baseline, but LIAR US training data domain mismatch. | **4.5** | Retrain on curated Indian news corpus with calibrated probabilities. |
| **6** | Explainability & Transparency | **4.0** | Linear feature contributions with exact n-gram weights in API. | **4.8** | Add sentence-level lexical heatmaps and interactive formula sandbox. |
| **7** | API & Integration Surface | **4.5** | FastAPI async endpoints, RFC 9457 errors, automated parity checks. | **5.0** | Add `/api/v1/analyze/batch` and Bearer token RBAC. |
| **8** | Frontend UX & Visualization | **4.2** | React 19, Tailwind v4, Cytoscape graph, fully responsive, WCAG AA. | **4.9** | Add persistent case dossiers, timeline scrubber, and PDF export. |
| **9** | Security & Defensive Engineering | **4.4** | Robust SSRF IP filtering, safe headers, Bandit 0 issues, pip-audit clean. | **5.0** | Pre-resolved socket IP pinning (DNS rebinding) and CSV formula escaping. |
| **10** | Reliability & Resilience | **4.2** | Circuit breakers, exponential backoff, rate limiters, isolated DB writes. | **4.8** | Implement dead-letter queues (DLQ) and automated health alerts. |
| **11** | Performance & Scalability | **4.0** | Composite index implemented; p95 latency: 33.48ms (15.5x speedup). | **4.8** | Implement virtualized rendering for frontend feeds and FTS5 indexing. |
| **12** | Testing & Quality Assurance | **4.6** | 377 Pytest, 28 Vitest, 30 Playwright E2E tests passing deterministically. | **5.0** | Add automated latency benchmark assertion gate to GitHub Actions CI. |
| **13** | DevOps & Deployment | **3.8** | Multi-stage Dockerfile, compose config, healthcheck, clean entrypoint. | **4.8** | Verify headless container runtime in host environment; add Prometheus. |
| **14** | Documentation & Operational Knowledge | **4.8** | 40+ comprehensive architectural docs, runbooks, failure taxonomies. | **5.0** | Publish open benchmark dataset card on Hugging Face. |
| **AVG** | **Overall System Maturity** | **3.97 / 5.0** | **Solid Production-Grade Baseline** | **4.84 / 5.0** | **Executes Phased Roadmap (Phases 1-6)** |

---

## 2. Granular Dimension Deep-Dives

### Dimension 1: Architecture & Design
- **Current Score:** 4.0 / 5.0
- **Evidence:** Monolithic design cleanly separated into `backend/api/routes`, `src/ingestion`, `src/storage`, `src/analysis`, and `frontend/src`. Pydantic v2 schemas enforce typed contracts.
- **Identified Gaps:** Ingestion runs within the same process thread loop as API request serving. Heavy ingestion batches can temporarily compete with search queries.
- **Target:** 5.0. Run ingestion as an independent asynchronous daemon or background queue worker.

### Dimension 2: Code Quality & Maintainability
- **Current Score:** 4.5 / 5.0
- **Evidence:** Verified 0 Ruff lint errors, 0 Ruff format warnings, 0 Oxlint warnings. Python code strictly formatted across 181 files.
- **Identified Gaps:** Some legacy utility functions lack full type annotations.
- **Target:** 5.0. Enable `--disallow-untyped-defs` in Mypy across all `src/` modules.

### Dimension 3: Ingestion & Data Pipeline
- **Current Score:** 3.8 / 5.0
- **Evidence:** `src/ingestion/integration_manager.py` successfully manages 1,385 articles and 2,012 discoveries across RSS, GDELT, and NewsData.io with circuit breakers and state persistence.
- **Identified Gaps:** Missing primary government rebuttal wire (PIB) and automatic full-text extraction (`trafilatura`) for wire stubs.
- **Target:** 4.8. Implement PIB adapter and Trafilatura body extractor.

### Dimension 4: Search, Retrieval & Discovery
- **Current Score:** 2.8 / 5.0
- **Evidence:** Fast metadata querying via composite index; working BM25Plus retrieval in `src/retrieval/fact_check.py`.
- **Identified Gaps:** Relies on SQL `LIKE %query%` scans for text search. Fact-check corpus is statically constrained to 8 records in `data/fact_checks.json`.
- **Target:** 4.8. Deploy SQLite FTS5 for sub-10ms full-text keyword search and hybrid dense-lexical vector search for claims.

### Dimension 5: Machine Learning & NLP
- **Current Score:** 2.5 / 5.0
- **Evidence:** Ultra-fast (<2ms), deterministic TF-IDF + Logistic Regression pipeline with verified metrics in `models/evaluation_metrics.json`.
- **Identified Gaps:** Trained on US political statements (LIAR dataset), creating geographical domain shift. Probabilities are uncalibrated and lack an explicit abstention band.
- **Target:** 4.5. Retrain on curated Indian news dispatches; apply Platt scaling; introduce `INSUFFICIENT_SIGNAL` verdict.

### Dimension 6: Explainability & Transparency
- **Current Score:** 4.0 / 5.0
- **Evidence:** Full linear feature attribution returning exact n-gram token weights directly in `/api/v1/analyze`.
- **Identified Gaps:** Document-level linear weights only; lacks sentence-level highlighting and headline-body clickbait divergence metrics.
- **Target:** 4.8. Add sentence-level lexical heatmaps and interactive formula transparency sandbox.

### Dimension 7: API & Integration Surface
- **Current Score:** 4.5 / 5.0
- **Evidence:** Comprehensive FastAPI endpoints with RFC 9457 Problem Details, correlation IDs (`X-Request-ID`), and automated schema parity tests (`export_openapi.py --check`).
- **Identified Gaps:** Administrative endpoints lack token-based RBAC; no batch submission API.
- **Target:** 5.0. Add `/api/v1/analyze/batch` and Bearer token authentication.

### Dimension 8: Frontend UX & Visualization
- **Current Score:** 4.2 / 5.0
- **Evidence:** React 19 SPA with Tailwind CSS v4, TanStack Query v5, Cytoscape network graph, fully accessible (WCAG AA), responsive across 6 breakpoints.
- **Identified Gaps:** No persistent investigative dossiers; Cytoscape graph lacks temporal playback slider.
- **Target:** 4.9. Add Dossier Workspace, temporal playback scrubber, and PDF briefing export.

### Dimension 9: Security & Defensive Engineering
- **Current Score:** 4.4 / 5.0
- **Evidence:** Comprehensive SSRF defense (`src/ingestion/ssrf.py`), Bandit 0 issues, pip-audit 0 vulnerabilities, secure headers.
- **Identified Gaps:** Potential DNS rebinding TOCTOU window during outbound fetches; CSV exports not yet protected against formula injection.
- **Target:** 5.0. Implement pre-resolved socket IP pinning and CSV formula escaping.

### Dimension 10: Reliability & Resilience
- **Current Score:** 4.2 / 5.0
- **Evidence:** Multi-state circuit breakers (`src/ingestion/circuit_breaker.py`), token bucket rate limiters, isolated database connections.
- **Identified Gaps:** Malformed ingestion records are dropped rather than diverted to a dead-letter queue.
- **Target:** 4.8. Implement dead-letter queue table and automated provider failure alerting.

### Dimension 11: Performance & Scalability
- **Current Score:** 4.0 / 5.0
- **Evidence:** Article query p95 latency reduced from 518ms to 33.48ms via composite index `idx_articles_ingested`. Backend memory footprint <250MB.
- **Identified Gaps:** High-volume article feeds lack DOM virtualization.
- **Target:** 4.8. Add `@tanstack/react-virtual` for 60 FPS scrolling with 5,000+ items.

### Dimension 12: Testing & Quality Assurance
- **Current Score:** 4.6 / 5.0
- **Evidence:** Complete multi-tier test pyramid: 377 Pytest backend tests, 28 Vitest unit tests, 30 Playwright E2E browser tests, all passing deterministically.
- **Identified Gaps:** Latency benchmarking script is not currently executed as an automated quality gate in CI.
- **Target:** 5.0. Enforce <50ms p95 latency thresholds in GitHub Actions CI.

### Dimension 13: DevOps & Deployment
- **Current Score:** 3.8 / 5.0
- **Evidence:** Verified multi-stage Dockerfile, docker-compose configuration, zero-downtime backup scripts (`scripts/backup_db.py`).
- **Identified Gaps:** Docker Desktop daemon was stopped in local Windows host environment during audit; missing Prometheus metrics export.
- **Target:** 4.8. Start host Docker daemon for live runtime verification and expose `/metrics`.

### Dimension 14: Documentation & Operational Knowledge
- **Current Score:** 4.8 / 5.0
- **Evidence:** 40+ exhaustive technical markdown documents covering API schemas, failure taxonomies, runbooks, and design systems.
- **Identified Gaps:** Lacks formal academic dataset card and research paper preprint.
- **Target:** 5.0. Publish open dataset on Hugging Face and finalize academic research manuscript.
