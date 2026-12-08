# NewsLens India — Project Quality Baseline (All Subsystems)

**Milestone:** E — Application Metrics (`Sections 3.1, 3.3–3.8`)  
**Measurement Date:** 2026-12-09  
**Branch:** `docs/milestone-e-application-metrics`  
**Machine-Readable Evidence:** [subsystem_metrics.json](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/quality/subsystem_metrics.json), [evaluate_search_quality.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/scripts/evaluate_search_quality.py), [benchmark_search.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/scripts/benchmark_search.py)

Every metric below follows the required audit template: **definition, measurement method, dataset/sample size, date, observed value, and known limitations**.

---

## 1. News Ingestion (`Section 3.1`)

- **Method:** Queried `data/newslens.db` (`ingestion_runs`, `source_status`, `provider_request_log`, `article_discoveries`, `articles`) and inspected `IntegrationManager.get_all_provider_statuses()` on `2026-12-09`.

| Metric | Definition / Method | Sample | Observed Value | Limitation / Note |
|---|---|---:|---:|---|
| **Provider Registry Composition** | Disabled vs Unconfigured vs Failed vs Rate-Limited vs Operational | `23` providers | `15` operational (`RSS`), `1` rate-limited (`GDELT HTTP 429`), `3` configured/untested (`currents_api`, `newsdata_io`, `google_fact_check`), `4` disabled (`guardian`, `nyt`, `brave_search`, `deccan_herald_national`) | Live env keys vary per deployment host |
| **`source_status` Table Outcomes** | Persisted per-feed / per-provider last refresh state | `20` feeds | `15` `success`, `2` `rate_limited`, `1` `empty_or_failed`, `1` `no_results`, `1` `disabled` | Reflects snapshot at last refresh |
| **Provider Request Log (`HTTP 429` & Timeouts)** | Logged upstream API probes | `3` logged calls | `0` timeouts, `0` HTTP 429 in request log (`200: 1`, `None: 2`), GDELT `source_status` shows HTTP `429` (`11,065 ms` latency); `mean_latency = 417.25 ms` | Small live log sample (`n=3`) |
| **Per-Source Fetch Latency (`source_status`)** | `last_latency_ms` across RSS & API refreshes | `18` timed sources | `p50 = 820.75 ms`, `mean = 1,451.54 ms`, `p95 = 3,826.34 ms` | External upstream network bound |
| **Latest Persisted Ingestion Run** | `ingestion_runs` (`execution_id=16c38c...`) | `1` run (`api` trigger) | `status = partial_success`, `received = 607`, `inserted = 39` (`6.4%` net new), `duration = 34.0s` | Single recorded run after Migration 008 |
| **Articles Retained vs Discoveries** | Total unique rows in `articles` vs `article_discoveries` | Full DB (`2,959` articles) | `2,959` unique articles, `3,586` discoveries (`1.212x` discovery ratio -> `627` re-discoveries absorbed) | — |
| **Required-Field Invalid Rate** | Missing `title`, `url`, or `publisher` | `2,959` articles | `0` (`0.00%`) | Validated by Pydantic ingestion pipeline |
| **Freshness Lag (`ingested_at - published_at`)** | Hours elapsed between publication and ingestion | `2,899` timestamped rows | `p10 = 1.28 h`, `median = 10.26 h`, `mean = 28.38 h`, `p90 = 98.63 h`, `p95 = 128.53 h` | RSS feed backlog includes multi-day archives |
| **Publisher & Language Coverage** | Distinct publishers and ISO languages in `articles` | `2,959` articles | `15` active publishers (`IN` = `100%`), `en = 2,647` (`89.46%`), `hi = 201`, `mr = 64`, `bn = 47` | Top 3 publishers account for `67.1%` of corpus (`1,985 / 2,959`) |

---

## 2. Story & Coverage Clustering (`Section 3.3`)

- **Method:** Executed `NewsDeduplicator(similar_threshold=0.55)` and `StoryIntelligenceEngine()` over the most recent `250`-article window of `data/newslens.db` on `2026-12-09`.

| Metric | Measurement Scope | Observed Value |
|---|---|---:|
| **`NewsDeduplicator` Window Execution (`n=250`)** | `threshold >= 0.55` | `17.93 ms`, `248` clusters (`2` multi-article clusters grouping `4` articles, `2` `similar_coverage` edges) |
| **`StoryIntelligenceEngine` Execution (`n=250`)** | Story V2 multi-feature similarity (`threshold=0.35`) | `1,570.50 ms` (`1.57s`), `230` story clusters (`2` multi-article stories grouping `22` articles, `1` multi-publisher story) |
| **Story Cluster Size Distribution (`n=230` clusters)** | Article count per story | `min = 1`, `median = 1.0`, `mean = 1.087`, `p90 = 1.0`, `max = 20` |
| **Persisted DB Story Intelligence State** | `story_clusters` / `story_cluster_articles` in `data/newslens.db` | `196` clusters across `200` clustered article memberships (`1` dossier stored) |
| **Relationship Classification Breakdown (`20` non-primary links)** | `StoryIntelligenceEngine` edge types | `19` `confirmed_duplicate`, `1` `probable_syndication`; confidence `min = 0.65`, `median = 1.00`, `mean = 0.9825`, `max = 1.00` |

*Honest Limitation:* Pairwise clustering precision/recall against a human-annotated multi-publisher event ground truth was **not computed** because no externally labeled story-linkage test set exists in the repository; only empirical cluster statistics, syndication confidence distributions, and execution cost are reported.

---

## 3. Topic Extraction & Full-Text Search (`Section 3.4`)

### 3.1 Topic Intelligence (`TopicIntelligenceEngine` on `n = 250` recent window)

- **Extracted Topics:** `60` topics in `126.48 ms`
- **Article Coverage Rate:** `161 / 250` (`64.40%` of recent articles linked to `>= 1` extracted topic; `35.60%` ungrouped/zero-topic tail)
- **Mean Articles per Topic:** `5.28` (`emerging_candidates = 20`, `spikes_flagged = 0` in snapshot window; `spike_ratio median = 1.0`, `max = 20.0`)
- *Limitation:* Topic coherence & extraction precision/recall vs human-annotated labels are unmeasured due to lack of labeled Indian topic ground truth.

### 3.2 Article Search Retrieval Quality & Latency (`evaluate_search_quality.py` & `benchmark_search.py`)

Measured on `2,959` articles in `data/newslens.db` against `tests/data/search_eval_queries.json` (`n = 5` annotated article queries) and `benchmark_search.py --queries 40`:

| Retrieval Engine | Sample / Queries | MRR | P@1 | P@3 | P@5 | Recall@5 | nDCG@5 | Zero-Result Rate | Search Latency (`p50 / p95 / p99`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **SQL `LIKE` Wildcard Baseline** | `5` labeled queries | `0.000` | `0.000` | `0.000` | `0.000` | `0.000` | `0.0000` | `100.0%` | `12.63 ms / 14.65 ms / 15.20 ms` |
| **SQLite FTS5 BM25 Weighted** | `5` labeled queries | **`0.600`** | **`0.600`** | `0.200` | `0.120` | **`0.500`** | **`0.5226`** | **`20.0%`** | **`5.18 ms / 13.59 ms / 14.36 ms`** |
| **FTS5 Exact Phrase** | `40` benchmark queries | — | — | — | — | — | — | — | `5.32 ms / 8.56 ms / 15.07 ms` |

*Honest Limitation:* The annotated article relevance set `tests/data/search_eval_queries.json` contains only **`5` queries** (1 query returns 0 hits in FTS5 -> `20%` zero-result rate); this establishes qualitative FTS5 advantage over multi-term `LIKE` strings, not large-scale IR generalization.

---

## 4. Evidence Retrieval (`Section 3.5`)

Measured across all `8` curated claims in `data/fact_checks.json` plus `3` unrelated physics/CS distractor queries (`FactCheckRetriever` BM25Plus + `FactCheckSearchEngine` FTS5):

| Retriever | Claims (`n`) | Distractors (`n`) | MRR | Top-1 Recall | False-Match Rate on Unrelated Queries | `p95` Latency |
|---|---:|---:|---:|---:|---:|---:|
| **`FactCheckRetriever` (BM25Plus)** | `8` | `3` | `1.000` | `1.000` | `0.0%` (`0 / 3`) | **`0.24 ms`** |
| **`FactCheckSearchEngine` (FTS5 + BM25)** | `8` | `3` | `1.000` | `1.000` | `0.0%` (`0 / 3`) | **`2.88 ms`** |

*(Matches `1.000` MRR & `100%` no-match accuracy independently reported by `scripts/evaluate_search_quality.py` on its 5 positive + 1 negative query subset.)*  
*Limitation:* Local archive holds `8` English curated fact-checks; paraphrase-heavy or regional-language Indian claims rely on optional `GOOGLE_FACTCHECK_API_KEY` integration when configured.

---

## 5. Backend API Quality & Contract Compliance (`Section 3.6`)

Probed `16` endpoint test vectors x `5` iterations (`80` total requests) via in-process FastAPI `TestClient` against an isolated copy of `data/newslens.db`:

| Endpoint & Expected Status | Observed Status | `p50` (ms) | `p95` (ms) | Contract Notes |
|---|---:|---:|---:|---|
| `GET /api/v1/health` | `200` | `1.12` | `6.76` | Liveness fast path |
| `GET /api/v1/health/ready` | `200` | `4.02` | `44.98` | Verifies DB + ML artifact readiness |
| `GET /api/v1/dashboard/summary` | `200` | `20.70` | `29.18` | Strictly bounded top-10 + KPIs |
| `GET /api/v1/articles?limit=20` | `200` | `7.29` | `14.19` | Keyset/offset paginated feed |
| `GET /api/v1/articles?q=India&search_mode=fts` | `200` | `7.22` | `7.48` | FTS5 BM25 query path |
| `GET /api/v1/articles/search/health` | `200` | **`888.58`** | **`908.08`** | **Bottleneck flagged for Milestone F** |
| `GET /api/v1/coverage/clusters?limit=5` | `200` | `6.11` | `21.01` | Validated `ge=5` boundary |
| `GET /api/v1/coverage/stories?limit=20` | `200` | `28.13` | `28.52` | Story V2 read path |
| `GET /api/v1/coverage/topics?limit=20` | `200` | `55.74` | `56.89` | Topic + spike read path |
| `GET /api/v1/methodology` | `200` | `1.53` | `16.16` | Serves `evaluation_metrics.json` |
| `GET /api/v1/integrations` | `200` | **`140.26`** | **`159.16`** | **N+1 provider status query flagged for Milestone F** |
| `GET /api/v1/ingestion/status` | `200` | `75.14` | `75.81` | Latest run + feed statuses |
| `POST /api/v1/analysis` (valid payload) | `200` | `26.81` | `27.36` | ML + BM25 fact-check retrieval |
| `POST /api/v1/evidence/search` | `200` | `5.24` | `6.07` | Direct evidence search |
| `GET /api/v1/coverage/clusters?limit=4` | `422` | `1.14` | `1.74` | RFC-7807 `application/problem+json` verified |
| `POST /api/v1/analysis` (empty text `""`) | `422` | `1.47` | `2.31` | RFC-7807 `application/problem+json` verified |

- **API Error Contract Rate:** `100%` (`16 / 16` expected status matches; `0` unexpected 5xx errors; all 422 errors conformed to `application/problem+json` with `code` + `detail`).

---

## 6. Frontend Quality Baseline (`Section 3.7`)

Verified in Milestone B (`fix/milestone-b-functional-completion`) with zero regressions:

- **Static Lint (`oxlint`):** `0` errors, `0` warnings across `45` TypeScript/TSX files (`41 ms`).
- **Type Check & Production Bundle (`tsc -b && vite build`):** Built cleanly in `788 ms`; largest gzipped chunks: `EvidenceCoveragePage` (`487.61 kB` raw / `150.09 kB` gzip), core `index.js` (`391.77 kB` raw / `125.55 kB` gzip), `MethodologyPage` + Recharts (`390.95 kB` raw / `111.59 kB` gzip). *Audited for chunking optimization opportunities in Milestone F.*
- **Unit & Component Suite (`vitest run`):** `12` test files, `43 / 43` tests passing (`4.99 s`).
- **Playwright End-to-End Suite (Mocked API):** `15 / 15` tests passing (`8` functional user journeys across all routes/modals + `7` viewport overflow checks from `360x800` mobile to `1920x1080` ultrawide; `8.2 s`).

---

## 7. Investigation Dossier Generation & Export Integrity (`Section 3.8`)

Exercised `POST /api/v1/coverage/investigations` (`source_type="article"`) + `GET /export` across all 3 formats:

| Format / Step | HTTP Status | Output Size | Latency | Structural Verification |
|---|---:|---:|---:|---|
| **Dossier Synthesis (`POST`)** | `200` | — | `385.08 ms` | All `15` required sections present (`executive_overview`, `story_context`, `topic_context`, `evidence_and_fact_checks`, `ml_screening`, `publisher_analysis`, `chronological_timeline`, `methodology_and_limitations`, etc.) |
| **JSON Export (`?format=json`)** | `200` | `9,315` bytes | `9.32 ms` | Valid JSON envelope (`3` top-level keys) |
| **CSV Export (`?format=csv`)** | `200` | `1,311` bytes | `6.13 ms` | Valid RFC-4180 CSV parsed into `5` rows |
| **PDF Export (`?format=pdf`)** | `200` | `5,018` bytes | `6.16 ms` | Valid `%PDF` binary header verified |
