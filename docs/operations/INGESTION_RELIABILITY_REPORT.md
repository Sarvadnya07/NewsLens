# NewsLens 2.0 — Ingestion Reliability Report

**Audit Date:** 2026-12-08

## 1. Verified Local & Mocked Controls
- **Provider Isolation & Circuit Breakers:** Verified via `tests/test_ingestion_reliability.py` and `tests/test_gdelt_newsdata_hardening.py` (bounded retries, `Retry-After` cap, durable cooldowns in `provider_runtime_state`).
- **Idempotency & Deduplication:** URL canonicalization and SQLite `ON CONFLICT` upserts prevent duplicate rows (`tests/test_backend_validation.py`).
- **Single-Flight Protection:** `RefreshCoordinator` + `IngestionOrchestrator` prevent concurrent duplicate refresh fan-outs (returning HTTP `409 CONFLICT` when a refresh is already active).

## 2. Live Schedule & Public Ingestion Status
- **UNVERIFIED:** No live scheduled ingestion worker or public deployment was accessible in this session, and `GDELT_LIVE_TESTS=0` / `NEWSDATA_LIVE_TESTS=0` remained disabled. Live scheduled execution and real-world data freshness on a public deployment cannot be attested here.
