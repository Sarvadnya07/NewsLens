# NewsLens 2.0 — Performance Audit

**Audit Date:** 2026-12-08  
**Environment:** Windows x64, Python 3.12, SQLite WAL, in-process FastAPI `TestClient`

## Measured API Latency (`scripts/benchmark_performance.py --iterations 30 --concurrency 4`)

| Endpoint | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) |
| :--- | :--- | :--- | :--- | :--- |
| `GET /api/v1/health` | 10.45 | 12.57 | 12.60 | 12.60 |
| `GET /api/v1/dashboard/summary` | 48.31 | 73.96 | 92.73 | 92.73 |
| `GET /api/v1/articles?page=1&page_size=20` | 14.78 | 40.62 | 45.86 | 45.86 |
| `GET /api/v1/coverage/graph?limit=50` | 43.30 | 62.97 | 65.27 | 65.27 |
| `GET /api/v1/ingestion/status` | 96.54 | 203.58 | 255.30 | 255.30 |

## Methodology & Limitations
- Measured in-process via `TestClient` at concurrency 4; excludes external network/TLS round-trip time and live upstream provider latency.
- FTS5 search benchmarks (`scripts/benchmark_search.py`) and IR quality (`scripts/evaluate_search_quality.py`) are recorded in `docs/SEARCH_QUALITY_EVALUATION.md`.
