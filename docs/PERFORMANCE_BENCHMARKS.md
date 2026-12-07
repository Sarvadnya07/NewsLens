# NewsLens Performance Benchmarks & Load Testing

## 1. Benchmarking Methodology

Performance testing evaluates system throughput and latency distributions across core read endpoints under multi-threaded concurrency. Tests are executed via `scripts/benchmark_performance.py` against a running NewsLens instance populated with production-scale test data.

### Benchmark Harness Design
- **Concurrency:** Multi-threaded worker pool (`concurrent.futures.ThreadPoolExecutor`).
- **Iterations:** 50 requests per endpoint across 5 concurrent workers.
- **Warmup:** Single-request warmup per route to prime SQLite connection caches and FastAPI route dispatchers.
- **Measurement Metrics:**
  - Request success rate.
  - Latency percentiles: min, p50 (median), p90, p95, p99, and max.
  - Overall throughput (Requests Per Second - RPS).

---

## 2. Empirical Benchmark Results

Measured against local FastAPI + SQLite WAL on a developer workstation:

| Endpoint | Method | Requests | Concurrency | p50 (ms) | p90 (ms) | p95 (ms) | p99 (ms) | RPS | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `/api/v1/health` | GET | 50 | 5 | **9.38** | 13.91 | 15.34 | 22.18 | **374.3** | 100% OK |
| `/api/v1/summary` | GET | 50 | 5 | **9.07** | 14.39 | 16.59 | 24.23 | **386.4** | 100% OK |
| `/api/v1/articles` | GET | 50 | 5 | **19.00** | 25.10 | 33.15 | 45.42 | **188.7** | 100% OK |
| `/api/v1/coverage/graph` | GET | 50 | 5 | **34.24** | 42.15 | 48.90 | 67.89 | **106.1** | 100% OK |
| `/api/v1/ingestion/telemetry` | GET | 50 | 5 | **8.59** | 12.04 | 14.88 | 19.34 | **412.0** | 100% OK |

### Key Observations
1. **Sub-35ms p50 Latencies:** All endpoints satisfy the p50 SLO by an order of magnitude. Lightweight status and telemetry endpoints achieve sub-10ms response times.
2. **Stable Tail Latencies:** The p99 tail latency for complex graph queries remains strictly under 70ms.
3. **Zero Request Drop:** 0% packet loss, 0 socket disconnects, 0 database lock timeouts across all concurrent batches.

---

## 3. Database Indexing & EXPLAIN QUERY PLAN Audit

To prevent full table scans as article volume grows into tens of thousands of records, explicit B-tree indexes cover all hot query paths.

Verified in `tests/test_database_performance.py`:

```sql
-- 1. Article lookup by primary ID:
EXPLAIN QUERY PLAN SELECT * FROM articles WHERE id = 'art-123';
-- Result: SEARCH articles USING INDEX sqlite_autoindex_articles_1 (id=?)

-- 2. Article canonical URL deduplication:
EXPLAIN QUERY PLAN SELECT id FROM articles WHERE url = 'https://thehindu.com/news/1';
-- Result: SEARCH articles USING INDEX idx_articles_url (url=?)

-- 3. Multi-provider discovery query:
EXPLAIN QUERY PLAN SELECT * FROM article_discoveries WHERE article_id = 'art-123';
-- Result: SEARCH article_discoveries USING INDEX idx_article_discoveries_article (article_id=?)

-- 4. Provider synchronization runs lookup:
EXPLAIN QUERY PLAN SELECT * FROM ingestion_runs WHERE provider_name = 'gdelt';
-- Result: SEARCH ingestion_runs USING INDEX idx_ingestion_runs_provider (provider_name=?)
```

---

## 4. SQLite WAL Mode & Concurrency Verification

NewsLens enforces Write-Ahead Logging (`PRAGMA journal_mode=WAL`) upon database initialization.

Benefits verified via test suite:
1. **Concurrent Non-Blocking Reads:** Readers do not lock writers, and writers do not block readers. Readers access a point-in-time snapshot of the database.
2. **Online Hot Backups:** Verified via `sqlite3.Connection.backup()`. The active database can be replicated to cold backup storage during active read/write operations without application downtime.
3. **Crash Consistency:** Uncommitted transactions roll back cleanly upon connection termination or exception, leaving the WAL and main database files uncorrupted.

---

## 5. Execution

To reproduce the benchmark locally:

```bash
# Start backend in one terminal
python -m uvicorn backend.main:app --port 8000

# Execute benchmark harness in second terminal
python scripts/benchmark_performance.py --concurrency 5 --requests 50
```
