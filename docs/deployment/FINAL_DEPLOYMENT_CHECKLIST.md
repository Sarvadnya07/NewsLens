# NewsLens 2.0 — Final Deployment Checklist (Vercel + Render)

## Pre-Deploy Local Verification
- [x] `frontend/vercel.json` and root `vercel.json` configured strictly for Vite SPA routing (no Vercel FastAPI serverless target).
- [x] `.nvmrc` aligned to `24` matching `frontend/package.json` (`>=24.0.0`) and CI (`node-version: '24'`).
- [x] `frontend/src/services/api.ts` normalizes `VITE_API_BASE_URL`, enforces fail-fast validation on Vercel production builds (`frontend/vite.config.ts`), and uses a dedicated `75s` timeout + `503` payload parsing for `/health/ready`.
- [x] `frontend/src/components/layout/AppLayout.tsx` distinguishes `Backend waking up`, `Backend offline`, `Database unavailable`, `ML model unavailable`, `Service degraded`, `Connection restored`, and `API Synchronized` with bounded exponential backoff.
- [x] `render.yaml` configured for `plan: free`, `APP_ENV=production`, `APP_DEBUG=false`, `NEWSLENS_DB_PATH=/tmp/newslens.db`, and disabled auto-ingestion.
- [x] `deploy/demo_snapshot.db` verified read-only (`PRAGMA integrity_check` = `ok`, `2,514` articles, `8` fact-check claims).
- [x] `src/config.py` accepts comma-separated or JSON `CORS_ORIGINS` strings and rejects `*` in production.
- [x] Zero `ADMIN_API_KEY` exposure in `frontend/dist/assets/*.js`.

## Manual Dashboard Actions Required
- [ ] **Vercel Project Settings (`news-lens`):**
  - Set **Root Directory** to `frontend`.
  - Set **Framework Preset** to `Vite`.
  - Set **Node.js Version** to `24.x`.
  - Add Environment Variable `VITE_API_BASE_URL=https://newslens-api-w81u.onrender.com/api/v1` (Production & Preview).
- [ ] **Render Environment (`newslens-api`):**
  - Set `CORS_ORIGINS=https://news-lens-sarvadnya07s-projects.vercel.app,https://news-lens-git-main-sarvadnya07s-projects.vercel.app` (plus any custom domain, comma-separated, no trailing slashes).
- [ ] **Trigger Redeploy & Verify End-to-End:**
  - Redeploy Vercel frontend without build cache after setting `VITE_API_BASE_URL`.
  - Run `python scripts/verify_public_deployment.py --frontend-url https://news-lens-sarvadnya07s-projects.vercel.app --backend-url https://newslens-api-w81u.onrender.com`.
