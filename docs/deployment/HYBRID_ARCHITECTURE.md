# NewsLens 2.0 — Hybrid Architecture (Vercel Hobby + Render Free)

```
+---------------------------------------+
|   Browser (User / Portfolio Visitor)  |
+-------------------+-------------------+
                    | HTTPS (SPA)
                    v
+---------------------------------------+
|      Vercel Hobby (Static CDN)        |
|  - Root: frontend/ (Node 24.x)        |
|  - Build: pnpm run build -> dist/     |
|  - VITE_API_BASE_URL=                 |
|    https://newslens-api-w81u.onrender.com/api/v1
|  - SPA Rewrites: frontend/vercel.json |
+-------------------+-------------------+
                    | HTTPS REST (/api/v1/*)
                    | CORS: exact HTTPS Vercel origin(s)
                    v
+---------------------------------------+
|   Render Free Web Service (FastAPI)   |
|  - https://newslens-api-w81u.onrender.com
|  - uvicorn backend.main:app           |
|  - /tmp/newslens.db (seeded from      |
|    deploy/demo_snapshot.db on boot)   |
|  - models/*.joblib (SHA-256 verified) |
|  - Admin routes locked (X-Admin-Key)  |
|  - Auto-ingestion disabled            |
+---------------------------------------+
```

## Key Design Decisions
1. **Strict ₹0 Budget:** Both Vercel Hobby and Render Free Web Service carry `₹0` recurring cost with no paid database or Redis add-ons.
2. **No Architecture Rewrite:** Existing FastAPI routes, Pydantic contracts, React 19 SPA, FTS5 search, ML screening, and BM25Plus retrieval remain intact.
3. **Cold-Start Tolerance:** `frontend/src/services/api.ts` uses `45,000 ms` for normal requests and a dedicated `75,000 ms` timeout on `newsApi.getHealth(signal)` alongside bounded exponential backoff (`retry < 3`, capped at `15,000 ms`) in `AppLayout.tsx`, distinguishing `Backend waking up`, `Backend offline`, `Database unavailable`, `ML model unavailable`, `Service degraded`, and `Connection restored`.
4. **Build-Time URL Guard:** `frontend/vite.config.ts` fails fast on Vercel production builds (`VERCEL_ENV=production`) if `VITE_API_BASE_URL` is missing, relative, localhost, or non-HTTPS, while leaving local dev proxy (`/api/v1`) and GitHub CI builds unaffected.
5. **Honest Persistence:** `deploy/demo_snapshot.db` (`2,514` articles, `8` fact-check claims) is copied to `/tmp/newslens.db` on each boot; Render Free's ephemeral disk is treated as non-persistent by design.
