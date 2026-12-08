# NewsLens 2.0 — Final Deployment Checklist (Vercel + Render)

## Pre-Deploy Local Verification (Completed)
- [x] `frontend/vercel.json` configured for Vite SPA routing (`dist/`, `pnpm install --frozen-lockfile`, `pnpm run build`).
- [x] `frontend/src/services/api.ts` normalizes `VITE_API_BASE_URL` and sets 45s timeout for Render Free cold starts.
- [x] `render.yaml` configured for `plan: free`, `APP_ENV=production`, `APP_DEBUG=false`, `NEWSLENS_DB_PATH=/tmp/newslens.db`, and disabled auto-ingestion.
- [x] `deploy/demo_snapshot.db` generated and verified via `scripts/prepare_demo_db.py` (2,519 articles, 8 fact-checks, migrations `001`–`006`).
- [x] `src/config.py` accepts both JSON arrays and comma-separated `CORS_ORIGINS` strings.
- [x] Zero `ADMIN_API_KEY` exposure in `frontend/dist/assets/*.js`.

## Manual Steps Required in Provider Dashboards (Pending User Execution)
- [ ] **Push branch to GitHub** (with explicit user authorization).
- [ ] **Deploy Backend on Render:** Create New Web Service / Blueprint from repo (`render.yaml`), set `ADMIN_API_KEY` (>= 16 chars) and `CORS_ORIGINS=https://<your-app>.vercel.app`.
- [ ] **Verify Backend Live:** Confirm `GET https://<your-render>.onrender.com/api/v1/health/ready` returns `200` (`ready: true`), and unauthenticated `POST /api/v1/ingestion/refresh` returns `401`.
- [ ] **Deploy Frontend on Vercel:** Import repo, set Root Directory = `frontend`, set `VITE_API_BASE_URL=https://<your-render>.onrender.com/api/v1`, deploy on Hobby plan.
- [ ] **Verify End-to-End Integration:** Open `https://<your-app>.vercel.app`, test Dashboard, News Monitor search, Analyze Article ML screening, Evidence Coverage, and SPA page refresh.
