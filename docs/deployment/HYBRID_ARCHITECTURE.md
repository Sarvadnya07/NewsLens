# NewsLens 2.0 — Hybrid Architecture (Vercel Hobby + Render Free)

```
+---------------------------------------+
|   Browser (User / Portfolio Visitor)  |
+-------------------+-------------------+
                    | HTTPS (SPA)
                    v
+---------------------------------------+
|      Vercel Hobby (Static CDN)        |
|  - Root: frontend/                    |
|  - Build: pnpm run build -> dist/     |
|  - SPA Rewrites: frontend/vercel.json |
+-------------------+-------------------+
                    | HTTPS REST (/api/v1/*)
                    | CORS: https://<app>.vercel.app
                    v
+---------------------------------------+
|   Render Free Web Service (FastAPI)   |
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
3. **Cold-Start Tolerance:** `frontend/src/services/api.ts` uses a `45,000 ms` request timeout so initial requests waking a sleeping Render Free container do not immediately fail.
4. **Honest Persistence:** `deploy/demo_snapshot.db` is copied to `/tmp/newslens.db` on each boot; Render Free's ephemeral disk is treated as non-persistent by design.
