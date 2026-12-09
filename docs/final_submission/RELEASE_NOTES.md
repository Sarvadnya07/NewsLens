# NewsLens India — Release Notes (`v1.0-prod` Final Academic Release)

**Reference Baseline Commit:** `761117f8cecdc0e72d7222f3d597f260fc9e3265`  
**Submission Branch:** `docs/final-btech-submission-package`  
**Frontend URL:** `https://news-lens-opal.vercel.app`  
**Backend URL:** `https://newslens-api-w81u.onrender.com`  

---

## Release Summary
This release finalizes **NewsLens India (`v1.0-prod`)** under strict **Feature Freeze** for B.Tech final-year evaluation. Rather than adding unverified features, it consolidates provider telemetry accuracy, security hardening, performance optimizations, ML calibration/abstention audits, live cloud deployment verification, and the complete academic submission package.

## Key Engineering Highlights
1. **Provider & Ingestion Telemetry Remediation:**
   - Separated HTTP reachability probes (`is_ingestion=False`) from actual article ingestion (`is_ingestion=True`) in `src/storage/database.py` and `src/ingestion/diagnostics.py`, preventing `last_success_at` from misreporting probe pings as fresh ingestion.
   - Partitioned integration summary counters cleanly (`23` total registered = `20` active [`16` enabled + `4` disabled] + `2` backlog + `1` retired) with explicit GDELT `rate_limited` status handling.
2. **Performance Optimizations (Before → After):**
   - `DatabaseManager.check_fts_integrity`: `950.06 ms` → **`24.83 ms`** (`38.3x` faster).
   - `GET /api/v1/articles/search/health`: `954.36 ms` → **`28.82 ms`** (`33.1x` faster).
   - `IntegrationManager.get_all_provider_statuses`: `130.20 ms` → **`2.13 ms`** (`61.1x` faster).
   - `GET /api/v1/integrations`: `136.92 ms` → **`4.75 ms`** (`28.8x` faster).
   - `StoryIntelligenceEngine.build_story_clusters(250)`: `1,483.68 ms` → **`96.01 ms`** (`15.5x` faster).
3. **ML Screening Rigor (`liar-tfidf-logreg-v1.0`):**
   - Preserved the reproducible baseline (`0.6307` test accuracy, `0.6262` Macro F1, `0.6720` ROC-AUC, `0.0511` ECE) after 64 candidate experiments showed `char_wb` overfit validation (`0.6351` → `0.6142` test, McNemar `p = 0.2062`) and weakened regional non-ASCII abstention safety.
   - Enforced `|p1 - p0| < 0.15` uncertainty abstention (raising retained selective accuracy to `67.03%`).
4. **Security & Contract Parity:**
   - Ephemeral `X-Admin-Session` exchange via `POST /api/v1/admin/session`; `0` Bandit Medium/High issues; `0` `pip_audit` CVEs; full OpenAPI-to-TypeScript-to-Docs parity (`31` paths, `36` schemas, `33` ops).

## Known Limitations & Deployment Notes
- **Render Backend URL:** Active service runs at `https://newslens-api-w81u.onrender.com` (the older `w81o` URL returns HTTP `404`).
- **Ephemeral Cloud Database:** Render uses `/tmp/newslens.db` seeded at startup from `deploy/demo_snapshot.db` (`2,514` articles); live synced articles do not persist across container restarts/sleep.
- **ML Scope:** Trained on LIAR (U.S. political statements) with `half-true` grouped into Class `1`; provides linguistic screening signals only, not objective truth verification for Indian news.
- **Fact-Check Corpus:** Readiness check indexes `8` curated demonstration fact-check records.
