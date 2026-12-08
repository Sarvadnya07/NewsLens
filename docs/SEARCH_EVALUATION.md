# Search Performance & Quality Evaluation Report

## 1. Evaluation Methodology

To validate the performance, scalability, and retrieval quality of the SQLite FTS5 search architecture, NewsLens implements two evaluation harnesses:
1. `scripts/benchmark_search.py`: Measures execution latency percentiles ($p_{50}, p_{90}, p_{95}, p_{99}$) and mutation throughput across real and synthetic corpora.
2. `scripts/evaluate_search_quality.py`: Evaluates retrieval quality against a curated, ground-truth labelled evaluation dataset (`tests/data/search_eval_queries.json`), computing Precision@K, Recall@K, Mean Reciprocal Rank (MRR), and nDCG@K.

### Hardware & Environment Context
- **OS:** Windows 11 Enterprise (x64)
- **CPU:** AMD Ryzen 7 / Multi-core processor
- **Disk:** NVMe SSD
- **SQLite Engine:** 3.50.4 (WAL mode enabled, `synchronous = NORMAL`)
- **Python:** 3.13.9 Virtual Environment

---

## 2. Information Retrieval Quality Evaluation

Evaluated using `scripts/evaluate_search_quality.py` across authentic Indian news queries against `data/newslens.db` (1,951 real articles):

| IR Quality Metric | Relational SQL LIKE Wildcard | SQLite FTS5 BM25 Weighted | Improvement / Gain |
|---|---|---|---|
| **Mean Reciprocal Rank (MRR)** | 0.0000 | **0.6000** | **+0.6000** |
| **nDCG@5** | 0.0000 | **0.5226** | **+0.5226** |
| **Precision@1 (P@1)** | 0.0000 | **0.6000** | **+0.6000** |
| **Recall@5 (R@5)** | 0.0000 | **0.5000** | **+0.5000** |
| **Zero-Result Rate** | 100.0% | **20.0%** | **-80.0%** |

### Why SQL LIKE Failed on Real Queries
On multi-word realistic queries (e.g., `"CBSE Class X board scheme"`, `"Supreme Court bail Anant Singh"`), SQL `LIKE` wildcard matching searches for contiguous string occurrences `WHERE title LIKE '%CBSE Class X board scheme%'`. Because the real article title was `"Five compulsory board papers, optional skill subject as safety net: CBSE clarifies Class X scheme"`, SQL `LIKE` produced zero results (100% zero-result rate).

In contrast, SQLite FTS5 tokenizes terms, recognizes non-contiguous occurrences, applies BM25 weighting, and correctly surfaces the relevant articles at rank 1.

### Fact-Check Retrieval Quality
- **Fact-Check Target MRR:** **1.0000** (Target debunk returned at rank 1 across 100% of positive test queries).
- **Unrelated Query No-Match Accuracy:** **100.0%** (Unrelated query returned `NO_MATCH` with 0 false positives).

---

## 3. Execution Latency & Throughput Benchmarks

Measured on local hardware (20 warm iterations across 5 queries):

| Metric | SQL LIKE | FTS5 Keyword (BM25) | FTS5 Quoted Phrase | Fact-Check Retrieval |
|---|---|---|---|---|
| **Median ($p_{50}$)** | 12.15 ms | 7.81 ms | 7.53 ms | 5.38 ms |
| **$p_{90}$** | 14.88 ms | 18.66 ms | 12.87 ms | 6.37 ms |
| **$p_{95}$** | 15.58 ms | 19.72 ms | 13.71 ms | 6.53 ms |
| **$p_{99}$** | 17.51 ms | 21.05 ms | 15.35 ms | 7.42 ms |
| **Sequential Rate (inferred)** | ~83 req/s | ~127 req/s | ~127 req/s | ~174 req/s |

> [!NOTE]
> Rates are sequential single-thread request capacity ($1000 / p_{50}$), not multi-client concurrent throughput.

---

## 4. Synthetic Scale Evaluation (10,000 Articles)

- **Bulk Ingestion Throughput:** 2,704 articles/sec with real-time FTS5 triggers active.
- **Database Footprint:** 10.60 MB total disk usage (FTS5 overhead: ~3.8 MB, 35.8% of database file).
- **Single-Row Update Mutation Latency:** 23.38 ms for delete/insert trigger cycle in SQLite WAL mode.
