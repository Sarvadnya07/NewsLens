# NewsLens 2.0 — Free-Tier Resource Report

**Audit Date:** 2026-12-08

## 1. Configured External Provider Quotas & Safe Exhaustion Behavior

| Provider | Free-Tier / Configured Limits (`src/config.py`) | Exhaustion / Failure Behavior |
| :--- | :--- | :--- |
| **NewsData.io** | `NEWSDATA_DAILY_BUDGET=50`, `NEWSDATA_15MIN_BUDGET=10`, `NEWSDATA_MIN_REFRESH_INTERVAL=60.0s`, `NEWSDATA_MAX_PAGES=2` | Durable SQLite reservation (`provider_request_log`) blocks excess calls across processes and returns controlled `rate_limited` status without throwing unhandled exceptions. |
| **GDELT 2.0 DOC API** | `GDELT_MIN_INTERVAL_SECONDS=6.0s`, `GDELT_MAX_RETRIES=3`, `GDELT_FAILURE_THRESHOLD=2`, `GDELT_CIRCUIT_COOLDOWN_SECONDS=30.0s` (capped at `900.0s`) | Durable `provider_runtime_state` circuit breaker prevents burst 429s and isolates failures from RSS/other providers. |
| **RSS Feeds (PIB, ABP, Amar Ujala)** | `INTEGRATION_REQUEST_TIMEOUT=20.0s`, SSRF-pinned transport (`src/ingestion/transport.py`) | Per-feed failure isolation; feed failure logs warning and preserves remaining feeds. |

## 2. Hosting Free-Tier Constraints (Unverified Live)
- Because no live hosting provider account is connected in this session, actual hosting-tier sleeping behavior, cold-start latency, build minutes, and egress bandwidth limits could **not** be measured against a live public host.
- **SQLite Constraint:** Serverless/ephemeral free tiers do not persist local SQLite files across redeploys or container sleep cycles; a persistent volume is mandatory.
