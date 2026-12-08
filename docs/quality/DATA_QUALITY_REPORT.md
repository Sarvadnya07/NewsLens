# NewsLens India — Data Quality & Processing Audit Report

**Milestone:** E — Application Metrics (`Section 3.2 & Corpus Integrity`)  
**Audit Date:** 2026-12-09  
**Machine-Readable Evidence:** [subsystem_metrics.json](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/quality/subsystem_metrics.json), [baseline_snapshot.json](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/ml/baseline_snapshot.json)

---

## 1. Corpus Inventory & Schema State

| Data Asset | Path | Record Count | Schema / Version | Purpose |
|---|---|---:|---|---|
| **Live Development SQLite DB** | `data/newslens.db` | `2,959` articles (`3,586` discoveries) | Migrations `1..8` applied (`FTS5`, `Story/Topic/Dossier V2`, `ingestion_runs`) | Primary local observatory corpus & search store |
| **Container Seed Snapshot DB** | `deploy/demo_snapshot.db` | `2,514` articles (`3,141` discoveries) | Migrations `1..6` applied on disk (upgrades `7–8` on boot) | Cold-start read/demo seed inside Docker & Render |
| **Fact-Check Evidence Archive** | `data/fact_checks.json` | `8` curated Indian claims | JSON + mirrored in `fact_check_claims` / `fact_check_claims_fts` | Deterministic local BM25Plus + FTS5 debunk lookup |
| **LIAR Benchmark Dataset** | `data/liar/{train,valid,test}.tsv` | `10,269` / `1,284` / `1,283` (`QUOTE_NONE`) | 14-column PolitiFact TSV | Linguistic screening model training & test evaluation |

---

## 2. Live Article Processing, Completeness & Deduplication (`data/newslens.db`, `n = 2,959`)

### 2.1 Record Validity & Metadata Completeness

| Field | Missing / Blank Rows | Completeness Rate | Audit Cause |
|---|---:|---:|---|
| **`id, title, url`** | `0` | **`100.00%`** | Strictly required by `NormalizedArticle` ingestion validator (`0` invalid records persisted) |
| **`publisher`** | `0` | **`100.00%`** | Normalized domain/outlet mapping active across RSS/API adapters |
| **`language` / `country`** | `0` / `0` | **`100.00%`** | `en`: `2,647`, `hi`: `201`, `mr`: `64`, `bn`: `47`; `IN`: `2,959` |
| **`published_at`** | `60` | **`97.97%`** | `60` rows lack upstream RSS `pubDate` -> UI/query layer falls back cleanly via `COALESCE(NULLIF(published_at, ''), ingested_at)` |
| **`summary`** | `1,245` | **`57.92%`** | Expected limitation of upstream RSS feeds that publish headlines/links without `<description>` |

### 2.2 Ingestion vs Store-Level Deduplication (`Section 3.2`)

- **Discovery Collisions Absorbed (`article_discoveries` vs `articles`):** Out of `3,586` article discovery events recorded across RSS/manual runs, `627` re-discoveries (`17.48%` duplicate hit rate across scrapes) were cleanly consolidated via idempotent `url` / `id` matching without creating duplicate discovery inflation.
- **URL Canonicalization Drift Across Historical Records:** Re-running current `canonicalize_url()` across all `2,959` persisted `articles.url` strings produces a **`92.57%` exact match rate** (`220` historical URLs differ under updated query/UTM stripping rules).
- **Latent Corpus Duplicates (`203` canonical-URL overlaps, `202` normalized-title overlaps):** Approximately `6.86%` (`203 / 2,959`) of stored articles represent historical URL parameter variants or cross-feed syndications (`e.g.` wire copy ingested under distinct URL slugs) prior to `canonicalize_url()` hardening. They are handled cleanly downstream by `StoryIntelligenceEngine` (`confirmed_duplicate` / `probable_syndication` grouping) rather than silently deleted.
- **Processing Latency (`NewsDeduplicator`):** Clustering a `250`-article window at cosine `>= 0.55` completes in **`17.93 ms`** (`~0.07 ms/article`), while full `StoryIntelligenceEngine` multi-feature clustering takes **`1,570.50 ms`** (`6.28 ms/article`).

*Limitation:* False-duplicate and missed-duplicate rates across `2,959` rows require human pairwise annotation and were therefore measured only indirectly via `StoryIntelligenceEngine` confidence scores (`mean = 0.9825`, `min = 0.65`) on deterministic duplicate vs probable syndication edges rather than claimed as ground-truth precision/recall.

---

## 3. Publisher Diversity & Skew Analysis (`n = 2,959`)

- **Unique Publishers Present:** `15` outlets across English, Hindi, Marathi, and Bengali feeds (`rss = 2,954`, `manual = 5`).
- **Top 6 Publishers Comprise `86.1%` of Corpus (`2,549 / 2,959`):**
  1. `Indian Express (India)`: `911` (`30.79%`)
  2. `Hindustan Times (India)`: `613` (`20.72%`)
  3. `The Hindu (National)`: `461` (`15.58%`)
  4. `Livemint (National & Economy)`: `227` (`7.67%`)
  5. `NDTV (India News)`: `189` (`6.39%`)
  6. `The Times of India (National)`: `148` (`5.00%`)
- **Regional-Language Feeds (`10.5%` / `312` rows across `title`/`summary`, `373` non-ASCII texts overall):** `Amar Ujala` UP Hindi (`123`) & Breaking Hindi (`38`), `ABP Majha (Marathi)` (`64`), `PIB (Marathi)` (`60`), `ABP Ananda (Bengali)` (`47`), `ABP News (Hindi)` (`40`).

---

## 4. Machine Learning Benchmark Data Quality (`data/liar/`)

Summary of key audit findings documented in detail in [MODEL_BASELINE_REPORT.md](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/ml/MODEL_BASELINE_REPORT.md):

1. **Quote-Parsing Hazard Resolved:** Standard CSV readers swallow `29` train and `16` test records due to unmatched quotes (`PROVENANCE.md` legacy figures `10,240`/`1,267`). `quoting=csv.QUOTE_NONE` correctly reads all `10,269 / 1,284 / 1,283` records.
2. **Leakage Removals:** Deduplicating cleaned statements across partitions removes `21` within-train duplicates (including `4` with conflicting labels), `7` `valid` collisions with train, and `5` `test` collisions with train, yielding clean zero-overlap partitions (`10,248 / 1,277 / 1,278`).
3. **Speaker Overlap:** `82.79%` (`valid`) and `84.41%` (`test`) of rows share speakers appearing in `train`, verified via `StratifiedGroupKFold` to produce no systematic inflation on text-only TF-IDF models.

---

## 5. Identified Remediation / Optimization Targets for Milestone F

1. **`deploy/demo_snapshot.db` Migration Parity:** Seed DB is currently at schema migration `6` (`requires runtime migration 7 & 8 on every fresh cold start`); evaluate running database maintenance/migrations safely or checking cold-start overhead in Milestones F–G.
2. **`GET /api/v1/articles/search/health` (`888.58 ms` p50):** Investigate why search health check runs nearly 1 second per call (likely full-table/FTS verification scan).
3. **`StoryIntelligenceEngine` (`1,570.50 ms` per 250 articles) & `GET /api/v1/integrations` (`140.26 ms` p50):** Profile SQLite connection churn and vectorization/comparison loops in Milestone F.
