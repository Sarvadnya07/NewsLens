# NEWSLENS INDIA: REAL-TIME INDIAN MEDIA OBSERVABILITY, CROSS-SOURCE STORY CLUSTERING, AND EVIDENCE-GROUNDED CLAIM SCREENING

---

## 1. Title Page Information

- **Project Title:** NewsLens India — Real-Time Indian Media Observability, Cross-Source Story Clustering, and Evidence-Grounded Claim Screening
- **Tagline:** *See coverage. Examine evidence.*
- **Degree:** Bachelor of Technology (B.Tech) in `[Branch / Computer Science & Engineering — Placeholder]`
- **Academic Year:** `[2025–2026 / Academic Year — Placeholder]`
- **Submitted By:** `[Student Name(s) & Roll Number(s) — Placeholder]`
- **Project Guide:** `[Guide Name & Designation — Placeholder]`
- **Institution:** `[Department Name, College / University Name — Placeholder]`
- **Repository:** `https://github.com/Sarvadnya07/NewsLens` (Reference commit: `761117f8cecdc0e72d7222f3d597f260fc9e3265`)

---

## 2. Certificate Placeholder

> **[BONAFIDE CERTIFICATE — INSTITUTIONAL PLACEHOLDER]**  
> This is to certify that the project report entitled **"NewsLens India: Real-Time Indian Media Observability, Cross-Source Story Clustering, and Evidence-Grounded Claim Screening"** submitted by **`[Student Name(s)]`** (`[Roll No(s)]`) in partial fulfillment of the requirements for the award of the degree of **Bachelor of Technology** is a bonafide record of work carried out under my supervision during `[Academic Year]`.  
>  
> `[Signature of Project Guide]` &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; `[Signature of Head of Department]`  
> `[Guide Name]` &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; `[HOD Name]`

---

## 3. Declaration Placeholder

> **[STUDENT DECLARATION — PLACEHOLDER]**  
> I/We declare that this written submission represents our own engineering implementation and empirical measurements on the **NewsLens India** repository (`Sarvadnya07/NewsLens`), without fabricated metrics, synthetic test passes, or unattributed code. Where external benchmarks (`LIAR`, `IFND`, `Constraint@AAAI`) or libraries are used, they are explicitly cited and scoped.  
>  
> `[Student Signature(s) & Date]`

---

## 4. Acknowledgement Placeholder

> **[ACKNOWLEDGEMENT — PLACEHOLDER]**  
> We express our sincere gratitude to `[Guide Name]`, `[HOD Name]`, and `[Department / Institution Name]` for their guidance and technical feedback. We also acknowledge the open-source maintainers of FastAPI, React, scikit-learn, SQLite FTS5, Cytoscape.js, and the creators of the LIAR benchmark dataset.

---

## 5. Abstract

Digital news consumption in India spans syndicated wire services, national dailies, regional-language outlets, and unverified social-media forwards. Standalone fake-news classifiers frequently misrepresent narrow political text benchmarks as universal factual truth verification. **NewsLens India** resolves this gap through an evidence-first media observability platform integrating multi-source Indian news aggregation (`15` keyless RSS feeds + GDELT 2.0 + optional keyed aggregators), SQLite WAL + FTS5 BM25 search, Story & Topic Intelligence clustering (`StoryIntelligenceEngine` & `TopicIntelligenceEngine`), BM25Plus + FTS5 historical fact-check retrieval (`1.000` MRR on local Indian hoax archive), and a transparent TF-IDF + Logistic Regression linguistic screening model (`liar-tfidf-logreg-v1.0`, `63.07%` official LIAR test accuracy, `0.6720` ROC-AUC) protected by decision-boundary abstention (`margin < 0.15`), `insufficient_signal` zero-vocabulary gating, and explicit US-to-India domain-shift disclosures. All workflows are exposed over a FastAPI backend (`31` OpenAPI paths, RFC-7807 errors, `X-Admin-Session` auth) and a React 19 + TypeScript SPA, backed by `450` passing backend tests, `43` Vitest unit specs, and `15` Playwright E2E checks.

---

## 6. Keywords

Indian Media Observability, Misinformation Screening, SQLite FTS5, BM25Plus, Story Clustering, Syndication Detection, Uncertainty Abstention, FastAPI, React 19.

---

## 7. Table of Contents

1–7. Front Matter & Abstract · 8–14. Introduction, Problem, Objectives, Scope & Existing Limitations · 15. Literature Review · 16–17. Requirements & Hardware/Software Stack · 18–22. Architecture, DFDs, Use Cases & Database Schema · 23–29. Modules, Backend, Frontend, Ingestion, Retrieval & ML Evaluation · 30–31. Security & Deployment · 32–34. Testing, Performance & Results · 35–38. Limitations, Ethics, Future Scope & Conclusion · 39–40. References & Appendix.

---

## 8. Introduction

News verification requires triangulating *provenance* (which outlets originated vs. syndicated a story), *historical evidence* (whether accredited fact-checkers already debunked an identical claim), and *cautious linguistic screening* (flagging stylistic anomalies without pretending an ML classifier is a judge). NewsLens India unifies these layers inside a zero-cost-first web architecture built on Python, FastAPI, SQLite, scikit-learn, and React.

---

## 9. Problem Statement

1. Readers viewing isolated articles cannot easily distinguish independent multi-outlet corroboration from identical PTI/ANI wire syndication.
2. Standard academic fake-news detectors train on non-Indian datasets (e.g., US PolitiFact LIAR) and output uncalibrated binary "True/Fake" labels without uncertainty abstention or domain-shift warnings.
3. Unprotected ingestion dashboards conflate network reachability checks with successful ingestion or fail silently when upstream APIs return HTTP `429` or lack API keys.

---

## 10. Motivation

Providing journalists, students, and citizens with a transparent observatory where ML probabilities are explicitly contextualized by cross-publisher topology, wire attribution, and curated fact-check archives prevents over-reliance on black-box classification scores.

---

## 11. Objectives

1. Aggregate live Indian news across keyless national/regional RSS feeds and GDELT 2.0 with SSRF protection, conditional HTTP `304` caching, and durable rate-gating.
2. Provide sub-10ms FTS5 BM25 full-text search with snippet highlighting and deterministic SHA-256 deduplication.
3. Cluster related stories (`StoryIntelligenceEngine`), detect topic spikes (`TopicIntelligenceEngine`), and export 15-section Investigation Dossiers (JSON/CSV/PDF).
4. Maintain a reproducible, conservative ML screening pipeline (`liar-tfidf-logreg-v1.0`) with abstention thresholds and explicit limitation reporting.
5. Enforce production-grade security (`X-Admin-Session`, constant-time key verification, secret redaction, RFC-7807 errors, `bandit`, `pip-audit`).

---

## 12. Existing System and Its Limitations

Typical student or open-source misinformation tools suffer from: (a) single-classifier prediction without evidence retrieval or multi-publisher clustering, (b) missing abstention on short or out-of-vocabulary non-English text, (c) `LIKE '%query%'` SQL scans failing on multi-word queries (`0.000` MRR vs. FTS5 `0.600` MRR), and (d) leaking API keys or conflating probe health with data ingestion.

---

## 13. Proposed System

NewsLens India couples a modular domain core (`src/`) with a typed REST API (`backend/`) and a 6-workspace React SPA (`frontend/`). Every prediction renders alongside uncertainty margins, influential n-gram attributions, BM25Plus/FTS5 fact-check matches, and interactive Cytoscape coverage clusters.

---

## 14. Scope and Limitations

- **In Scope:** Real-time Indian RSS/GDELT ingestion, SQLite WAL + FTS5 indexing, linguistic screening + uncertainty disclosure, Story/Topic/Dossier V2 analytics, and JSON/CSV/PDF dossier exports.
- **Out of Scope / Limitations:** Automated truth determination, non-English ML classification, persistent Render free-tier storage across container restarts, and multi-worker distributed session state.

---

## 15. Literature Review and Related Work

- **Wang (2017)** introduced the **LIAR** dataset (`12.8k` PolitiFact claims), showing text-only classifiers plateau in the low-`60%` range without speaker/external context.
- **Robertson & Zaragoza (2009)** formalized **BM25 / BM25Plus** ranking for lexical evidence retrieval.
- **Sharma & Garg (2021)** (**IFND**) and **Patwa et al. (2021)** (**Constraint@AAAI-2021**) explored Indian and COVID-19 misinformation benchmarks respectively, though IFND relies on synthetic fake augmentation and academic-only terms while Constraint@AAAI is pandemic-domain-specific.

---

## 16. Requirements Analysis

- **Functional:** Multi-source RSS/API ingestion; multi-axis filtering & FTS5 search; linguistic claim analysis; fact-check retrieval; Cytoscape graph & Story/Topic/Dossier V2 synthesis; JSON/CSV/PDF exports; operator diagnostics & admin session unlock/lock.
- **Non-Functional:** Sub-50ms read API `p95`; fail-closed `401`/`503` admin endpoints in production; zero plaintext credential exposure; full CI/contract parity (`31` OpenAPI paths, `36` TypeScript schemas).

---

## 17. Hardware and Software Requirements

- **Runtime Hardware:** Standard x86_64/ARM64 CPU (no GPU required; ML inference `~5.1 ms`), >= 512 MB RAM (fits Render Free tier).
- **Backend Software:** Python `3.13.9` (local verified) / `3.12.8` (`render.yaml`), FastAPI `0.141.1`, Pydantic `2.10.5`, scikit-learn `1.7.2`, numpy `2.5.2`, pandas `2.3.0`, SQLite 3 (WAL + FTS5), ReportLab.
- **Frontend Software:** Node.js + pnpm, React 19, TypeScript, Vite `8.3.5`, Tailwind CSS `4.3.3`, TanStack Query, Cytoscape.js, Recharts, Vitest `5.0.5`, Playwright `1.64.1`.

---

## 18. System Architecture

NewsLens strictly separates domain logic (`src/`) from HTTP transport (`backend/`) and UI presentation (`frontend/`). Detailed architectural documentation and diagrams reside in [SYSTEM_ARCHITECTURE.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/final_submission/SYSTEM_ARCHITECTURE.md).

---

## 19. Architecture Diagrams

```mermaid
flowchart TB
    Browser["Client Browser"] -->|HTTPS| Vercel["Vercel SPA (React 19 + Vite 8)"]
    Vercel -->|"/api/v1/*"| FastAPI["Render FastAPI API"]
    FastAPI --> Service["NewsLensService + IntegrationManager"]
    Service --> SQLite["SQLite WAL + FTS5"]
    Service --> ML["FakeNewsScreeningModel (TF-IDF + LogReg)"]
    Service --> IR["FactCheckRetriever (BM25Plus + FTS5)"]
    Service --> Intel["Story V2 + Topic + Dossier Engines"]
```

*(See [SYSTEM_ARCHITECTURE.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/final_submission/SYSTEM_ARCHITECTURE.md) for all 8 detailed diagrams.)*

---

## 20. Data-Flow Diagrams

- **Level 0 (Context):** User / Operator <-> NewsLens SPA <-> FastAPI API <-> External RSS/GDELT/Keyed APIs + SQLite + ML Artifacts.
- **Level 1 (Ingestion -> Search -> Analysis):** Feeds -> SSRF/RateGate -> `NormalizedArticle` -> `articles` & `articles_fts` (trigger-synced) -> Story/Topic Engines -> Investigation Dossier / UI.

---

## 21. Use-Case Diagrams

```mermaid
flowchart LR
    Reader(["News Reader / Researcher"]) --> UC1["Browse Top-10 Dashboard & Monitor"]
    Reader --> UC2["Search FTS5 Index (Ctrl+K)"]
    Reader --> UC3["Screen Claim + View Tokens & Fact-Checks"]
    Reader --> UC4["Explore Coverage Graph & Export Dossier"]
    Operator(["System Operator"]) --> UC5["Unlock Admin Session (X-Admin-Key -> Session)"]
    Operator --> UC6["Run 13-Stage Diagnostics & Refresh Feeds"]
```

---

## 22. Database Design and Schema

SQLite schema managed deterministically via `src/storage/migrations.py` (`8` idempotent migrations `001..008`):
- Core tables: `articles`, `articles_fts` (FTS5 virtual table), `article_discoveries`, `source_status`, `fact_check_claims`, `fact_check_claims_fts`, `provider_request_log`, `provider_runtime_state`, `provider_feed_cache`, `ingestion_runs`, `story_clusters`, `story_cluster_articles`, `topics`, `topic_articles`, `topic_story_clusters`, `investigations`, `schema_migrations`.
- Local dev DB (`data/newslens.db`) holds `2,959` articles across `15` publishers; container seed (`deploy/demo_snapshot.db`) holds `2,514` articles and upgrades `007–008` automatically on boot.

---

## 23. Module Descriptions

- `src/ingestion/`: `registry.py` (`23` providers), `rss.py`, `gdelt.py`, `newsdata.py`, `currents.py`, `guardian.py`, `factcheck.py`, `orchestrator.py`, `diagnostics.py`, `rate_limit.py`, `ssrf.py`.
- `src/processing/`: `deduplication.py` (`NewsDeduplicator`).
- `src/search/`: `engine.py` (`ArticleSearchEngine`), `query_parser.py`, `fact_check_search.py`, `hybrid.py`.
- `src/intelligence/`: `story_engine.py`, `topic_engine.py`, `dossier_engine.py`, `pdf_export.py`.
- `src/ml/`: `train.py`, `predict.py`, `audit.py`, `evaluate.py`.
- `src/storage/`: `database.py`, `migrations.py`.
- `backend/`: `main.py`, `api/routes/{admin,analysis,articles,coverage,dashboard,evidence,health,ingestion,integrations,methodology}.py`, `schemas/`.

---

## 24. Backend Implementation

FastAPI (`backend/main.py`) mounts `10` versioned routers under `/api/v1` (`31` OpenAPI paths, `33` documented operations), enforcing global RFC-7807 `application/problem+json` exception handlers, security response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`), sliding-window rate limiting, and single-flight refresh guards.

---

## 25. Frontend Implementation

React 19 + TypeScript SPA (`frontend/src/`) uses React Router v7 with `React.lazy` route splitting (`App.tsx`), TanStack Query caching, Recharts (`MethodologyPage`), Cytoscape (`EvidenceCoveragePage`), and an in-memory-only `X-Admin-Session` Axios interceptor (`services/api.ts`).

---

## 26. News Ingestion Methodology

Supports 15 active keyless Indian RSS feeds (EN/HI/MR/BN), GDELT 2.0 (15s/5s durable `RateGate`, circuit breaker on HTTP `429`), and optional keyed APIs (`NewsData`, `Currents`, `Guardian`, `Google Fact Check`). Remediation in `761117f` ensures probes (`is_ingestion=False`) never advance `last_success_at` (`last_successful_refresh_at`).

---

## 27. Text Processing and Retrieval Methodology

`clean_text()` normalizes Unicode (`NFKD`), strips HTML/URLs, and lowercases. `ArticleSearchEngine` converts user queries into safe FTS5 BM25 queries weighted `(10.0, 3.0, 2.0)`. `FactCheckRetriever` ranks curated Indian claims via `BM25Plus` (`0.24 ms p95`, `1.000` MRR on 8 claims, `0%` false matches on distractors).

---

## 28. ML Model Methodology

TF-IDF (`word`, `(1,2)` n-grams, `10,000` vocab, `sublinear_tf=True`) + `LogisticRegression(C=1.0, class_weight="balanced", random_state=42)` loaded with SHA-256 manifest verification (`models/manifest.json`) and abstention thresholds (`<2` tokens -> `short_input`; `X.nnz == 0` -> `insufficient_signal`; `|p1 - p0| < 0.15` -> `is_uncertain`).

---

## 29. Model Training and Evaluation

Reproducible audit (`src/ml/audit.py`, `src/ml/evaluate.py`):
- **Official Test (`n = 1,278`, deduplicated against train):** Accuracy `63.07%` (`95% CI [60.56%, 65.65%]`), Balanced Accuracy `62.72%`, Macro F1 `0.6262`, MCC `0.2531`, ROC-AUC `0.6720`, PR-AUC `0.7172`, Brier `0.2260`, ECE `0.0511`.
- **64-Candidate Benchmark & 6-Class Experiment:** Validation gains for `char_wb` (`63.51%`) dropped on official test (`61.42%`, `McNemar p = 0.2062`) and weakened regional non-ASCII `insufficient_signal` protection (`34.85%` vs. `52.01%`), justifying retention of `liar-tfidf-logreg-v1.0`. *(See [ML_MODEL_EVALUATION.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/final_submission/ML_MODEL_EVALUATION.md).)*

---

## 30. Security Implementation

- Constant-time `hmac.compare_digest` verification of `ADMIN_API_KEY`, exchanged via `POST /api/v1/admin/session` for a `900s` in-memory `X-Admin-Session` token (revoked via `DELETE /api/v1/admin/session`).
- SSRF private-IP/loopback blocking (`src/ingestion/ssrf.py`), secret redaction (`redact_secret`, `sanitize_text`), parameterized SQLite queries, `0` Bandit Medium/High findings, and `0` `pip-audit` CVEs.

---

## 31. Deployment Architecture

- **Frontend (`frontend/vercel.json`, `vite.config.ts`):** Hosted on Vercel (`https://news-lens-opal.vercel.app`) with build-time HTTPS enforcement on `VITE_API_BASE_URL`.
- **Backend (`render.yaml`, `Dockerfile`):** Hosted on Render Free (`https://newslens-api-w81u.onrender.com`), booting via `scripts/prepare_demo_db.py && uvicorn backend.main:app`, seeding ephemeral `/tmp/newslens.db` from `deploy/demo_snapshot.db`, and enabling keyless Indian RSS + GDELT (`"true"`).

---

## 32. Testing Strategy and Test Results

- **Backend:** `450 passed, 4 skipped` (`pytest tests/ -q`), `ruff check/format` (`320` files), `mypy` (`71` files, `0` errors), `bandit` (`0` Med/High), `pip-audit` (`0` CVEs).
- **Frontend & Contracts:** `oxlint` (`0` errors), `tsc -b && vite build`, `vitest` (`43/43`), Playwright E2E (`15/15`), OpenAPI (`31` paths) & TypeScript (`36` schemas) parity passing. *(See [TESTING_AND_RESULTS.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/final_submission/TESTING_AND_RESULTS.md).)*

---

## 33. Performance Evaluation

Targeted optimizations in Milestone F delivered:
- `DatabaseManager.check_fts_integrity`: `950.06 ms -> 24.83 ms` (`38.3x` faster)
- `IntegrationManager.get_all_provider_statuses`: `130.20 ms -> 2.13 ms` (`61.1x` faster)
- `StoryIntelligenceEngine.build_story_clusters(250)`: `1,483.68 ms -> 96.01 ms` (`15.5x` faster)
- `FakeNewsScreeningModel.predict`: `5.06 ms` warm (`198.7 ms` cold load, `4.3 MB` traced peak).

---

## 34. Results and Discussion

Live cloud verification confirmed Vercel (`200 OK`) and Render `https://newslens-api-w81u.onrender.com` (`200 OK` across `/health`, `/health/ready`, `/dashboard/summary` with `2,514` articles, `/integrations` with exact 23-provider partition, CORS, and `401` fail-closed auth), while isolated local ingestion confirmed live RSS fetching (`100` unique articles across `toi_national`, `the_hindu_national`, `pib_english`) and durable GDELT `429`/timeout resilience.

---

## 35. Limitations

US-political LIAR domain shift (`no Indian-news accuracy claimed`), `52.01%` regional non-ASCII `insufficient_signal`, ephemeral `/tmp/newslens.db` on Render Free restarts, in-memory admin session store, small `8`-claim local fact-check archive, and offline local Docker daemon boundary.

---

## 36. Ethical Considerations

Strict non-oracle UX framing, conservative abstention thresholds, transparent attribution of syndicated wire agencies (`PTI`/`ANI`), zero secret storage in browser `localStorage`, and refusal to fabricate benchmark metrics or Indian accuracy claims.

---

## 37. Future Scope

1. Persistent managed storage (e.g., PostgreSQL / LibSQL or persistent volume) to retain live ingested history across container sleeps.
2. Curated, multi-annotator verified Indian-news evaluation benchmark (with documented inter-annotator agreement) and multilingual/indic transformer screening.
3. Optional Redis-backed admin session & rate-limiter store for multi-worker horizontal scaling.

---

## 38. Conclusion

NewsLens India demonstrates a complete, security-hardened, performance-optimized, and academically honest media observability platform that pairs multi-source Indian news aggregation and FTS5 retrieval with calibrated, abstention-aware linguistic screening.

---

## 39. References

*(See [REFERENCES.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/final_submission/REFERENCES.md) for full bibliography.)*

---

## 40. Appendix

- [FEATURE_COMPLETION_MATRIX.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/quality/FEATURE_COMPLETION_MATRIX.md)
- [MODEL_BASELINE_REPORT.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/ml/MODEL_BASELINE_REPORT.md) & [MODEL_COMPARISON_REPORT.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/ml/MODEL_COMPARISON_REPORT.md)
- [PERFORMANCE_BENCHMARK_REPORT.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/quality/PERFORMANCE_BENCHMARK_REPORT.md)
- [PROVIDER_RELIABILITY_REMEDIATION.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/deployment/PROVIDER_RELIABILITY_REMEDIATION.md)
