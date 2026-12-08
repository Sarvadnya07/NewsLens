# NewsLens 2.0 — Live Deployment Report (Vercel Hobby + Render Free)

**Report Date:** 2026-12-08  
**Git Branch:** `main`  
**Base Remediation Commit:** `2ca72513ae7fe2940813bd0ab978a2e940ab6a8b`  
**Remote:** `https://github.com/Sarvadnya07/NewsLens.git`  
**Final Classification:** **C. LOCALLY VERIFIED / BLOCKED AT PROVIDER DASHBOARD AUTH** *(GitHub push completed; Render and Vercel live dashboard provisioning requires user sign-in)*

---

## 1. Completed Phases

### Phase 1 — Final Git & Pre-Push Verification (PASS)
- `cd frontend && pnpm install --frozen-lockfile`: Passed (`354 ms`, `pnpm v11.20.0`).
- `cd frontend && pnpm run lint && pnpm run build && pnpm run test`: Passed (`0` oxlint warnings/errors, Vite build `508 ms`, `28` Vitest tests passed).
- `ruff check .` & `ruff format --check .`: Passed (`273` files formatted).
- `mypy backend src`: Passed (`0` issues in `61` source files).
- `bandit -r src backend scripts -ll`: Passed (`0` Medium/High issues).
- Contract parity (`export_openapi.py --check`, `check_doc_routes.py`, `check_frontend_contract.py`): Passed (`24` OpenAPI paths, `25` operations, `27` schemas).
- `pytest tests/ -q`: **415 passed, 4 skipped** (opt-in live network tests gated by `*_LIVE_TESTS=0`).
- Secret check: Verified zero `.env`, `.pem`, or `.key` files staged.

### Phase 2 — GitHub Publication (PASS)
- Committed `258` files (`2ca72513ae7fe2940813bd0ab978a2e940ab6a8b`).
- Pushed `release/newslens-2.0-remediation` to `origin` (`https://github.com/Sarvadnya07/NewsLens/pull/new/release/newslens-2.0-remediation`).

---

## 2. Blocked Phases (Requires User Dashboard Action)

### Phase 3 (Render Backend), Phase 4 (Vercel Frontend), Phases 5–6 (Live Integration)
- **Blocker:** `vercel` CLI is not installed (`NOT_FOUND`), `list_plugin_accounts` returned no signed-in hosting accounts, and no Render account/token is accessible from this environment.
- **Public URLs:** `PENDING` (to be populated after user executes the dashboard steps below):
  - **Render Backend URL:** `<pending: https://newslens-api.onrender.com>`
  - **Vercel Public URL:** `<pending: https://<your-app>.vercel.app>`

---

## 3. Exact Manual Steps Required to Complete Go-Live (₹0 Free Tier)

### Step A — Deploy Backend on Render (Free Plan)
1. Log in to **Render Dashboard** -> **New +** -> **Blueprint** (or **Web Service**) and connect `Sarvadnya07/NewsLens`, branch `main`.
2. Confirm `render.yaml` settings (`Plan: Free`, `Runtime: Python 3.12.8`, `Health Check Path: /api/v1/health`).
3. Set secrets/env vars in Render Dashboard:
   - `ADMIN_API_KEY`: generate a `>= 32`-character random secret directly in Render (never paste in Git).
   - `CORS_ORIGINS`: temporarily set `http://localhost:5173` (you will update this to your Vercel URL in Step C).
4. Deploy and wait for `GET https://<your-render-service>.onrender.com/api/v1/health/ready` to return `200` (`ready: true`).

### Step B — Deploy Frontend on Vercel (Hobby Plan)
1. Log in to **Vercel Dashboard** -> **Add New Project** -> Import `Sarvadnya07/NewsLens` (branch `main`).
2. Set **Root Directory** to `frontend` (Framework: `Vite`, Install: `pnpm install --frozen-lockfile`, Build: `pnpm run build`, Output: `dist`).
3. Add Environment Variable:
   - `VITE_API_BASE_URL` = `https://<your-render-service>.onrender.com/api/v1`
4. Deploy on **Hobby (₹0)** and copy your `https://<your-app>.vercel.app` URL.

### Step C — Enable Cross-Origin Integration & Verify Live
1. In **Render Dashboard** -> Environment, set `CORS_ORIGINS` = `https://<your-app>.vercel.app` and redeploy/restart.
2. Run live smoke test locally against your Render URL:
   ```bash
   python scripts/smoke_test.py --base-url https://<your-render-service>.onrender.com
   ```
3. Open `https://<your-app>.vercel.app` in a browser and verify: Dashboard, News Monitor + FTS5 search, Analyze Article ML screening, Evidence Coverage, SPA refresh on `/news` & `/analyze`, and `401` on unauthenticated `POST /api/v1/ingestion/refresh`.

---

## 4. Free-Tier Configuration, Known Limitations & Rollback
- **Free-Tier Configuration:** Vercel Hobby static CDN + Render Free (`512 MB` RAM, sleeps after ~15m inactivity, ephemeral `/tmp/newslens.db` seeded on boot from `deploy/demo_snapshot.db`, auto-ingestion disabled).
- **Known Limitations:** 25–50s cold start on Render wake-up; runtime writes reset on container restart.
- **Rollback:** In Render/Vercel dashboards, promote the previous deployment or revert `release/newslens-2.0-remediation` commit `2ca72513ae7fe2940813bd0ab978a2e940ab6a8b` and redeploy.
