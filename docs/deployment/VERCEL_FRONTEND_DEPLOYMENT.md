# NewsLens 2.0 — Vercel Frontend Deployment Guide (Hobby Plan, ₹0)

## 1. Vercel Configuration
- The repository root [vercel.json](../../vercel.json) is configured for a **frontend-only Vite build** when Vercel's Root Directory is the repository root.
- Recommended: set Vercel's **Root Directory** to `frontend`. In that mode Vercel uses [frontend/vercel.json](../../frontend/vercel.json), which builds the Vite app and applies the SPA fallback (`/(.*) -> /index.html`).
- Do not configure Vercel to build the FastAPI backend. The backend is hosted separately on Render.

## 2. Exact Vercel Dashboard Settings
- **Plan:** Vercel Hobby (`₹0` / month)
- **Framework Preset:** `Vite`
- **Root Directory:** `frontend`
- **Install Command:** `pnpm install --frozen-lockfile`
- **Build Command:** `pnpm run build`
- **Output Directory:** `dist`
- **Node.js Version:** `24.x` (matches `frontend/package.json` engines and the repository `.nvmrc`).

## 3. Environment Variables (Vercel Project Settings)
| Key | Example Value | Notes |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | `https://newslens-api-w81u.onrender.com/api/v1` | Public Render backend URL for this deployment. Set for Production and Preview. |

> [!CAUTION]
> Never set `ADMIN_API_KEY` or any `VITE_*` secret in Vercel. Verified `0` occurrences of `ADMIN_API_KEY` in `frontend/dist/assets/*.js`.

## 4. Node.js Compatibility
- `frontend/package.json` requires Node.js `>=24.0.0`; use Vercel Node.js `24.x`.
- Node.js 20 is deprecated on Vercel as of October 1, 2026. Avoid overriding the project to 20.x.

## 5. Verification After Deploy
1. Visit `https://<your-app>.vercel.app/`.
2. Navigate to `/news`, `/analyze`, `/evidence`, `/integrations`, `/methodology` and hard-refresh each route to confirm SPA fallback works (`200 OK`).
3. Confirm browser DevTools Network tab calls `https://<your-render-service>.onrender.com/api/v1/...` without CORS errors.
