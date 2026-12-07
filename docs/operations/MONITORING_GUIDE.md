# NewsLens 2.0 — Production Monitoring Guide

## 1. Built-In Health & Observability Endpoints
- **Liveness:** `GET /api/v1/health` — confirms the FastAPI process is responding (`200 OK`).
- **Readiness:** `GET /api/v1/health/ready` — verifies SQLite database connectivity (`service.db.ping()`) and SHA-256-verified ML model availability (`service.ml_model.is_ready`). Returns `503 Service Unavailable` when either critical dependency is down.
- **Ingestion Telemetry:** `GET /api/v1/ingestion/status` — reports per-provider status, last attempt/success timestamps, circuit-breaker state, cooldown remaining, and recent execution history.
- **Search Index Health:** `GET /api/v1/articles/search/health` — reports bidirectional FTS5 vs. canonical table integrity.

## 2. Structured Logging & Request Correlation
- `backend/main.py::request_context_middleware` assigns or validates `X-Request-ID` on every request, logs method, route template, HTTP status, and `duration_ms` without logging `X-Admin-Key`, API keys, or credentials.
- `src/config.py::redact_secret` and `sanitize_text` scrub query-parameter keys and `Bearer` tokens from diagnostic logs.

## 3. Recommended Free-Tier External Uptime Checks
- Poll `GET /api/v1/health/ready` at >= 5-minute intervals (avoids excessive cold-start wakeups or rate-limit pressure on free tiers).
- Alert on 2 consecutive non-200 responses or `data.ready != true`.
