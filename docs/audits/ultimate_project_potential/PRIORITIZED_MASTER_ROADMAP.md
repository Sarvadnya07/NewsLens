# NewsLens: Prioritized Master Roadmap (Phases 0 through 6)

**Audit Date:** November 15, 2026  
**Auditor:** Technical Steering Committee & Product Delivery Team  
**Delivery Framework:** Phased, Test-Driven Milestones with Strict Regression Gates  

---

## 1. Roadmap Architecture Overview

```
Phase 0: Baseline Hardening & Release Gate Closure (Immediate)
  │
  ▼
Phase 1: High-ROI Search & Epistemic Calibration (Weeks 1–2)
  │
  ▼
Phase 2: Ingestion Expansion & Live Fact-Check Sync (Weeks 3–4)
  │
  ▼
Phase 3: Hybrid Dense Retrieval & Indic Multilingual Core (Weeks 5–8)
  │
  ▼
Phase 4: Intelligence Workbench & Case Dossiers (Weeks 9–12)
  │
  ▼
Phase 5: Scale, Observability & Enterprise Security (Weeks 13–16)
  │
  ▼
Phase 6: Academic Benchmark & Open-Source Community Release (Weeks 17–20)
```

---

## 2. Granular Phase Specifications

### Phase 0: Baseline Hardening & Release Gate Closure (Current Milestone)
- **Primary Objective:** Ensure zero open regression bugs, verify container runtime in active environments, and lock current release baseline.
- **Milestones:**
  - M0.1: Maintain 100% passing status across all 377 Pytest backend tests, 28 Vitest unit tests, and 30 Playwright E2E browser tests.
  - M0.2: Lock contract parity checking scripts (`export_openapi.py --check`, `check_frontend_contract.py`).
  - M0.3: Document container daemon startup prerequisites for Windows/Linux host environments.
- **Effort:** 1 Day (Completed & Verified)
- **Acceptance Criteria:** Clean git working tree, all linters exit code 0, Bandit 0 findings.

---

### Phase 1: High-ROI Search Evolution & Epistemic Calibration (Weeks 1–2)
- **Primary Objective:** Deliver immediate 10x search speedup and eliminate artificial classification certainty.
- **Milestones:**
  - M1.1: **SQLite FTS5 Integration:** Create `articles_fts` virtual table with BM25 keyword matching and ranking. Replace slow `LIKE` scans in `/api/v1/articles`.
  - M1.2: **Platt Scaling Calibration:** Apply `CalibratedClassifierCV` to `models/classifier.joblib`. Output calibrated probabilities.
  - M1.3: **Explicit Abstention Band:** Introduce `INSUFFICIENT_SIGNAL` verdict when probability falls between 0.35 and 0.65 or OOV ratio exceeds 40%.
  - M1.4: **CSV / JSON-LD Dossier Export:** Add client-side export utility with CSV injection escaping.
- **Dependencies:** None; uses existing Scikit-Learn and SQLite libraries.
- **Effort:** 2 Weeks (Small/Medium batch)
- **Acceptance Criteria:** Full-text search latency <10ms for 5,000 articles; calibration verified with Brier score reduction.

---

### Phase 2: Ingestion Expansion & Live Fact-Check Watchdogs (Weeks 3–4)
- **Primary Objective:** Break free of static fact-check limits and capture official Indian government communiqués.
- **Milestones:**
  - M2.1: **PIB Ingestion Adapter:** Build `src/ingestion/pib.py` pulling official press releases and PIB Fact Check alerts.
  - M2.2: **Database Fact-Check Table Sync:** Populate and continuously synchronize the SQLite `fact_check_claims` table from live RSS feeds of PIB, BOOM Live, and Alt News.
  - M2.3: **Trafilatura Body Extraction:** Integrate clean article body extraction during ingestion for incomplete RSS wire stubs.
  - M2.4: **Pre-Resolved Socket Pinning (SSRF Hardening):** Eliminate DNS rebinding TOCTOU risk in `src/ingestion/ssrf.py`.
- **Dependencies:** `trafilatura`, `feedparser`, `httpx`
- **Effort:** 2 Weeks
- **Acceptance Criteria:** `fact_check_claims` table dynamically holds >500 verified claims; zero SSRF bypass vulnerabilities.

---

### Phase 3: Hybrid Dense Retrieval & Indic Multilingual Foundation (Weeks 5–8)
- **Primary Objective:** Enable semantic claim matching and regional Indian language processing without heavy GPUs.
- **Milestones:**
  - M3.1: **FastText Language Identification (LID-176):** Automatically tag incoming articles with detected ISO-639 language code in <0.5ms.
  - M3.2: **Local CPU Dense Embeddings:** Deploy `fastembed` with `bge-small-en-v1.5` (<70MB footprint) for fact-check claims and article titles.
  - M3.3: **Reciprocal Rank Fusion (RRF):** Combine BM25Plus and cosine dense vector rankings in `src/retrieval/fact_check.py`.
  - M3.4: **Aksharamukhi Transliteration:** Convert Romanized Indic text (Hinglish) to Devanagari script for dictionary matching.
- **Dependencies:** `fasttext-wheel`, `fastembed`, `aksharamukhi`
- **Effort:** 4 Weeks
- **Acceptance Criteria:** Paraphrased claims retrieve correct fact-checks with >85% Top-3 Recall; non-English articles properly routed.

---

### Phase 4: Intelligence Workbench & Case Management (Weeks 9–12)
- **Primary Objective:** Transform NewsLens from a monitoring scanner into a full investigative case-management platform.
- **Milestones:**
  - M4.1: **Persistent Investigative Dossiers:** Implement `/api/v1/dossiers` REST API and UI workspace for saving articles, notes, and evidence.
  - M4.2: **Syndication Lineage Trees:** Identify wire originators (PTI/ANI) and visualize republishing cascades in Cytoscape.js.
  - M4.3: **Temporal Timeline Scrubber:** Add playback slider to `EvidenceCoverage.tsx` for temporal cluster propagation tracking.
  - M4.4: **Indian Entity Recognition (NER):** Extract states, districts, and ministries using lightweight `spacy` model.
- **Dependencies:** `spacy`, SQLite relational tables, React state
- **Effort:** 4 Weeks
- **Acceptance Criteria:** Analysts can save, search, and export multi-article dossiers with full cryptographic hash verification.

---

### Phase 5: Production Scale, Observability & Enterprise Security (Weeks 13–16)
- **Primary Objective:** Prepare NewsLens for multi-user organizational deployment and enterprise observability.
- **Milestones:**
  - M5.1: **Prometheus Exporter:** Expose `/metrics` route instrumenting API latencies, queue depths, and provider health.
  - M5.2: **API Key & Bearer Token Authentication:** Protect administrative endpoints with RBAC.
  - M5.3: **Automated Backup Scheduling:** Nightly zero-downtime `VACUUM INTO` snapshots with automated `PRAGMA integrity_check`.
  - M5.4: **PostgreSQL + pgvector Adapter (Optional):** Provide configuration flag to switch storage layer from SQLite to PostgreSQL for multi-tenant high-concurrency installs.
- **Dependencies:** `prometheus-fastapi-instrumentator`, `psycopg` (optional)
- **Effort:** 4 Weeks
- **Acceptance Criteria:** Zero downtime during live backups; Prometheus metrics scraped successfully by Grafana.

---

### Phase 6: Open-Source Ecosystem & Academic Publication (Weeks 17–20)
- **Primary Objective:** Publish academic benchmark dataset, release research preprints, and foster community contributions.
- **Milestones:**
  - M6.1: **Open Indian News Benchmark Release:** Publish `IN-FactBench-2026` dataset on Hugging Face with complete metadata card.
  - M6.2: **Academic Research Preprint:** Finalize manuscript on *"Cross-Source Syndication and Narrative Divergence in Indian Digital News"*.
  - M6.3: **One-Click Reproducibility Docker Image:** Distribute pre-configured Docker image capable of reproducing all paper benchmarks in <5 minutes.
- **Dependencies:** Curated research data
- **Effort:** 4 Weeks
- **Acceptance Criteria:** Public GitHub repository release with complete documentation, dataset card, and reproducible scripts.
