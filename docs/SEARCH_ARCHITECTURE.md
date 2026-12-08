# NewsLens Search Architecture

## 1. Executive Summary & Design Philosophy

NewsLens is an India-focused news monitoring and misinformation-screening platform designed as a self-contained, zero-cost, locally runnable monolith. In accordance with its architectural principles, NewsLens operates without external dependencies such as Elasticsearch, OpenSearch, Postgres full-text extensions, or hosted vector databases.

Prior to Master Prompt 15, article search in NewsLens relied exclusively on relational SQL `LIKE '%keyword%'` queries. While functionally simple, SQL `LIKE` wildcard matching carries critical deficiencies:
1. **Full-Table Scans ($O(N)$):** Queries cannot leverage B-tree indexes due to leading wildcards, causing scan latency to grow linearly with database size.
2. **Binary Relevance:** Results are unranked; a document mentioning a term once in passing is treated identically to one whose title and body focus entirely on that subject. Multi-word phrase queries fail completely if words are non-contiguous.
3. **No Lexical Normalization or Diacritic Handling:** Case, punctuation, Latin diacritics, and morphology are poorly matched.
4. **No Advanced Query Operators:** Quoted phrases, Boolean negation, and field-specific weighting are impossible without intricate, fragile SQL string concatenation.

To overcome these limitations without sacrificing local execution simplicity, NewsLens adopted **SQLite FTS5 (Full-Text Search 5)** with Okapi BM25 ranking, trigram-aware unicode tokenization, and dual-layer fact-check evidence retrieval.

---

## 2. Epistemological Boundaries & Core Principles

Information retrieval in an evidence-oriented news system carries strict epistemological risks. To prevent algorithmic overreach, NewsLens enforces six mandatory principles:

1. **Search Relevance Is Not Factual Correctness:** A high BM25 score indicates lexical relevance to the query, never truthfulness or editorial credibility.
2. **Absence of Evidence Is Not Evidence of Absence:** The absence of a matching fact-check claim indicates that no recorded debunk exists in the local database—it does not prove the claim is true or false.
3. **Provenance Preservation:** Every search result and evidence snippet retains publisher attribution, publication timestamp, and source URL.
4. **Visibility of Conflicting Evidence:** When multiple fact-checkers report on a topic with differing assessments, all matching records remain visible rather than being collapsed into a synthetic average.
5. **No Opaque Truth Scores:** Ranking metrics are strictly query-relative search signals (BM25, lexical overlap, reciprocal rank). They are never presented as credibility or truth scores.
6. **Graceful Fallback & Degradation:** If FTS5 indexes are damaged, undergoing maintenance, or disabled, the engine falls back transparently to relational SQL matching without service interruption.

---

## 3. High-Level Architecture Diagram

```
                              +-----------------------+
                              |   Frontend Clients    |
                              | (NewsMonitor / Modal) |
                              +-----------+-----------+
                                          |
                                          | HTTP REST (GET /api/v1/articles?q=...)
                                          v
                              +-----------------------+
                              |   FastAPI Backend     |
                              |   (routes/articles)   |
                              +-----------+-----------+
                                          |
                                          v
                              +-----------------------+
                              |      NewsService      |
                              +-----------+-----------+
                                          |
                        +-----------------+-----------------+
                        |                                   |
                  (search_mode="fts")                 (search_mode="like" or FTS fallback)
                        |                                   |
                        v                                   v
             +--------------------+               +--------------------+
             | ArticleSearchEngine|               |  DatabaseManager   |
             +---------+----------+               | (SQL LIKE Fallback)|
                       |                          +---------+----------+
          +------------+------------+                       |
          |                         |                       |
          v                         v                       |
   +--------------+         +---------------+               |
   | QueryParser  |         | SQLite FTS5   |               |
   | (AST/Precedence        | (articles_fts)|               |
   |  Sanitization)         | BM25 Ranking  |               |
   +--------------+         +-------+-------+               |
                                    |                       |
                                    v                       v
                        +---------------------------------------+
                        |      SQLite Database (newslens.db)    |
                        |      - articles (canonical relational)|
                        |      - articles_fts (FTS5 shadow)     |
                        |      - fact_check_claims_fts          |
                        +---------------------------------------+
```

---

## 4. Subsystem Components

### 4.1 Query Parser (`src/search/query_parser.py`)
Responsible for converting raw user text into safe, predictable FTS5 match expressions.
- **Phrase Extraction:** Extracts double-quoted strings (`"reserve bank of india"`) to preserve exact token adjacency.
- **Boolean & Exclusion Parsing:** Recognizes `AND`, `OR`, `NOT`, and prefix `-term` exclusions (e.g., `inflation -fuel`) with strict operator precedence.
- **Syntax Sanitization:** Strips or escapes characters with special FTS5 grammar meaning (`:`, `^`, `{`, `}`) to prevent SQLite parse exceptions and column hijacking.
- **Operator Validation:** Strips consecutive and dangling operators (`AND AND`, `AND term`, `term OR`).
- **DoS Guardrails:** Bounds length to 500 characters and token count to 30 tokens.

### 4.2 Article Search Engine (`src/search/engine.py`)
Executes full-text queries against `articles_fts` and joins back to the canonical `articles` relational table.
- **Weighted BM25 Ranking:**
  $$\text{Score} = \text{bm25}(articles\_fts, 5.0, 2.0, 1.0)$$
  Assigns a $5\times$ weight to title matches, $2\times$ to summary matches, and $1\times$ to publisher matches.
- **Relevance Score Semantics:** Exposes a query-relative lexical score: $\text{relevance\_score} = \text{round}(\max(0.0, -\text{rank}), 4)$. Clearly marked as query-relative and never as factual confidence.
- **Safe Snippet Generation:** Sentinel markers are wrapped around matched terms, HTML-escaped on the backend, and safely converted into React markup on the client without `dangerouslySetInnerHTML`.
- **Relational Fallback:** If SQLite FTS5 encounters an operational error (e.g. table missing or corrupted), queries fall back seamlessly to relational SQL `LIKE` filtering with `search_degraded: true`.

### 4.3 Fact-Check Retrieval Engine (`src/search/fact_check_search.py`)
Provides evidence discovery against historical debunks.
- **Dual-Strategy Retrieval:** Combines full-text FTS5 matching on `fact_check_claims_fts` with BM25Plus token-level lexical scoring from `src/retrieval/fact_check.py`.
- **Distinct Match Semantics:**
  - `DETERMINISTIC_EXACT_MATCH`: Normalized claim text matches query text (Unicode NFKC, lowercased, punctuation and whitespace collapsed).
  - `STRONG_LEXICAL_MATCH`: High token / lexical overlap ($\ge 1.5$ score).
  - `RELATED_CONTEXTUAL_MATCH`: Topical or entity overlap.
  - `NO_MATCH`: Query processed cleanly, but no relevant fact-check claims exist in local storage.
  - `INSUFFICIENT_QUERY`: Query contains fewer than 3 significant tokens.
  - `DATABASE_UNAVAILABLE`: Storage layer error or missing virtual tables (never reported as `NO_MATCH`).
- **Mandatory Match Advisory:** Every response carries an explicit disclaimer that retrieved claims are debunks of similar statements, not automated verdicts on the user's query.

### 4.4 Hybrid Retrieval Extension Interface (`src/search/hybrid.py`)
Defines the decoupled interface for future dense vector embeddings and semantic search.
- **`BaseRetriever` Protocol:** Abstract interface requiring `retrieve(query: str, top_k: int) -> List[SearchResult]`.
- **Reciprocal Rank Fusion (RRF):**
  $$RRF\_Score(d \in D) = \sum_{m \in M} \frac{1}{k + r_m(d)}$$
  Where $k = 60$ and $r_m(d)$ is the 1-based rank of document $d$ in system $m$. Implements deterministic tie-breaking.
  > [!NOTE]
  > Dense vector embedding models are NOT active in this phase; `src/search/hybrid.py` serves strictly as an architectural extension contract.

---

## 5. Storage & Synchronization Mechanism

FTS5 indexes are maintained as standalone virtual tables synchronized with canonical relational tables via SQLite database triggers:
- `articles` $\longleftrightarrow$ `articles_fts`
- `fact_check_claims` $\longleftrightarrow$ `fact_check_claims_fts`

Three SQLite database triggers (`AFTER INSERT`, `AFTER UPDATE`, `AFTER DELETE`) guarantee transactional synchronization between the relational tables and the FTS5 indexes in the same atomic database transaction.

For maintenance and recovery:
- Rebuild Logic: Repopulates virtual tables from canonical storage inside an explicit transaction and executes `'optimize'` to merge b-tree segments.
- Programmatic API: `DatabaseManager.rebuild_fts_indexes()` and `DatabaseManager.check_fts_integrity()`.
- CLI Utility: `python scripts/rebuild_fts.py [--check-only] [--db PATH]`.
- Health Diagnostics: `GET /api/v1/articles/search/health`.

---

## 6. Tokenization Capabilities & Boundaries

SQLite FTS5 uses `unicode61 remove_diacritics 2`. The precise technical boundaries are:
1. **Latin Diacritic Stripping:** Removes Latin accents, umlauts, cedillas, macrons (`Śiva` $\to$ `siva`).
2. **Case Folding:** Folds uppercase to lowercase across all Unicode alphabets.
3. **Same-Script Indic Matching:** Directly indexes and matches Devanagari, Tamil, Bengali, Telugu, and other Indic scripts (`भारत` matches `भारत`).
4. **NO Transliteration:** FTS5 does **NOT** transliterate across scripts (`भारत` will NOT match `Bharat`).
5. **NO Morphological Stemming:** Indic inflected word forms (e.g. `किसानों` vs `किसान`) do not match without prefix wildcards (`किसान*`).
