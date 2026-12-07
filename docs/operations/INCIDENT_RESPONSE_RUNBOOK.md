# NewsLens 2.0 — Incident Response Runbook

| Scenario | Diagnosis | Containment & Recovery |
| :--- | :--- | :--- |
| **Frontend Unavailable** | Check `web` container / Caddy logs and `GET /` HTTP status. | Restart `web` service (`docker compose restart web`); if broken after deploy, roll back image tag. |
| **Backend Unavailable** | Check `GET /api/v1/health` and `api` container logs (`validate_security_configuration` errors, port/volume issues). | Fix invalid `.env` config or roll back `api` container; verify `/api/v1/health/ready`. |
| **Database Unavailable / Corrupted** | `/api/v1/health/ready` returns `503` with `database=unreachable`; inspect SQLite WAL files. | Stop `api`, run `python scripts/restore_db.py --target-db <db> <latest_verified_backup>`, restart `api`. |
| **External Provider Unavailable** | `GET /api/v1/ingestion/status` shows `circuit_state=open` or `provider_unavailable`. | Automatic isolation keeps RSS/API serving; wait for `cooldown_remaining_seconds` or disable failing provider via env. |
| **Invalid Deployment / Migration Failure** | `scripts/migrate.py` or startup fails after release. | Stop `api`, restore pre-release backup (`scripts/restore_db.py`), checkout previous release tag, `docker compose up -d --build`. |
| **Quota Exhaustion** | Provider status shows `rate_limited` / `quota_exceeded`. | Do not enable paid tiers automatically; wait for 15m/daily window reset in `provider_request_log`. |
| **Secret Compromise (`ADMIN_API_KEY` / Provider Key)** | Suspected unauthorized `/ingestion/refresh` or `/integrations/*/refresh` activity. | Immediately rotate `ADMIN_API_KEY` / provider key in `.env` or secret file, restart `api`, and audit access logs by `X-Request-ID`. |
