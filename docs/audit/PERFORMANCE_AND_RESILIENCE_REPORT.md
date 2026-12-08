# NewsLens 2.0 — Performance and Resilience Report

**Measurement Date:** 2026-12-08  
**Environment:** Windows x64, Python 3.12, SQLite WAL, in-process FastAPI `TestClient` (`scripts/benchmark_performance.py --iterations 30 --concurrency 4`)

## 1. Measured API Latency

| Endpoint | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) |
| :--- | :--- | :--- | :--- | :--- |
| `GET /api/v1/health` | 10.45 | 12.57 | 12.60 | 12.60 |
| `GET /api/v1/dashboard/summary` | 48.31 | 73.96 | 92.73 | 92.73 |
| `GET /api/v1/articles?page=1&page_size=20` | 14.78 | 40.62 | 45.86 | 45.86 |
| `GET /api/v1/coverage/graph?limit=50` | 43.30 | 62.97 | 65.27 | 65.27 |
| `GET /api/v1/ingestion/status` | 96.54 | 203.58 | 255.30 | 255.30 |

## 2. Resilience Behaviors Verified
- **Provider Isolation & Circuit Breakers:** Unavailable or rate-limited GDELT/NewsData/RSS providers isolate failures without crashing the API (`tests/test_ingestion_reliability.py`, `tests/test_gdelt_newsdata_hardening.py`).
- **FTS5 Fallback:** Corrupted or missing FTS5 virtual tables fall back to parameterized relational `LIKE` queries with `search_degraded=true` (`tests/test_fts5_search.py`).
- **Payload & Query Bounds:** ML screening caps input at `20,000` characters (`src/ml/predict.py`); FTS5 query parser caps queries at `500` characters and `30` tokens (`src/search/query_parser.py`).
- **Limitations:** Benchmarks were measured in-process with `TestClient` at concurrency 4 on local Windows SSD; production network/TLS latency and multi-user contention under Caddy should be validated on the target host.
