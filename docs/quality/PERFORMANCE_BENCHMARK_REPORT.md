# NewsLens India — Performance & Resource Optimization Report

**Milestone:** F — Performance and Stability (`Section 4`)  
**Measurement Date:** 2026-12-09  
**Branch:** `perf/milestone-f-optimization`  
**Before/After Evidence:** [perf_benchmark_before.json](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/quality/perf_benchmark_before.json), [perf_benchmark_after.json](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/quality/perf_benchmark_after.json), [benchmark_milestone_f.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/scripts/benchmark_milestone_f.py)

---

## 1. Measurement Methodology

All before-and-after timings were recorded under identical conditions against an isolated copy of `data/newslens.db` (`2,959` articles, `3,586` discoveries) using `.venv\Scripts\python.exe` (`Python 3.13.9`, `Windows 11`) with `2` unmeasured warmup calls followed by `20` timed iterations per API route (`10` for `check_fts_integrity`, `5` for batch intelligence engines, `50` for warm ML inference).

---

## 2. Targeted Bottlenecks & Implemented Optimizations

1. **Eliminated $O(N^2)$ Unindexed Correlated FTS5 Subqueries (`src/storage/database.py` -> `check_fts_integrity`):**  
   `articles_fts.id` and `fact_check_claims_fts.id` are declared `UNINDEXED` in FTS5, causing `WHERE NOT EXISTS (SELECT 1 FROM articles_fts f WHERE f.id = a.id)` to scan the full FTS table per article (`8.76M` row comparisons at `N = 2,959`, taking `950 ms`). Replaced with two linear `SELECT id` scans and exact Python set differences (`O(N)`), preserving FTS5 `'integrity-check'` and exact return schema.
2. **Eliminated ~92 Serial SQLite Connection Cycles (`src/storage/database.py` & `src/services/integration_service.py` -> `get_all_provider_statuses`):**  
   Added `get_all_provider_telemetry_snapshot()` reading `source_status`, `provider_runtime_state`, recent `provider_request_log` (`ROW_NUMBER()` partition), and daily/15m `GROUP BY provider_id` quota aggregations over **1 SQLite connection** instead of per-provider sequential connections across `23` providers.
3. **Eliminated $O(N^2)$ Redundant Regex/URL Normalization & Scikit-learn Estimator Churn (`src/intelligence/story_engine.py` -> `StoryIntelligenceEngine.build_story_clusters`):**  
   `cProfile` revealed `2.11s` of `2.80s` (`75%`) went to `65,022` redundant `normalize_article_text` (`323,904` `re.sub` calls) and `63,630` `normalize_canonical_url` calls inside the pairwise loop, plus `514` fresh `TfidfVectorizer` instantiations. Precomputed `_PreparedArticle` features once per article (`O(N)`) and replaced `_pairwise_tfidf_cosine` estimator setup with an exact unigram+bigram L2 cosine helper verified to match `TfidfVectorizer(use_idf=False)` within `1.67e-16`.

---

## 3. Before vs. After Benchmark Comparison

### 3.1 Core Backend Components

| Component (`Sample / Runs`) | Before `p50` (ms) | After `p50` (ms) | Before `p95` (ms) | After `p95` (ms) | Speedup (`p50`) |
|---|---:|---:|---:|---:|---:|
| **`DatabaseManager.check_fts_integrity` (`n=10`)** | `950.06` | **`24.83`** | `985.86` | **`26.78`** | **`38.3x`** |
| **`IntegrationManager.get_all_provider_statuses` (`n=20`)** | `130.20` | **`2.13`** | `137.99` | **`4.46`** | **`61.1x`** |
| **`StoryIntelligenceEngine.build_story_clusters` (`250` articles, `n=5`)** | `1,483.68` | **`96.01`** | `1,553.03` | **`141.97`** | **`15.5x`** |
| `TopicIntelligenceEngine.extract_and_analyze` (`250` articles, `n=5`) | `119.93` | `115.05` | `124.94` | `118.31` | `1.0x` *(already fast)* |
| `FakeNewsScreeningModel.predict` (`n=50` warm) | `5.12` | `5.06` | `6.54` | `6.56` | `1.0x` *(cold load `198.7 ms`, `4.3 MB` peak)* |

### 3.2 HTTP API Endpoints (`TestClient`, `n=20` per route)

| Endpoint | Before `p50` (ms) | After `p50` (ms) | Before `p95` (ms) | After `p95` (ms) | Speedup (`p50`) |
|---|---:|---:|---:|---:|---:|
| `GET /api/v1/articles/search/health` | `954.36` | **`28.82`** | `988.19` | **`30.14`** | **`33.1x`** |
| `GET /api/v1/integrations` | `136.92` | **`4.75`** | `143.83` | **`6.03`** | **`28.8x`** |
| `GET /api/v1/coverage/stories?limit=20` | `28.13` | `23.72` | `29.53` | `26.27` | `1.2x` |
| `GET /api/v1/coverage/topics?limit=20` | `54.76` | `49.97` | `57.53` | `55.15` | `1.1x` |
| `GET /api/v1/coverage/clusters?limit=5` | `6.38` | `5.74` | `8.21` | `6.22` | `1.1x` |
| `GET /api/v1/ingestion/status` | `74.96` | `69.12` | `79.49` | `71.43` | `1.1x` |
| `GET /api/v1/health` | `1.02` | `0.96` | `1.22` | `1.23` | `1.1x` |
| `GET /api/v1/health/ready` | `3.60` | `3.31` | `4.38` | `4.01` | `1.1x` |
| `GET /api/v1/dashboard/summary` | `20.12` | `20.27` | `20.49` | `21.67` | `1.0x` |
| `GET /api/v1/articles?limit=20` | `7.19` | `7.72` | `8.10` | `8.70` | `0.9x` |
| `GET /api/v1/articles?q=India&search_mode=fts` | `7.12` | `7.36` | `7.84` | `8.40` | `1.0x` |
| `POST /api/v1/analysis` | `24.76` | `27.14` | `26.59` | `32.65` | `0.9x` |
| `POST /api/v1/evidence/search` | `4.75` | `4.82` | `5.38` | `5.75` | `1.0x` |

---

## 4. SQLite Query Plan Verification (`EXPLAIN QUERY PLAN`)

- `articles` effective-date sort (`ORDER BY COALESCE(NULLIF(published_at, ''), ingested_at) DESC, id ASC`): `SCAN articles USING INDEX idx_articles_effective_date` (no temp B-tree).
- `articles` publisher filter: `SCAN articles USING INDEX idx_articles_effective_date` (`0.05 ms` p50).
- `articles` source-type filter (`WHERE source_type = 'rss'`): `SEARCH articles USING INDEX idx_articles_source`, `USE TEMP B-TREE FOR ORDER BY` — verified empirically at `3.49 ms` p50 (`5.63 ms` p95), so adding an extra expression index migration was intentionally skipped to avoid needless write-amplification and schema churn.
- `article_discoveries` lookup: `SEARCH article_discoveries USING COVERING INDEX idx_article_discoveries_article`.

---

## 5. Frontend Bundle Footprint (`frontend/dist/assets`)

- Route-level code splitting via `React.lazy` in `App.tsx` already isolates heavy visualization dependencies from initial boot:
  - Core shell `index.js`: `382.60 kB` raw (`125.55 kB` gzip) + `index.css`: `89.79 kB` raw (`14.62 kB` gzip)
  - Lazy route `EvidenceCoveragePage` (Cytoscape): `476.19 kB` raw (`150.09 kB` gzip)
  - Lazy route `MethodologyPage` (Recharts): `381.79 kB` raw (`111.59 kB` gzip)
  - Remaining routes (`IntegrationsPage`, `DashboardPage`, `NewsMonitorPage`, `AnalyzeArticlePage`): `21.6–28.6 kB` raw (`5.8–7.5 kB` gzip each)
- Initial shell stays compact (`~140 kB` gzipped JS+CSS); no unnecessary bundler surgery was introduced under feature freeze.
