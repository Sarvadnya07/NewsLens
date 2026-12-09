# Methodology — NewsLens India

## 1. Ingestion & Data Normalization Methodology
- **Provider Isolation:** `IngestionOrchestrator` wraps every provider job under a single-flight concurrency lock (`ingestion_runs`) so a timeout or HTTP `429` in one source (`GDELT`) never aborts independent RSS feeds.
- **SSRF & Payload Hardening:** `RssIngestionService` validates URLs/redirects (`src/ingestion/ssrf.py`) against private/loopback IP ranges, enforces bounded HTTP response sizes, and honors `ETag` / `If-Modified-Since` conditional HTTP `304` responses via `provider_feed_cache`.
- **Canonicalization & Identity:** `NormalizedArticle` canonicalizes tracking query strings (`utm_*`, etc.) via `canonicalize_url()`, normalizes dates to UTC ISO-8601, and computes deterministic SHA-256 IDs so re-fetches increment `article_discoveries` rather than duplicating `articles`.
- **Truthful Telemetry Separation (`is_ingestion`):** Reachability probes (`test_provider_connection`, `diagnose_provider`) set `is_ingestion=False` so `last_attempt_at` records contact while `last_successful_refresh_at` (`last_success_at`) advances **only** upon genuine article ingestion.

## 2. Search, Clustering & Dossier Methodology
- **SQLite FTS5 Search (`src/search/engine.py`):** Uses virtual table `articles_fts` synchronized via `trg_articles_ai/au/ad` triggers, weighting title (`10.0`), summary (`3.0`), and publisher (`2.0`) via SQLite BM25, falling back gracefully on syntax anomalies.
- **Story Intelligence V2 (`src/intelligence/story_engine.py`):** Precomputes normalized headlines, summaries, canonical URLs, content keywords, and wire attributions (`PTI`, `ANI`, `IANS`, `Reuters`, `AFP`, `AP`) once per article, computes combined lexical/semantic similarity (`0.60*title + 0.25*summary + 0.15*keywords`), and classifies pairs into `confirmed_duplicate`, `probable_syndication`, `similar_coverage`, or `potentially_independent`.
- **Topic & Spike Intelligence (`src/intelligence/topic_engine.py`):** Extracts high-salience entity/keyword clusters and computes spike ratios comparing recent 48-hour activity against the trailing 7-day baseline.
- **Investigation Dossiers (`src/intelligence/dossier_engine.py` & `pdf_export.py`):** Synthesizes 15 audit sections (`executive_overview`, `story_context`, `topic_context`, `evidence_and_fact_checks`, `ml_screening`, `publisher_analysis`, `chronological_timeline`, `methodology_and_limitations`, etc.) persisted to `investigations` and exported as JSON, CSV, and ReportLab PDF.

## 3. Linguistic Screening & Retrieval Methodology
- **Model (`src/ml/train.py`, `src/ml/predict.py`):** `clean_text()` applies NFKD Unicode normalization, HTML/URL stripping, and lowercasing. A `TfidfVectorizer(ngram_range=(1,2), max_features=10000, sublinear_tf=True)` feeds a `LogisticRegression(C=1.0, class_weight="balanced", random_state=42)`. Model artifacts are verified by SHA-256 (`models/manifest.json`) at startup.
- **Fact-Check Retrieval (`src/retrieval/fact_check.py` & `src/search/fact_check_search.py`):** Dual BM25Plus in-memory index and SQLite FTS5 `fact_check_claims_fts` table over `data/fact_checks.json` (`8` verified Indian hoaxes) with strict non-match thresholding.
