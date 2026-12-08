# NewsLens 2.0 — Render Backend Deployment Guide (Free Web Service, ₹0)

## 1. Render Configuration ([render.yaml](../../render.yaml))
- **Service Type:** Web Service (`Free` plan, `₹0` / month)
- **Runtime:** Python `3.12.8`
- **Build Command:** `pip install --upgrade pip && pip install -r requirements.txt`
- **Start Command:**
  ```bash
  python scripts/prepare_demo_db.py && uvicorn backend.main:app --host 0.0.0.0 --port $PORT --timeout-graceful-shutdown 15
  ```
- **Health Check Path:** `/api/v1/health`

## 2. Demo Snapshot & Read-Only Portfolio Strategy
- Render Free instances use an **ephemeral filesystem**. `scripts/prepare_demo_db.py` copies the committed, compacted SQLite snapshot (`deploy/demo_snapshot.db`, 2,519 articles + 8 fact-checks) to `/tmp/newslens.db` on startup and verifies migrations (`001`–`006`).
- Any temporary writes made during a session reset cleanly when the container spins down or redeploys.
- Automatic/live external ingestion is disabled via environment variables (`NEWSDATA_ENABLED=false`, `GDELT_ENABLED=false`, `PIB_ENABLED=false`, `ABP_RSS_ENABLED=false`, `AMAR_UJALA_RSS_ENABLED=false`).

## 3. Environment Variables (Render Dashboard)
| Key | Value | Notes |
| :--- | :--- | :--- |
| `PYTHON_VERSION` | `3.12.8` | Matches `.python-version`. |
| `APP_ENV` | `production` | Enforces fail-closed security validation. |
| `APP_DEBUG` | `false` | Required `false` in production. |
| `NEWSLENS_DB_PATH` | `/tmp/newslens.db` | Writable ephemeral SQLite path seeded from `deploy/demo_snapshot.db`. |
| `NEWSLENS_FACT_CHECKS_PATH` | `data/fact_checks.json` | Curated fact-check corpus. |
| `ADMIN_API_KEY` | `<32+ char random secret>` | Set in Render Secret / Environment (never committed). |
| `CORS_ORIGINS` | `https://<your-app>.vercel.app` | Comma-separated or JSON list of allowed Vercel origins. |
| `REQUIRE_ADMIN_AUTH_FOR_INGESTION` | `true` | Protects `/api/v1/ingestion/refresh` with `X-Admin-Key`. |
| `REQUIRE_ADMIN_AUTH_IN_DEV` | `true` | Disables local bypass. |
| `ALLOW_UNAUTHENTICATED_ADMIN_IN_DEV` | `false` | Disables unauthenticated admin access. |
| `NEWSDATA_ENABLED`, `GDELT_ENABLED`, `PIB_ENABLED`, `ABP_RSS_ENABLED`, `AMAR_UJALA_RSS_ENABLED` | `false` | Disables live external ingestion on the public portfolio demo. |
