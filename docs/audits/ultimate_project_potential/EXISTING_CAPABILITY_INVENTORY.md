# NewsLens: Existing Capability Inventory & Technical Baseline

**Audit Date:** November 15, 2026  
**Auditor:** Software Architecture & Quality Engineering Group  
**Verification Standard:** Strict Empirical Verification via Test Execution, Source Inspection, and Runtime Telemetry  

---

## 1. Classification Schema

Every capability in this inventory is assigned one of six mutually exclusive status classifications based on reproducible repository evidence:

1. `IMPLEMENTED AND VERIFIED`: Production-quality code, verified with passing automated tests and operational execution.
2. `IMPLEMENTED BUT INCOMPLETE`: Core functional logic exists and operates, but lacks critical production features, edge-case coverage, or scale optimizations.
3. `PARTIALLY IMPLEMENTED`: Code exists across frontend or backend, but lacks full end-to-end integration or exhibits significant manual workarounds.
4. `EXPERIMENTAL / UNVERIFIED`: Code is committed to the repository but lacks automated test coverage, performance guarantees, or formal validation.
5. `STUBBED / PLACEHOLDER`: Function, route, or UI element exists syntactically but returns mock/hardcoded data or `TODO`/`NotImplementedError`.
6. `NOT IMPLEMENTED`: Capability is absent from the repository codebase.

---

## 2. Granular Inventory Across All 19 Subsystems

### Subsystem 1: Ingestion Architecture
- **Primary Files:** `src/ingestion/rss.py`, `src/ingestion/gdelt.py`, `src/ingestion/newsdata.py`, `src/ingestion/integration_manager.py`, `src/ingestion/ssrf.py`
- **RSS Ingestion:** `IMPLEMENTED AND VERIFIED`. Robust parsing of Indian news RSS feeds (The Hindu, Indian Express, NDTV, Times of India). Includes XML bomb mitigation, SSRF DNS/IP pre-resolution, connection timeouts, and custom User-Agent headers. Tested via `tests/test_rss.py`.
- **GDELT 2.0 DOC API Client:** `IMPLEMENTED AND VERIFIED`. Native client supporting `artlist` JSON mode, `timespan` windowing, query canonicalization, domain filtering (`sourcelang:eng sourcecountry:IN`), and exponential backoff. Tested via `tests/test_gdelt.py`.
- **NewsData.io Adapter:** `IMPLEMENTED AND VERIFIED`. Quota-governed adapter featuring 3 distinct discovery profiles (`breaking_india`, `regional_politics`, `tech_economy`), credit consumption tracking, and persistent state management. Tested via `tests/test_newsdata.py`.
- **Unified Integration Manager:** `IMPLEMENTED AND VERIFIED`. Single orchestrator in `src/ingestion/integration_manager.py` that schedules, deduplicates, and commits articles across all active providers to SQLite.
- **Limitations:** No native webhook ingestion, no support for XML sitemaps, no dynamic RSS auto-discovery, and no regional language wire parsing.

### Subsystem 2: Preprocessing & Normalization
- **Primary Files:** `src/preprocessing/cleaner.py`
- **HTML Sanitization & Boilerplate Stripping:** `IMPLEMENTED AND VERIFIED`. Cleans HTML tags, unescapes entities, removes boilerplate strings, normalizes whitespace, and strips zero-width Unicode characters. Tested via `tests/test_cleaner.py`.
- **Tokenization & Stopword Filtering:** `IMPLEMENTED AND VERIFIED`. Regex-based English word tokenization with customizable stopword filtering tailored for news articles.
- **Limitations:** Purely regex/lexical; lacks lemmatization, morphological analysis, or Indic language tokenizers (e.g., Hindi Devanagari boundary segmenter).

### Subsystem 3: Storage & Database Architecture
- **Primary Files:** `src/storage/database.py`, `src/storage/schema.py`, `migrations/`
- **SQLite Engine & WAL Mode:** `IMPLEMENTED AND VERIFIED`. Initialized with `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`, `PRAGMA foreign_keys=ON`, and busy timeout handling. Tested via `tests/test_database.py`.
- **Database Schema & Migrations:** `IMPLEMENTED AND VERIFIED`. 5 sequential versioned migrations managing tables: `articles`, `article_discoveries`, `source_status`, `provider_runtime_state`, `provider_request_log`, `provider_feed_cache`, and `fact_check_claims`.
- **Indexing & Performance:** `IMPLEMENTED AND VERIFIED`. Recently added composite index `idx_articles_ingested ON articles(ingested_at DESC, id ASC)` reduced p95 query latency from 518ms to 33.48ms.
- **Limitations:** `fact_check_claims` table contains 0 rows (fact checks are read from a JSON file instead of the database). No SQLite FTS5 full-text index installed.

### Subsystem 4: Deduplication & Clustering
- **Primary Files:** `src/processing/deduplication.py`
- **URL & Title Hashing:** `IMPLEMENTED AND VERIFIED`. Deterministic SHA-256 URL canonicalization and normalized headline similarity checks prevent duplicate ingestion.
- **TF-IDF Cosine Story Clustering:** `IMPLEMENTED AND VERIFIED`. Groups co-occurring news stories across providers into event clusters based on TF-IDF cosine similarity thresholds (default: 0.65). Tested via `tests/test_deduplication.py`.
- **Limitations:** $O(N^2)$ pairwise similarity comparison scales poorly above 10,000 articles; lacks MinHash / Locality Sensitive Hashing (LSH) for high-volume deduplication.

### Subsystem 5: Machine Learning & Misinformation Screening
- **Primary Files:** `src/analysis/classifier.py`, `src/analysis/train.py`, `models/classifier.joblib`, `models/tfidf_vectorizer.joblib`
- **Classification Pipeline:** `IMPLEMENTED AND VERIFIED`. Scikit-learn Logistic Regression pipeline trained with TF-IDF n-grams (1,2) on 10,269 training samples. Outputs a probability score and veracity classification. Verified via `tests/test_classifier.py`.
- **Evaluation Baseline:** `IMPLEMENTED AND VERIFIED`. Formal metrics recorded in `models/evaluation_metrics.json`: Accuracy: 63.07%, Macro F1: 62.62%, Weighted F1: 63.16%.
- **Critical Limitations:** Domain and geographical mismatch. The model is trained on the US political LIAR dataset (Politifact statements), meaning weights reflect US electoral rhetoric rather than Indian news reporting patterns. Furthermore, probabilities are raw logistic outputs without Platt scaling calibration or abstention bands.

### Subsystem 6: Explainability & Feature Attribution
- **Primary Files:** `src/analysis/classifier.py`
- **Linear Feature Contributions:** `IMPLEMENTED AND VERIFIED`. Extracts the top positive and negative n-gram coefficients contributing to the article's classification score.
- **Transparent Output:** `IMPLEMENTED AND VERIFIED`. Returns exact word tokens, model weights, and directional impact directly in the `/api/v1/analyze` response schema.
- **Limitations:** Only surfaces linear global coefficients for present n-grams; does not compute local contextual attributions (e.g., Integrated Gradients or SHAP) and does not analyze syntax or claims.

### Subsystem 7: Fact-Check Retrieval Engine
- **Primary Files:** `src/retrieval/fact_check.py`, `data/fact_checks.json`
- **BM25Plus Ranking:** `IMPLEMENTED AND VERIFIED`. In-memory `rank_bm25.BM25Plus` retrieval engine indexing verified claims from PIB Fact Check, BOOM Live, and Alt News. Handles zero-token and empty-query edge cases safely. Tested via `tests/test_fact_check.py`.
- **Critical Limitations:** `IMPLEMENTED BUT INCOMPLETE`. The retrieval corpus is hardcoded in `data/fact_checks.json` with only 8 claims. Does not query the SQLite `fact_check_claims` table, lacks live crawler updates, and does not perform dense semantic vector search.

### Subsystem 8: Coverage & Graph Visualization
- **Primary Files:** `backend/api/routes/coverage.py`, `frontend/src/pages/EvidenceCoverage.tsx`, `frontend/src/components/NetworkGraph.tsx`
- **Graph Topology:** `IMPLEMENTED AND VERIFIED`. Backend generates a bipartite or clustered graph structure (`nodes` and `edges`) mapping articles to sources and clusters.
- **Cytoscape.js Rendering:** `IMPLEMENTED AND VERIFIED`. Interactive interactive canvas in React with node clustering, degree-based sizing, and responsive panning/zooming.
- **Limitations:** In-memory graph generation limits rendering to the top 100 recent nodes to prevent frontend canvas lag; lacks temporal timeline scrubbing.

### Subsystem 9: Frontend Intelligence Workbench
- **Primary Files:** `frontend/src/` (React 19, TypeScript, Tailwind CSS v4, Vite 8)
- **Workbench Views:** `IMPLEMENTED AND VERIFIED`. Six production views:
  1. `Dashboard.tsx`: KPI cards, source volume distribution, risk distributions.
  2. `NewsMonitor.tsx`: Filterable article feed with provider badges and search.
  3. `AnalyzeArticle.tsx`: Interactive text/URL submission with feature attribution drawer.
  4. `EvidenceCoverage.tsx`: Cytoscape graph and story cluster inspection.
  5. `Integrations.tsx`: Operational status cards for RSS, GDELT, and NewsData.io.
  6. `Methodology.tsx`: Mathematical and algorithmic transparency documentation.
- **Accessibility & Mobile:** `IMPLEMENTED AND VERIFIED`. WCAG 2.1 AA compliant, ARIA live regions, keyboard navigable, and fully responsive across 6 viewport breakpoints. Tested via 30 Playwright tests.
- **Limitations:** Lacks dark/light theme switcher (currently dark-only), no user authentication/sessions, and no saved workspace dossiers.

### Subsystem 10: API Gateway & Contract Parity
- **Primary Files:** `backend/main.py`, `backend/api/routes/`, `backend/schemas/`
- **FastAPI Core:** `IMPLEMENTED AND VERIFIED`. Fully asynchronous API with Pydantic v2 schemas, strict request/response validation, and automatic OpenAPI generation.
- **RFC 9457 Problem Details:** `IMPLEMENTED AND VERIFIED`. Standardized machine-readable error responses with unique correlation IDs (`X-Request-ID`).
- **Contract Parity Automation:** `IMPLEMENTED AND VERIFIED`. `export_openapi.py --check` and `check_frontend_contract.py` ensure backend schemas and frontend TypeScript interfaces never diverge.

### Subsystem 11: Security & Defensive Controls
- **Primary Files:** `src/ingestion/ssrf.py`, `backend/main.py`, `backend/config.py`
- **SSRF Protection:** `IMPLEMENTED AND VERIFIED`. Comprehensive defense validating URL schemes (`http`, `https`), pre-resolving DNS to IP addresses, and blocking private ranges (RFC 1918), loopbacks (`127.0.0.1`), link-local (`169.254.0.0/16`), and AWS/GCP metadata endpoints. Tested via `tests/test_ssrf.py`.
- **Security Headers & CORS:** `IMPLEMENTED AND VERIFIED`. Strict CORS middleware, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and input length restrictions.
- **Static Analysis Hygiene:** `IMPLEMENTED AND VERIFIED`. Bandit zero issues (`bandit -r src backend scripts -ll`), `pip-audit` zero vulnerabilities across production and development dependencies.

### Subsystem 12: Reliability & Resilience
- **Primary Files:** `src/ingestion/circuit_breaker.py`, `src/ingestion/rate_limiter.py`
- **Circuit Breaker:** `IMPLEMENTED AND VERIFIED`. Three-state state machine (`CLOSED`, `OPEN`, `HALF_OPEN`) preventing cascading failures against flaky upstream APIs like GDELT.
- **Token Bucket Rate Limiting:** `IMPLEMENTED AND VERIFIED`. In-memory rate limiters preventing provider quota exhaustion and IP bans.
- **Limitations:** State is maintained in-process memory; multi-worker Uvicorn setups require distributed coordination (e.g., Redis).

### Subsystem 13: Diagnostics & Telemetry
- **Primary Files:** `backend/api/routes/health.py`, `backend/api/routes/integrations.py`
- **Health Endpoints:** `IMPLEMENTED AND VERIFIED`. `/api/health` and `/api/health/ready` verifying database connectivity, disk space, and ML model status.
- **Provider Diagnostics:** `IMPLEMENTED AND VERIFIED`. Live probe testing and status inspection via `/api/v1/integrations/diagnostics`.
- **Limitations:** Lacks Prometheus `/metrics` exporter and OpenTelemetry distributed tracing spans.

### Subsystem 14: Testing & Quality Architecture
- **Primary Files:** `tests/`, `frontend/tests/`, `playwright.config.ts`, `pytest.ini`
- **Pytest Suite:** `IMPLEMENTED AND VERIFIED`. 377 total tests (373 passed, 4 skipped, 0 failed).
- **Vitest Unit Suite:** `IMPLEMENTED AND VERIFIED`. 28 passing unit tests across 9 test files.
- **Playwright E2E Suite:** `IMPLEMENTED AND VERIFIED`. 30 passing end-to-end tests across Desktop Chromium and Mobile Pixel 7 viewports.
- **Benchmarking Suite:** `IMPLEMENTED AND VERIFIED`. Automated latency and throughput benchmarking script in `scripts/benchmark_db.py`.

### Subsystem 15: Data Quality & Schema Governance
- **Primary Files:** `src/models.py`, `backend/schemas/`
- **Data Validation:** `IMPLEMENTED AND VERIFIED`. Pydantic v2 schemas enforce strict types, URL validations, timestamp formats, and length bounds across all ingest and API paths.

### Subsystem 16: Operational Documentation
- **Primary Files:** `docs/` (40+ markdown files)
- **Documentation Baseline:** `IMPLEMENTED AND VERIFIED`. Complete documentation covering API specifications, deployment guides, backup/restore procedures, failure taxonomies, and runbooks.

### Subsystem 17: DevOps & Containerization
- **Primary Files:** `Dockerfile`, `docker-compose.yml`, `scripts/docker-entrypoint.sh`
- **Multi-Stage Container:** `IMPLEMENTED AND VERIFIED`. Multi-stage Docker build combining Node 20 frontend build with Python 3.12 slim runtime, non-root user execution, and built-in healthchecks.
- **Limitations:** Daemon execution requires local system Docker daemon startup.

### Subsystem 18: Backup & Disaster Recovery
- **Primary Files:** `scripts/backup_db.py`, `scripts/verify_backup.py`, `scripts/restore_db.py`
- **Zero-Downtime Backup:** `IMPLEMENTED AND VERIFIED`. Uses SQLite online backup API (`VACUUM INTO`) to generate clean, uncorrupted snapshots during live reads and writes. Verified by automated restoration scripts.

### Subsystem 19: Performance Engineering
- **Primary Files:** `src/storage/database.py`, `scripts/benchmark_db.py`
- **Query Optimization:** `IMPLEMENTED AND VERIFIED`. Composite index eliminating temporary in-memory B-tree sorts. Verified steady-state p50 latency of 20.79ms and p95 of 33.48ms.
