# NewsLens 2.0 — Vercel Frontend Deployment Guide (Hobby Plan, ₹0)

## 1. Existing `vercel.json` Audit
- The repository root [vercel.json](../../vercel.json) defines a multi-service configuration (`app` FastAPI + `frontend` Vite) with `/api/(.*)` rewrites to `app`. That file is preserved unchanged, and **should not** be used for a frontend-only Vercel deployment.
- Instead, [frontend/vercel.json](../../frontend/vercel.json) is configured for **frontend-only Vite deployment** with SPA fallback rewrites (`/(.*) -> /index.html`).

## 2. Exact Vercel Dashboard Settings
- **Plan:** Vercel Hobby (`₹0` / month)
- **Framework Preset:** `Vite`
- **Root Directory:** `frontend`
- **Install Command:** `pnpm install --frozen-lockfile`
- **Build Command:** `pnpm run build`
- **Output Directory:** `dist`
- **Node.js Version:** `20.x` (matches `.nvmrc`)

## 3. Environment Variables (Vercel Project Settings)
| Key | Example Value | Notes |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | `https://<your-render-service>.onrender.com/api/v1` | Public backend HTTPS URL. `frontend/src/services/api.ts` automatically appends `/api/v1` if omitted. |

> [!CAUTION]
> Never set `ADMIN_API_KEY` or any `VITE_*` secret in Vercel. Verified `0` occurrences of `ADMIN_API_KEY` in `frontend/dist/assets/*.js`.

## 4. Verification After Deploy
1. Visit `https://<your-app>.vercel.app/`.
2. Navigate to `/news`, `/analyze`, `/evidence`, `/integrations`, `/methodology` and hard-refresh each route to confirm SPA fallback works (`200 OK`).
3. Confirm browser DevTools Network tab calls `https://<your-render-service>.onrender.com/api/v1/...` without CORS errors.
