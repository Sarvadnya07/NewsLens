# NewsLens: Feature Opportunity Catalog (Categories A through T)

**Audit Date:** November 15, 2026  
**Auditor:** Multidisciplinary Architecture & Product Planning Team  

---

## Category A: Ingestion & Source Expansion

### A.1: Press Information Bureau (PIB) Official Feed & Fact-Check Ingestion
- **Category:** A. Ingestion & Source Expansion
- **Description:** Dedicated adapter for real-time ingestion of Government of India press communiqués and accredited PIB Fact Check alerts directly from `pib.gov.in`.
- **Problem Solved:** Currently, government rebuttals and official press releases must be caught indirectly through general RSS feeds or GDELT, creating latency and missing primary source statements.
- **Implementation Approach:** Implement an authenticated/polite scraper and RSS parser targeting PIB regional releases (English, Hindi, and regional language bureaus) with dedicated rate limiting and ETag caching.
- **Feasibility:** High
- **Dependencies:** `feedparser`, `httpx`, `beautifulsoup4`
- **Architectural Impact:** Extends `src/ingestion/` with `pib.py` adapter adhering to `BaseIngestionProvider`.
- **Risks/Pitfalls:** PIB site structure changes or occasional downtime; mitigated by existing circuit-breaker infrastructure.
- **Effort:** Medium (M)
- **Value to NewsLens:** 5/5 (Critical primary Indian source)

### A.2: Indian State Wire Services & Regional Syndication Feeds
- **Category:** A. Ingestion & Source Expansion
- **Description:** Integration of regional news syndicates (PTI, ANI public releases, UNI, regional state portals) to capture local non-metro coverage.
- **Problem Solved:** Metro-centric bias in national outlets (The Hindu, TOI) misses grassroots misinformation narratives developing in tier-2/3 regions.
- **Implementation Approach:** Add curated regional feed registries in `config/sources.yaml` with state-level metadata tags.
- **Feasibility:** High
- **Dependencies:** `feedparser`
- **Architectural Impact:** Low; leverages existing RSS ingestion pipeline.
- **Risks/Pitfalls:** Inconsistent feed formatting; handled by normalization layer.
- **Effort:** Small (S)
- **Value to NewsLens:** 4/5

### A.3: News Sitemap Auto-Discovery & Crawling
- **Category:** A. Ingestion & Source Expansion
- **Description:** XML news sitemap (`sitemap-news.xml`) crawler adhering to Google News protocol for continuous discovery.
- **Problem Solved:** RSS feeds only hold the last 15-30 articles, missing archival or high-frequency updates.
- **Implementation Approach:** Parse XML sitemaps, extract publication timestamps and article URLs, deduplicate against `articles` table, and enqueue new URLs.
- **Feasibility:** Medium
- **Dependencies:** `defusedxml`, `httpx`
- **Architectural Impact:** Background discovery daemon running on a controlled schedule.
- **Risks/Pitfalls:** Bandwidth and rate limiting by publishers; requires strict robots.txt adherence and politeness backoff.
- **Effort:** Medium (M)
- **Value to NewsLens:** 4/5

---

## Category B: Content Extraction & Document Parsing

### B.1: Trafilatura Clean Text Extraction Engine
- **Category:** B. Content Extraction & Document Parsing
- **Description:** Modern, precision article body extraction library replacing basic regex cleaning for scraped web pages.
- **Problem Solved:** Current RSS feeds often only provide 2-sentence summaries. Full investigative analysis requires extracting complete article bodies without boilerplate, ads, or navigation menus.
- **Implementation Approach:** Integrate `trafilatura` into an async extraction worker pipeline triggered during ingestion for articles lacking full bodies.
- **Feasibility:** High
- **Dependencies:** `trafilatura`
- **Architectural Impact:** Adds an optional enrichment stage between ingestion and storage.
- **Risks/Pitfalls:** Increased ingestion latency; addressed via asynchronous queue processing.
- **Effort:** Medium (M)
- **Value to NewsLens:** 5/5

### B.2: Gazette & Government Notification PDF Parser
- **Category:** B. Content Extraction & Document Parsing
- **Description:** Specialized parser for Indian official gazettes and policy notifications in PDF format (`egazette.gov.in`).
- **Problem Solved:** Critical policy misinformation thrives because official notifications are released as scanned or complex multi-column PDFs.
- **Implementation Approach:** Headless PDF parsing using `pdfplumber` or `pypdf` with Devanagari/English text extraction and metadata indexing.
- **Feasibility:** Medium
- **Dependencies:** `pdfplumber`
- **Architectural Impact:** Separate isolated ingestion worker.
- **Risks/Pitfalls:** Scanned PDFs require OCR (high compute); restrict initially to text-layer PDFs.
- **Effort:** Large (L)
- **Value to NewsLens:** 3/5

---

## Category C: Multilingual Processing & Indic NLP

### C.1: FastText Lightweight Language Identification (LID-176)
- **Category:** C. Multilingual Processing & Indic NLP
- **Description:** Ultra-fast, local language identification identifying 176+ languages, with specific focus on 22 official Indian languages.
- **Problem Solved:** NewsLens cannot currently detect whether an incoming article is in Hindi, Marathi, Bengali, Tamil, or English, causing pipeline errors when non-English text is processed.
- **Implementation Approach:** Load a compressed `lid.176.ftz` model (900KB) into memory at startup. Infer language in <0.5ms per article and tag in `articles.language`.
- **Feasibility:** High
- **Dependencies:** `fasttext-wheel`
- **Architectural Impact:** Added to `src/preprocessing/cleaner.py`.
- **Risks/Pitfalls:** None; zero external calls, negligible RAM (<5MB).
- **Effort:** Small (S)
- **Value to NewsLens:** 5/5 (Fundamental prerequisite for multilingual support)

### C.2: Aksharamukhi Script Transliteration & Devanagari Normalization
- **Category:** C. Multilingual Processing & Indic NLP
- **Description:** Rule-based Indic script converter allowing cross-script phonetic matching (e.g., Hinglish to Devanagari or Tamil to ISO-15919).
- **Problem Solved:** Misinformation often circulates as transliterated Roman script ("Modi ji ne free tablet announce kiya") which fails native Devanagari or English dictionary matching.
- **Implementation Approach:** Integrate `aksharamukhi` python library into preprocessing pipeline for Romanized Indic text.
- **Feasibility:** High
- **Dependencies:** `aksharamukhi`
- **Architectural Impact:** Text normalization stage.
- **Risks/Pitfalls:** Ambiguous phonetic spellings; keep original text alongside normalized representation.
- **Effort:** Medium (M)
- **Value to NewsLens:** 4/5

### C.3: IndicBERT / AI4Bharat Multilingual Representation
- **Category:** C. Multilingual Processing & Indic NLP
- **Description:** Compact Indic-specific language model (e.g., `indic-bert` by AI4Bharat) for cross-lingual news representation across 12 Indian languages.
- **Problem Solved:** Enables semantic matching of Hindi news stories against English fact-checks and vice versa.
- **Implementation Approach:** Run quantized ONNX model locally on CPU for document embedding and cross-lingual similarity.
- **Feasibility:** Medium
- **Dependencies:** `onnxruntime`, `tokenizers`
- **Architectural Impact:** ML enrichment micro-worker.
- **Risks/Pitfalls:** Higher RAM footprint (~250MB); requires lazy loading or optional flag.
- **Effort:** Large (L)
- **Value to NewsLens:** 5/5

---

## Category D: Machine Learning, NLP & Screening Enhancements

### D.1: Probability Calibration (Platt Scaling / Isotonic Regression)
- **Category:** D. Machine Learning, NLP & Screening Enhancements
- **Description:** Calibrate raw Logistic Regression output probabilities so that a 0.8 score corresponds to an actual 80% empirical probability.
- **Problem Solved:** Uncalibrated logistic regression scores tend to cluster near extremes (0 or 1) on out-of-distribution text, creating artificial certainty for users.
- **Implementation Approach:** Fit `sklearn.calibration.CalibratedClassifierCV(method='sigmoid')` on held-out validation partitions and serialize with the model.
- **Feasibility:** High
- **Dependencies:** `scikit-learn` (already installed)
- **Architectural Impact:** Update `src/analysis/train.py` and `src/analysis/classifier.py`.
- **Risks/Pitfalls:** None; standard statistical best practice.
- **Effort:** Small (S)
- **Value to NewsLens:** 5/5

### D.2: Explicit "Insufficient Signal / Abstain" Classification Band
- **Category:** D. Machine Learning, NLP & Screening Enhancements
- **Description:** Introduce an epistemologically honest third class: `INSUFFICIENT_EVIDENCE` / `ABSTAIN` when model confidence falls within the ambiguous band (0.40 - 0.60) or when word count / vocabulary coverage is too low.
- **Problem Solved:** Prevents the system from forcing a binary "High / Low Veracity" verdict on short, cryptic, or out-of-vocabulary articles.
- **Implementation Approach:** Modify `src/analysis/classifier.py` decision logic: if $0.40 \le P \le 0.60$ or out-of-vocabulary ratio $> 0.50$, output verdict `INSUFFICIENT_SIGNAL` with explanation.
- **Feasibility:** High
- **Dependencies:** Existing code
- **Architectural Impact:** Schema update in `backend/schemas/analysis.py` and UI status badge update.
- **Risks/Pitfalls:** None; dramatically improves trust.
- **Effort:** Small (S)
- **Value to NewsLens:** 5/5

### D.3: Domain-Adapted Indian News Training Corpus
- **Category:** D. Machine Learning, NLP & Screening Enhancements
- **Description:** Replace or augment the US Politifact LIAR dataset with a verified corpus of Indian news articles, wire releases, and accredited Indian fact-checks (Alt News, BOOM, PIB).
- **Problem Solved:** Completely resolves the domain mismatch where US political jargon is applied to Indian civic reporting.
- **Implementation Approach:** Curate an open, multi-source dataset of 5,000+ Indian news statements and wire dispatches, annotated with rigorous source provenance.
- **Feasibility:** High
- **Dependencies:** None (internal data curation script)
- **Architectural Impact:** Retrain `models/classifier.joblib` and update `models/evaluation_metrics.json`.
- **Risks/Pitfalls:** Data collection effort; can be staged incrementally.
- **Effort:** Large (L)
- **Value to NewsLens:** 5/5 (Highest single ML priority)

---

## Category E: Hybrid Search, Vector Retrieval & RAG

### E.1: SQLite FTS5 Full-Text Search Integration
- **Category:** E. Hybrid Search, Vector Retrieval & RAG
- **Description:** Leverage SQLite's built-in FTS5 extension with BM25 ranking for sub-millisecond full-text search across article titles and bodies.
- **Problem Solved:** Current SQL `LIKE %query%` queries perform full table scans, cannot perform ranking, do not support stemming, and degrade linearly with data size.
- **Implementation Approach:** Create an `articles_fts` virtual table using FTS5, synchronized with `articles` via SQLite triggers (`INSERT`, `UPDATE`, `DELETE`).
- **Feasibility:** High
- **Dependencies:** SQLite FTS5 (built into Python `sqlite3`)
- **Architectural Impact:** Update database schema and `src/storage/database.py`.
- **Risks/Pitfalls:** Slight increase in database disk footprint (~20%); negligible given current data size.
- **Effort:** Small (S)
- **Value to NewsLens:** 5/5 (Immediate 10x ROI for search)

### E.2: Compact CPU Semantic Embeddings (`bge-small-en-v1.5`)
- **Category:** E. Hybrid Search, Vector Retrieval & RAG
- **Description:** Local, CPU-optimized sentence embedding model generating 384-dimensional dense vectors for semantic similarity.
- **Problem Solved:** Lexical BM25 search misses paraphrased claims (e.g., "Free tablets for students" vs "Government distributes complimentary laptops").
- **Implementation Approach:** Use `fastembed` or ONNX-quantized `bge-small-en-v1.5` (<70MB footprint, <10ms inference per claim on CPU).
- **Feasibility:** High
- **Dependencies:** `fastembed` or `onnxruntime`
- **Architectural Impact:** Enhances `src/retrieval/fact_check.py`.
- **Risks/Pitfalls:** Must avoid heavy PyTorch / CUDA runtime dependencies.
- **Effort:** Medium (M)
- **Value to NewsLens:** 5/5

### E.3: Reciprocal Rank Fusion (RRF) Hybrid Search
- **Category:** E. Hybrid Search, Vector Retrieval & RAG
- **Description:** Combine BM25 lexical ranking and dense semantic cosine ranking using Reciprocal Rank Fusion ($RRF\_Score(d) = \sum \frac{1}{k + r_i(d)}$).
- **Problem Solved:** Delivers state-of-the-art retrieval accuracy: BM25 preserves exact named entities and numbers, while dense vectors catch conceptual paraphrases.
- **Implementation Approach:** Implement deterministic RRF combiner in `src/retrieval/fact_check.py`.
- **Feasibility:** High
- **Dependencies:** E.1 and E.2
- **Architectural Impact:** Retrieval subsystem upgrade.
- **Risks/Pitfalls:** None; hyperparameter $k=60$ is standard and robust.
- **Effort:** Small (S)
- **Value to NewsLens:** 5/5

---

## Category F: Knowledge Graph, Network Analysis & Entity Resolution

### F.1: Lightweight Named Entity Recognition (NER) for Indian Entities
- **Category:** F. Knowledge Graph & Entity Resolution
- **Description:** Extract persons, organizations, locations, and government ministries from news articles using a lightweight spaCy or GLiNER model.
- **Problem Solved:** Analysts cannot filter news by mentioned political figures, regulatory bodies (RBI, SEBI), or affected geographic districts.
- **Implementation Approach:** Run `spacy` with `en_core_web_sm` (12MB) or small GLiNER model to extract entities during preprocessing, stored in an `article_entities` table.
- **Feasibility:** High
- **Dependencies:** `spacy`
- **Architectural Impact:** New relational table `article_entities (article_id, entity_name, entity_type, frequency)`.
- **Risks/Pitfalls:** Indian name variations; handled with an entity canonicalization dictionary.
- **Effort:** Medium (M)
- **Value to NewsLens:** 4/5

### F.2: Source Syndication & Wire Origin Tracing
- **Category:** F. Knowledge Graph & Entity Resolution
- **Description:** Graph-based analysis identifying whether an article is an original investigation, an unedited wire syndication (PTI/ANI), or a derivative rewrite.
- **Problem Solved:** Many apparent "multi-source confirmations" are actually a single syndicated wire dispatch republished verbatim by 10 outlets.
- **Implementation Approach:** Compute text overlap ratios and timestamp deltas across clustered articles; display syndication tree in Cytoscape.js.
- **Feasibility:** High
- **Dependencies:** Existing clustering pipeline
- **Architectural Impact:** Frontend and backend enrichment.
- **Risks/Pitfalls:** Requires clean article bodies (depends on B.1).
- **Effort:** Medium (M)
- **Value to NewsLens:** 5/5 (High investigative value)

---

## Category G: Misinformation Forensics & Claim Verification

### G.1: Live Fact-Check Watchdog Synchronization
- **Category:** G. Misinformation Forensics
- **Description:** Automated scraper/crawler keeping `fact_check_claims` database continuously synchronized with accredited Indian fact-checkers (PIB Fact Check, BOOM, Alt News, Quint WebQoof).
- **Problem Solved:** Resolves the current critical limitation where fact-check retrieval is constrained to 8 static records.
- **Implementation Approach:** Periodic background task fetching latest claims via RSS/APIs and storing them with publication dates, verdict tags, and source links.
- **Feasibility:** High
- **Dependencies:** `feedparser`, `httpx`
- **Architectural Impact:** Connects `src/retrieval/fact_check.py` to live database table.
- **Risks/Pitfalls:** Respect publisher rate limits and terms of service.
- **Effort:** Medium (M)
- **Value to NewsLens:** 5/5

### G.2: Sensationalism & Clickbait Linguistic Detector
- **Category:** G. Misinformation Forensics
- **Description:** Rule-based and lexical detector quantifying headline sensationalism, urgent call-to-action rhetoric ("Shocking!", "Share before deleted!"), and excessive punctuation.
- **Problem Solved:** Provides analysts with a concrete linguistic breakdown of sensationalist framing independent of factual veracity.
- **Implementation Approach:** Feature extractor computing capitalization ratio, exclamation mark frequency, and matching against a curated lexicon of 200+ sensationalist phrases.
- **Feasibility:** High
- **Dependencies:** None
- **Architectural Impact:** Part of `src/analysis/classifier.py` explainability payload.
- **Risks/Pitfalls:** Must be clearly labeled as stylistic/linguistic indicators, not "truth scores".
- **Effort:** Small (S)
- **Value to NewsLens:** 4/5

---

## Category H: Temporal, Spatial & Geospatial Analysis

### H.1: Indian District & State Geo-Tagging
- **Category:** H. Temporal & Spatial Analysis
- **Description:** Automatic extraction and normalization of Indian states and districts from article datelines and text.
- **Problem Solved:** Misinformation often targets specific local elections or regional events; analysts need geospatial filtering.
- **Implementation Approach:** Match extracted locations against the official Census 2011 / LGD (Local Government Directory) of Indian states and districts.
- **Feasibility:** High
- **Dependencies:** Static JSON lookup of Indian administrative boundaries
- **Architectural Impact:** `articles.state` and `articles.district` metadata columns.
- **Risks/Pitfalls:** Ambiguous place names (e.g., "Bilaspur" in both Chhattisgarh and Himachal Pradesh); disambiguate using state context words.
- **Effort:** Medium (M)
- **Value to NewsLens:** 4/5

---

## Category I: Media Forensics & Multimodal Analysis

### I.1: News Banner & Infographic OCR Parser
- **Category:** I. Media Forensics
- **Description:** Extract Hindi and English text from news graphic banners, TV chyrons, and viral social infographics using a local OCR engine.
- **Problem Solved:** A vast volume of Indian misinformation circulates as fake newspaper clippings or fabricated TV news channel screenshots.
- **Implementation Approach:** Lightweight OCR using Tesseract or Surya OCR on uploaded article lead images.
- **Feasibility:** Medium
- **Dependencies:** `pytesseract` or `surya-ocr`
- **Architectural Impact:** Optional enrichment route `/api/v1/analyze/image-ocr`.
- **Risks/Pitfalls:** Processing latency; run strictly asynchronously upon explicit user upload.
- **Effort:** Large (L)
- **Value to NewsLens:** 3/5

---

## Category J: Alerting, Monitoring & Notification System

### J.1: Webhook & Telegram/Email Dissemination Alerts
- **Category:** J. Alerting & Monitoring
- **Description:** Outbound webhook alerts triggered when an incoming article matches high-risk misinformation indicators or matches a known debunked claim.
- **Problem Solved:** Analysts currently must keep the web UI open to discover critical stories.
- **Implementation Approach:** Configurable webhook dispatcher in backend with retry logic and HMAC-SHA256 signature verification.
- **Feasibility:** High
- **Dependencies:** `httpx`
- **Architectural Impact:** New background worker and `alert_rules` table.
- **Risks/Pitfalls:** Alert fatigue; require strict thresholding filters.
- **Effort:** Medium (M)
- **Value to NewsLens:** 4/5

---

## Category K: User Workspaces, Collaboration & Analyst Tools

### K.1: Persistent Investigative Dossiers & Case Files
- **Category:** K. User Workspaces & Analyst Tools
- **Description:** Allow analysts to create named investigation dossiers (e.g., "2026 State Election Rumor Network"), bookmark articles, attach notes, and organize evidence.
- **Problem Solved:** Currently, all analysis is transient in the browser session. When the user navigates away, investigative context is lost.
- **Implementation Approach:** New database tables: `dossiers`, `dossier_items`, `analyst_notes` with REST endpoints in `/api/v1/dossiers`.
- **Feasibility:** High
- **Dependencies:** SQLite relational tables
- **Architectural Impact:** Core backend and frontend expansion.
- **Risks/Pitfalls:** None; standard relational data model.
- **Effort:** Medium (M)
- **Value to NewsLens:** 5/5 (Transforms tool from scanner to workbench)

### K.2: Intelligence Briefing Export (PDF & Structured JSON)
- **Category:** K. User Workspaces & Analyst Tools
- **Description:** One-click export of an entire dossier or single article analysis into a clean, presentation-ready PDF report with charts, citations, and hash timestamps.
- **Problem Solved:** Journalists and researchers need to share findings with editorial teams or stakeholders who do not have access to the platform.
- **Implementation Approach:** Client-side PDF generation using `@react-pdf/renderer` or backend ReportLab export.
- **Feasibility:** High
- **Dependencies:** `@react-pdf/renderer`
- **Architectural Impact:** Frontend component and export button.
- **Risks/Pitfalls:** Layout consistency across viewports.
- **Effort:** Small (S)
- **Value to NewsLens:** 5/5

---

## Category L: API, Webhooks & Developer Platform

### L.1: Batch Analysis API Endpoint
- **Category:** L. Developer Platform
- **Description:** Add `/api/v1/analyze/batch` allowing automated clients to submit up to 50 URLs or text snippets in a single authenticated request.
- **Problem Solved:** Civic researchers conducting large-scale audits currently have to loop individual HTTP requests sequentially.
- **Implementation Approach:** Async FastAPI route processing articles concurrently with batch database queries.
- **Feasibility:** High
- **Dependencies:** Existing analysis pipeline
- **Architectural Impact:** New route in `backend/api/routes/analysis.py`.
- **Risks/Pitfalls:** Rate limiting and CPU spike; cap batch size at 50.
- **Effort:** Small (S)
- **Value to NewsLens:** 4/5

---

## Category M: Data Quality, Deduplication & Record Linkage

### M.1: MinHash LSH (Locality Sensitive Hashing) for Scaled Deduplication
- **Category:** M. Data Quality & Deduplication
- **Description:** Sub-linear near-duplicate headline and article detection using MinHash and LSH forest.
- **Problem Solved:** Current pairwise $O(N^2)$ TF-IDF cosine comparison will bottleneck when article count exceeds 20,000.
- **Implementation Approach:** Integrate `datasketch` library for fast MinHash indexing during ingestion.
- **Feasibility:** High
- **Dependencies:** `datasketch`
- **Architectural Impact:** Upgrades `src/processing/deduplication.py`.
- **Risks/Pitfalls:** None; well-established mathematical algorithm.
- **Effort:** Medium (M)
- **Value to NewsLens:** 4/5

---

## Category N: Storage, Caching & Database Evolution

### N.1: Database Archival & Partitioning Strategy
- **Category:** N. Storage Evolution
- **Description:** Automated pruning or archival of raw article discoveries older than 180 days to maintain SQLite working set performance.
- **Problem Solved:** Over time, the `article_discoveries` table can accumulate millions of rows, slowing down foreign key checks.
- **Implementation Approach:** Background maintenance task running an incremental vacuum and archiving older snapshots to compressed SQLite files.
- **Feasibility:** High
- **Dependencies:** `sqlite3`
- **Architectural Impact:** Maintenance script in `scripts/archive_db.py`.
- **Risks/Pitfalls:** Ensure foreign key cascading deletes are handled safely.
- **Effort:** Small (S)
- **Value to NewsLens:** 4/5

---

## Category O: Performance, Scalability & Concurrency

### O.1: Frontend Virtualized List Rendering for Large Feeds
- **Category:** O. Performance & Scalability
- **Description:** Virtualized windowing (`@tanstack/react-virtual`) in `NewsMonitor.tsx` to smoothly render 5,000+ articles without DOM bloat.
- **Problem Solved:** In high-volume news monitoring, rendering hundreds of unpaginated DOM nodes degrades scrolling frame rates on laptops.
- **Implementation Approach:** Integrate `@tanstack/react-virtual` in the article table and card list components.
- **Feasibility:** High
- **Dependencies:** `@tanstack/react-virtual`
- **Architectural Impact:** Frontend component refactor.
- **Risks/Pitfalls:** Height measurement edge cases; use dynamic row measurement.
- **Effort:** Small (S)
- **Value to NewsLens:** 4/5

---

## Category P: Security, Privacy & Defensive Engineering

### P.1: DNS Rebinding Defense (Pre-Resolved Socket Pinning)
- **Category:** P. Security & Defensive Engineering
- **Description:** Harden outbound HTTP requests by pinning the pre-resolved IP address to the socket connection, completely eliminating DNS rebinding TOCTOU vulnerabilities.
- **Problem Solved:** Advanced SSRF attack where a domain resolves to a public IP during validation, but returns `127.0.0.1` during the actual fetch.
- **Implementation Approach:** Configure `httpx.HTTPTransport` with a custom connection pool that connects directly to the pre-validated IP while sending the target `Host` header.
- **Feasibility:** High
- **Dependencies:** `httpx`
- **Architectural Impact:** Update `src/ingestion/ssrf.py`.
- **Risks/Pitfalls:** TLS SNI handshake validation; verify certificate matches original hostname.
- **Effort:** Medium (M)
- **Value to NewsLens:** 5/5

---

## Category Q: Observability, Telemetry & Operations

### Q.1: Prometheus Standard `/metrics` Exporter
- **Category:** Q. Observability & Operations
- **Description:** Expose standard Prometheus metrics: request latencies, ingestion throughput, circuit-breaker states, and database pool statistics.
- **Problem Solved:** Enables enterprise monitoring and alerting via standard Grafana/Prometheus infrastructure without log scraping.
- **Implementation Approach:** Use `prometheus-fastapi-instrumentator` mounted at `/metrics` with basic auth protection.
- **Feasibility:** High
- **Dependencies:** `prometheus-fastapi-instrumentator`
- **Architectural Impact:** Added to `backend/main.py`.
- **Risks/Pitfalls:** Secure route to prevent internal telemetry exposure.
- **Effort:** Small (S)
- **Value to NewsLens:** 4/5

---

## Category R: Testing, Evaluation & QA

### R.1: Automated Benchmark Regression Quality Gate in CI
- **Category:** R. Testing & QA
- **Description:** Enforce latency thresholds in GitHub Actions CI: fail the build if `/api/v1/articles` p95 exceeds 50ms or if classification inference exceeds 25ms.
- **Problem Solved:** Prevents silent performance regressions (like the unindexed sort issue fixed in Master Prompt 13) from slipping into releases.
- **Implementation Approach:** Execute `scripts/benchmark_db.py` in CI workflow with strict assertions on p95 metrics.
- **Feasibility:** High
- **Dependencies:** GitHub Actions, `scripts/benchmark_db.py`
- **Architectural Impact:** CI pipeline update.
- **Risks/Pitfalls:** Runner compute variance; use relaxed margins (e.g. 75ms) to prevent flakiness.
- **Effort:** Small (S)
- **Value to NewsLens:** 4/5

---

## Category S: UX, UI & Data Visualization

### S.1: Interactive Narrative Timeline Scrubber in Evidence Graph
- **Category:** S. UX & Data Visualization
- **Description:** Time slider on `EvidenceCoverage.tsx` allowing analysts to scrub through hours/days and watch news story clusters form, propagate, and peak in real time.
- **Problem Solved:** Static graphs show relationships but fail to explain the temporal sequence of who reported the story first.
- **Implementation Approach:** Filter Cytoscape graph nodes dynamically based on slider timestamp state in React.
- **Feasibility:** High
- **Dependencies:** Cytoscape.js, React state
- **Architectural Impact:** Frontend component enhancement.
- **Risks/Pitfalls:** Re-layout costs; preserve node coordinates while toggling opacity/visibility.
- **Effort:** Medium (M)
- **Value to NewsLens:** 5/5

---

## Category T: Academic, Open-Source & Community Engineering

### T.1: Open Indian News Provenance Benchmark & Dataset Card
- **Category:** T. Academic & Community Engineering
- **Description:** Curate and publish a standardized, privacy-preserving benchmark dataset of Indian news syndication trees and veracity annotations on Hugging Face.
- **Problem Solved:** Establishes NewsLens as the authoritative academic baseline for Indian computational journalism and NLP research.
- **Implementation Approach:** Export anonymized article clusters with verified provenance metadata and evaluation scripts under an open research license.
- **Feasibility:** High
- **Dependencies:** Dataset export script
- **Architectural Impact:** New directory `datasets/indian_news_provenance_2026/`.
- **Risks/Pitfalls:** Ensure zero copyrighted full article bodies are redistributed; publish URLs, extraction hashes, and metadata only.
- **Effort:** Medium (M)
- **Value to NewsLens:** 5/5
