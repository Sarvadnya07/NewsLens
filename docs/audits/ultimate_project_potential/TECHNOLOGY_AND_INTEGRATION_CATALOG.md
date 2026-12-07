# NewsLens: Technology & Integration Catalog

**Audit Date:** November 15, 2026  
**Auditor:** Technical Architecture & Infrastructure Engineering Team  
**Design Constraint:** Zero recurring cloud bill, 100% self-hosted compatibility, commodity CPU performance  

---

## 1. Natural Language Processing & Machine Learning Libraries

| Library / Tool | Primary Purpose | RAM Overhead | Inference Latency | License | Verdict & Feasibility |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`fasttext-wheel` (LID-176)** | Indic & global language identification (176 languages) | ~5 MB (compressed `.ftz`) | <0.5 ms / doc | MIT / BSD | **ADOPT (P0)**. Negligible footprint, instant language tagging, prevents pipeline crashes on Hindi/Tamil. |
| **`scikit-learn` (`CalibratedClassifierCV`)** | Platt scaling / Isotonic probability calibration | 0 MB (built-in) | <0.1 ms / doc | BSD-3 | **ADOPT (P0)**. Already in dependencies; transforms raw logits into true statistical probabilities. |
| **`bge-small-en-v1.5` (via `fastembed` / ONNX)** | Compact 384-dim sentence embeddings for fact-check retrieval | ~70 MB | ~8-12 ms / query (CPU) | Apache 2.0 | **ADOPT (P1)**. Highly accurate, avoids PyTorch bloat, runs fully locally on commodity dual-core CPUs. |
| **`aksharamukhi`** | Script conversion & Roman-to-Devanagari transliteration | ~15 MB | ~2 ms / doc | Apache 2.0 | **ADOPT (P1)**. Solves the Hinglish/transliterated misinformation gap without neural networks. |
| **`spaCy` (`en_core_web_sm`)** | Named Entity Recognition (NER) for Indian ministries, politicians, places | ~18 MB | ~5-10 ms / doc | MIT | **ADOPT (P2)**. Standard, fast, extracts entities for knowledge graph and filters. |
| **`indic-bert` (AI4Bharat)** | Deep contextual Indic representation across 12 Indian languages | ~280 MB | ~45-60 ms / doc (CPU) | MIT | **CONDITIONAL (P3)**. Best for multilingual accuracy, but requires batching due to CPU latency. |
| **`IndicTrans2`** | Neural machine translation (English to/from Indic languages) | >1.2 GB | ~350 ms / doc | MIT | **REJECT / DEFER**. Excessive RAM for baseline NewsLens deployment; violates zero-footprint goal. |

---

## 2. Search, Retrieval & Storage Engines

| Engine / Component | Architecture Role | Resource Impact | License | Implementation Path | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **SQLite FTS5** | Sub-millisecond full-text search with BM25 ranking across articles | Built-in to Python SQLite; ~15% DB size overhead | Public Domain | Add virtual table `articles_fts` synchronized via triggers | **ADOPT IMMEDIATELY (P0)**. Eliminates slow SQL `LIKE %query%` scans. |
| **`rank_bm25` (BM25Plus)** | Lexical fact-check claim retrieval | In-memory (~2 MB for 10k claims) | <1 ms / query | Apache 2.0 | **RETAIN & UPGRADE (P0)**. Excellent baseline; upgrade corpus source from static JSON to SQLite. |
| **`fastembed`** | Lightweight ONNX vector generation (no PyTorch) | ~80 MB RAM | Apache 2.0 | Direct Python import; zero CUDA required | **ADOPT (P1)**. Perfect fit for CPU vector generation. |
| **`sqlite-vec` / `sqlite-vss`** | Vector search extension embedded directly in SQLite | ~10 MB RAM | MIT | Loadable C-extension for SQLite | **ADOPT (P1)**. Unifies relational and vector search in a single file (`newslens.db`). |
| **`ChromaDB` / `Qdrant`** | Dedicated external vector databases | 250 MB - 600 MB RAM | Apache 2.0 | Docker container service | **REJECT FOR BASELINE**. Unnecessary operational complexity for <50,000 claims. |
| **`DuckDB`** | Embedded OLAP analytical queries (cross-source timeline aggregations) | ~25 MB RAM | MIT | Python library reading directly from SQLite | **EVALUATE FOR P3**. Great for fast analytical dashboards and data science. |
| **`PostgreSQL` + `pgvector`** | Production relational + vector database | ~120 MB RAM | PostgreSQL / PostgreSQL | Full external database server | **TIER 2 ENTERPRISE (P4)**. Provide optional backend adapter for enterprise deployments. |

---

## 3. Ingestion, Parsing & Web Extraction

| Library / Tool | Capability | Performance / Robustness | License | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| **`trafilatura`** | State-of-the-art web article body & metadata extraction | Extremely clean text; 85% boilerplate stripping accuracy; 15-30ms / page | Apache 2.0 | **ADOPT (P0)**. Vastly superior to basic regex; extracts full text from wire articles. |
| **`feedparser`** | Universal RSS / Atom feed ingestion | Robust against broken XML feeds | BSD-2 | **RETAIN (Verified)**. Core of current RSS subsystem. |
| **`curl_cffi`** | Resilient HTTP client with browser TLS fingerprinting | Evades naive Cloudflare/WAF bot blocks on public news wires | MIT | **EVALUATE (P2)**. Valuable fallback if upstream news wires block standard `httpx` User-Agents. |
| **`pdfplumber`** | PDF text and table extraction for government gazettes | High accuracy on digital PDFs; ~100ms / page | MIT | **ADOPT FOR GAZETTES (P2)**. Enables parsing official Indian gazette releases. |
| **`playwright` (headless)** | Headless browser for JavaScript-heavy dynamic news sites | High RAM (>400 MB per browser instance); slow (1-3s / page) | Apache 2.0 | **RESTRICT TO TESTING**. Do not use in production ingestion pipeline; causes high resource drain. |

---

## 4. Indian Public APIs & Civic Data Sources

| Source / API | Ingestion Method | Reliability & Frequency | Auth / Quotas | Strategic Value |
| :--- | :--- | :--- | :--- | :--- |
| **PIB RSS & Releases (`pib.gov.in`)** | RSS / Scraper | High; multiple releases per hour | Free / Public | **CRITICAL (P0)**. Official Government of India rebuttal wire. |
| **Accredited Fact-Checkers (Alt News, BOOM, Quint)** | RSS / Structured Schema | High; 5-15 debunks daily | Free / Public feeds | **CRITICAL (P0)**. Solves static fact-check bottleneck. |
| **Data.gov.in (Open Govt Data)** | REST API (JSON) | Medium; periodic server timeouts | Free API Key required | **MODERATE (P2)**. Useful for census, district, and statistical verification. |
| **PRS Legislative Research (`prsindia.org`)** | Web Scraper / RSS | High; aligns with parliament sessions | Public | **HIGH (P2)**. Verifies parliamentary bills, acts, and official legislative status. |
| **Election Commission of India (ECI)** | Web Scraper / Public Notices | High during electoral cycles | Public | **HIGH (P3)**. Crucial for monitoring model code of conduct violations and election rumors. |
| **Indian Kanoon (`indiankanoon.org`)** | REST API / Scraper | High; comprehensive court judgments | Commercial API / Public web | **MODERATE (P3)**. Cross-checks legal rumors against Supreme Court and High Court judgments. |

---

## 5. Architectural Licensing & Resource Governance

All recommended additions strictly adhere to permissive open-source licensing:
- **No GPLv3 viral contamination:** All proposed libraries (FastText, Trafilatura, FastEmbed, Aksharamukhi, SQLite FTS5) are licensed under MIT, BSD, or Apache 2.0, preserving complete freedom for private, commercial, or academic deployment.
- **Resource Footprint Ceiling:**
  - Base NewsLens (Current): ~180 MB RAM, <2% idle CPU.
  - NewsLens with P0 + P1 Upgrades (FTS5 + FastText + FastEmbed + Trafilatura): ~320 MB RAM, <5% idle CPU.
  - Feasible on a $5/month single-core VPS or local developer laptop with zero external costs.
