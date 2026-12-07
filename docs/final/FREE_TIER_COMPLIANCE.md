# NewsLens 2.0 — Free-Tier Compliance

**Audit Date:** 2026-12-08

## External Provider Quota Guardrails
- **NewsData.io:** `NEWSDATA_DAILY_BUDGET=50`, `NEWSDATA_15MIN_BUDGET=10`, `NEWSDATA_MIN_REFRESH_INTERVAL=60.0s`. Enforced durably across processes in SQLite `provider_request_log` with automatic abandoned-lease recovery.
- **GDELT 2.0 DOC API:** `GDELT_MIN_INTERVAL_SECONDS=6.0s`, `GDELT_FAILURE_THRESHOLD=2`, `GDELT_CIRCUIT_COOLDOWN_SECONDS=30.0s` (capped at `900.0s`). Enforced durably in `provider_runtime_state`.
- **No Auto-Upgrade:** Exhausted quotas return controlled `rate_limited` telemetry and never auto-enable paid tiers.
- **Live Hosting Limits:** Unverified live because no public hosting account is connected in this session.
