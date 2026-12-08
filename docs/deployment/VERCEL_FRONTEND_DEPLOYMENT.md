# NewsLens 2.0 — Vercel Frontend Deployment Guide (Hobby Plan, ₹0)

## 1. Vercel Configuration (`vercel.json` & `frontend/vercel.json`)
- Both [frontend/vercel.json](../../frontend/vercel.json) and the root [vercel.json](../../vercel.json) are configured strictly for **frontend-only Vite SPA deployment** (`framework: "vite"`, SPA fallback rewrites `/(.*) -> /index.html`).
- Do **not** deploy the FastAPI backend as a Vercel serverless function; the backend runs on Render Free.

## 2. Exact Vercel Dashboard Settings
- **Plan:** Vercel Hobby (`₹0` / month)
- **Framework Preset:** `Vite`
- **Root Directory:** `frontend`
- **Install Command:** `pnpm install --frozen-lockfile`
- **Build Command:** `pnpm run build`
- **Output Directory:** `dist`
- **Node.js Version:** `24.x` (matches `.nvmrc` and `frontend/package.json` `"node": ">=24.0.0"`)

## 3. Environment Variables (Vercel Project Settings)
| Key | Value | Notes |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | `https://newslens-api-w81u.onrender.com/api/v1` | Public Render backend HTTPS URL. Production Vercel builds (`VERCEL_ENV=production`) fail fast in `frontend/vite.config.ts` if missing, relative, localhost, or non-HTTPS. |

> [!CAUTION]
> Never set `ADMIN_API_KEY` or any `VITE_*` secret in Vercel. Verified `0` occurrences of `ADMIN_API_KEY` in `frontend/dist/assets/*.js`.

## 4. Verification & Troubleshooting
1. Run `python scripts/verify_public_deployment.py --frontend-url https://news-lens-sarvadnya07s-projects.vercel.app --backend-url https://newslens-api-w81u.onrender.com`.
2. Visit all SPA routes (`/`, `/news`, `/analyze`, `/evidence`, `/integrations`, `/methodology`) and hard-refresh to confirm `200 OK` SPA fallback.
3. If the UI shows **Observatory Synchronization Failure**:
   - Inspect DevTools Network tab: if requests hit `<vercel-domain>/api/v1/...`, `VITE_API_BASE_URL` was not set when the bundle was built — set it in Vercel Environment Variables and redeploy without build cache.
   - If browser console shows a CORS error, add the exact `https://<vercel-domain>` (no trailing slash) to Render `CORS_ORIGINS`.
   - If the status indicator shows **Backend waking up**, wait up to ~75s for Render Free cold start and click **Retry Connection**.
