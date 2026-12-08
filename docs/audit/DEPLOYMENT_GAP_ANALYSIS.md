# NewsLens 2.0 — Deployment Gap Analysis

| Area | Current State | Gap / Limitation | Mitigation / Decision |
| :--- | :--- | :--- | :--- |
| **Container Runtime** | `Dockerfile`, `frontend/Dockerfile`, `compose.yaml` configured with non-root user (`appuser`), healthchecks, and isolated bridge network. | Docker daemon build/runtime was not executed in this local Windows CLI session. | Verified `Dockerfile` manifest copy fix (`models/manifest.json`) and simulated production `uvicorn` + migrations + smoke tests locally. |
| **Serverless (`vercel.json`)** | `vercel.json` defines `fastapi` + `vite` services. | Serverless functions have ephemeral filesystems and cannot host persistent SQLite WAL databases for ingestion. | Documented in `docs/deployment/PRODUCTION_ARCHITECTURE.md`: use `compose.yaml` / persistent-volume container host for production; do not deploy stateful SQLite to serverless. |
| **Background Worker** | Ingestion runs synchronously inside single-flight `RefreshCoordinator` / durable `IngestionOrchestrator` lock on SQLite. | No separate Celery/Redis worker queue process. | Acceptable for single-instance deployment with bounded timeouts and durable SQLite lease recovery; external scheduler/cron can call `POST /api/v1/ingestion/refresh` with `X-Admin-Key`. |
| **External Live Credentials** | `NEWSDATA_API_KEY` etc. are unset in local environment. | Live external API calls gated by `*_LIVE_TESTS=0`. | All 415 offline/mocked tests pass; live provider calls require valid runtime keys. |
