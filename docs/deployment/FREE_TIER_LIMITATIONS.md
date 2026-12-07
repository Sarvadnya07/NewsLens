# NewsLens 2.0 — Free-Tier Limitations (Vercel Hobby + Render Free)

1. **Render Free Spin-Down & Cold Starts:**
   - Render Free Web Services spin down after ~15 minutes of inactivity. The first request after sleep incurs a **25–50 second cold-start delay**. `frontend/src/services/api.ts` configures a 45s Axios timeout, and UI `ErrorState` provides a retry control if the first wake-up request exceeds 45s.
2. **Ephemeral Filesystem on Render Free:**
   - Render Free does not include persistent disk storage. Any runtime database changes in `/tmp/newslens.db` are discarded on spin-down or redeploy, and the database resets cleanly to `deploy/demo_snapshot.db`.
3. **No Live Scheduled Ingestion on Public Demo:**
   - All external ingestion providers (`NEWSDATA_ENABLED`, `GDELT_ENABLED`, `PIB_ENABLED`, `ABP_RSS_ENABLED`, `AMAR_UJALA_RSS_ENABLED`) are disabled on the portfolio demo to protect free-tier quotas and bandwidth.
4. **Render Free Compute & Memory:**
   - Render Free provides 512 MB RAM and shared CPU. The TF-IDF + Logistic Regression model (`models/*.joblib`), BM25Plus, and SQLite FTS5 are lightweight and fit within 512 MB, though heavy concurrent bursts should be avoided.
5. **Vercel Hobby & Render Published Allowances:**
   - `₹0` hosting applies strictly within Vercel Hobby (non-commercial personal/portfolio use) and Render Free monthly instance-hour/bandwidth allowances; neither provider guarantees zero-cost operation if usage exceeds published free-tier quotas or commercial-use terms.
