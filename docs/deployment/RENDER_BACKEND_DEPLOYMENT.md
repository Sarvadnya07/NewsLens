# NewsLens 2.0 — Render Backend Deployment Guide (Free Web Service, ₹0)

## 1. Render Configuration ([render.yaml](../../render.yaml))
- **Service URL:** `https://newslens-api-w81u.onrender.com`
- **Service Type:** Web Service (`Free` plan, `₹0` / month)
- **Runtime:** Python `3.12.8`
- **Build Command:** `pip install --upgrade pip && pip install -r requirements.txt`
- **Start Command:**
  ```bash
  python scripts/prepare_demo_db.py && uvicorn backend.main:app --host 0.0.0.0 --port $PORT --timeout-graceful-shutdown 15
  ```
- **Liveness Path:** `/api/v1/health` (HTTP 200 when FastAPI process is up)
- **Readiness Path:** `/api/v1/health/ready` (HTTP 200 when SQLite is connected and ML model is loaded; HTTP 503 with structured diagnostics otherwise)

## 2. Demo Snapshot & Read-Only Portfolio Strategy
- Render Free instances use an **ephemeral filesystem**. `scripts/prepare_demo_db.py` copies the committed, compacted SQLite snapshot (`deploy/demo_snapshot.db`, 2,514 articles + 8 fact-check claims) to `/tmp/newslens.db` on startup and verifies migrations (`001`–`006`).
- Any temporary writes made during a session reset cleanly when the container spins down or redeploys.
- Automatic/live external ingestion is disabled via environment variables (`NEWSDATA_ENABLED=false`, `GDELT_ENABLED=false`, `PIB_ENABLED=false`, `ABP_RSS_ENABLED=false`, `AMAR_UJALA_RSS_ENABLED=false`).
- Committed ML artifacts (`models/classifier.joblib`, `models/tfidf_vectorizer.joblib`) are verified against `models/manifest.json` SHA-256 checksums.

## 3. Environment Variables (Render Dashboard)
| Key | Value | Notes |
| :--- | :--- | :--- |
| `PYTHON_VERSION` | `3.12.8` | Matches `.python-version`. |
| `APP_ENV` | `production` | Enforces fail-closed security validation. |
| `APP_DEBUG` | `false` | Required `false` in production. |
| `NEWSLENS_DB_PATH` | `/tmp/newslens.db` | Writable ephemeral SQLite path seeded from `deploy/demo_snapshot.db`. |
| `NEWSLENS_FACT_CHECKS_PATH` | `data/fact_checks.json` | Curated fact-check corpus. |
| `ADMIN_API_KEY` | `<32+ char random secret>` | Stored exclusively in Render secrets (never committed or exposed to Vercel). |
| `CORS_ORIGINS` | `https://news-lens-sarvadnya07s-projects.vercel.app,https://news-lens-git-main-sarvadnya07s-projects.vercel.app` | Comma-separated or JSON list of exact HTTPS Vercel origins (no trailing slash, never `*`). |
| `REQUIRE_ADMIN_AUTH_FOR_INGESTION` | `true` | Protects `/api/v1/ingestion/refresh` with `X-Admin-Key`. |
| `REQUIRE_ADMIN_AUTH_IN_DEV` | `true` | Disables local bypass. |
| `ALLOW_UNAUTHENTICATED_ADMIN_IN_DEV` | `false` | Disables unauthenticated admin access. |
| `NEWSDATA_ENABLED`, `GDELT_ENABLED`, `PIB_ENABLED`, `ABP_RSS_ENABLED`, `AMAR_UJALA_RSS_ENABLED` | `false` | Disables live external ingestion on the public portfolio demo. |

## 4. Cold-Start & Recovery Procedure
- Render Free spins down after 15 minutes of inactivity; the first request after spin-down can take `45–75s`.
- Verify liveness and readiness separately:
  ```bash
  curl -i https://newslens-api-w81u.onrender.com/api/v1/health
  curl -i https://newslens-api-w81u.onrender.com/api/v1/health/ready
  ```
- If `/api/v1/health/ready` returns `503`, inspect `data.database` and `data.ml_model` in the JSON body to isolate SQLite vs ML artifact issues without restarting blindly.
