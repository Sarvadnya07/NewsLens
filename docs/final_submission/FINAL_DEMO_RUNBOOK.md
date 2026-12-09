# NewsLens India — Repeatable Live Demonstration Runbook

**Target Duration:** 10–15 Minutes  
**Live Frontend:** `https://news-lens-opal.vercel.app`  
**Live Backend:** `https://newslens-api-w81u.onrender.com` *(Note: `newslens-api-w81o.onrender.com` returns 404; always use `w81u`)*  
**Local Fallback:** `uvicorn backend.main:app --port 8000` + `pnpm --dir frontend run dev`

---

## Pre-Demo Checklist (2 Minutes Before Viva)
1. Wake up the Render free-tier container by opening `https://newslens-api-w81u.onrender.com/api/v1/health/ready` in a browser tab (first cold wake can take 20–50 seconds; subsequent requests run in ~550–880 ms).
2. Confirm `https://news-lens-opal.vercel.app` loads cleanly.
3. Have a PowerShell terminal open in the repository root (`NewsLens-India`) as local fallback.
4. **Do NOT** store or paste `ADMIN_API_KEY` into shared screens or browser `localStorage`.

---

## Step-by-Step Demonstration Sequence

### Step 1: Open Application & Verify Backend Connectivity
- **Action:** Open `https://news-lens-opal.vercel.app` and in a second tab (or terminal) hit `https://newslens-api-w81u.onrender.com/api/v1/health/ready`.
- **Expected Result:** UI loads cleanly; `/health/ready` returns HTTP `200` with `{"ready":true,"database":"connected","ml_model":"loaded","fact_checks_indexed":8,"retriever":"ready"}`.
- **What to Explain:** Explain the separation between shallow liveness (`/health`) and deep dependency readiness (`/health/ready`), plus CORS protection allowing only the Vercel origin.
- **Evidence to Capture:** Browser screenshot of the loaded dashboard + JSON response of `/health/ready`.
- **Failure Fallback:** If Render is sleeping or unreachable, run locally:
  ```powershell
  .venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000
  pnpm --dir frontend run dev
  ```

### Step 2: Inspect Dashboard & Snapshot Corpus
- **Action:** Navigate to the main Dashboard (`/`).
- **Expected Result:** Displays summary metrics matching `GET /api/v1/dashboard/summary` (`2,514` articles, `15` active sources in the seeded demo snapshot).
- **What to Explain:** Explain that the production service boots from `deploy/demo_snapshot.db` into `/tmp/newslens.db` via `scripts/prepare_demo_db.py` so the demo is immediately populated at zero hosting cost.
- **Evidence to Capture:** Dashboard metrics panel.
- **Failure Fallback:** Query `GET /api/v1/dashboard/summary` directly in terminal/browser JSON view.

### Step 3: Inspect Provider Status & Partitioned Telemetry
- **Action:** Open the **Integrations** page (`/integrations`) or inspect `https://newslens-api-w81u.onrender.com/api/v1/integrations`.
- **Expected Result:** Shows `23` total registered providers partitioned cleanly into `20` active (`16` enabled, `4` disabled), `2` backlog, and `1` retired. Keyless feeds show `degraded` (because snapshot timestamps are >24h old) and GDELT shows `rate_limited`.
- **What to Explain:** Highlight our telemetry remediation: unlike naive dashboards that show fake green badges after an HTTP ping, NewsLens separates reachability probes (`is_ingestion=False`) from actual article ingestion (`is_ingestion=True`), and never misclassifies GDELT rate limits as missing credentials.
- **Evidence to Capture:** Screenshot of Integrations page counters and provider status badges.
- **Failure Fallback:** Show `tests/test_integrations_manager.py` results locally if network is offline.

### Step 4: Verify Fail-Closed Admin Authorization
- **Action:** Attempt an unauthenticated privileged action (e.g., `Invoke-RestMethod -Method Post https://newslens-api-w81u.onrender.com/api/v1/integrations/currents/diagnose` or click Diagnose without unlocking admin session).
- **Expected Result:** Returns HTTP `401 Unauthorized`.
- **What to Explain:** Explain the `ADMIN_API_KEY` → `POST /api/v1/admin/session` → ephemeral `X-Admin-Session` flow, proving the permanent key never persists in browser storage. *(Only unlock live admin session if you have the instructor/demo key off-screen; otherwise demonstrate `401` fail-closed behavior safely.)*
- **Evidence to Capture:** `401` status response.
- **Failure Fallback:** Run `pytest tests/test_admin_auth.py` locally.

### Step 5: Safe News Ingestion (Local Isolated Demo or Admin-Unlocked Sync)
- **Action:** On a local terminal (without modifying production), run the offline/safe ingestion test or demonstrate keyless RSS normalization & deduplication:
  ```powershell
  .venv\Scripts\python.exe -m pytest tests/test_ingestion_reliability.py -v
  ```
- **Expected Result:** All ingestion reliability tests pass, demonstrating URL canonicalization, SHA-256 deduplication, fault isolation, and SQLite persistence.
- **What to Explain:** Explain how keyless RSS feeds (`PIB`, `ABP`, `Amar Ujala`) are normalized, canonicalized, deduplicated, and stored without consuming paid API credits.
- **Evidence to Capture:** Terminal output of passing ingestion tests.
- **Failure Fallback:** Walk through `src/ingestion/diagnostics.py` and `src/storage/database.py` in the IDE.

### Step 6: Full-Text Search (FTS5) & Filtering
- **Action:** In the UI search bar, search for `India` (or query `https://newslens-api-w81u.onrender.com/api/v1/articles?q=India&search_mode=fts`), and apply source/category filters.
- **Expected Result:** Returns matching articles rapidly (~550 ms over cloud network; `<30 ms` local FTS5 health check).
- **What to Explain:** Explain SQLite `WAL` + `FTS5` inverted indexing and query sanitization against FTS5 syntax errors.
- **Evidence to Capture:** Search results list showing highlighted/matching Indian news articles.
- **Failure Fallback:** Run local `curl` / `Invoke-RestMethod` against `http://localhost:8000/api/v1/articles?q=India&search_mode=fts`.

### Step 7: Article Detail & ML Linguistic Screening
- **Action:** Click into an article from the search results to view Article Details and trigger/inspect **Linguistic Screening**.
- **Expected Result:** Displays predicted screening category, calibrated probability distribution, confidence margin, abstention badge (`Uncertain / Insufficient Signal` when `|p1 - p0| < 0.15` or insufficient ASCII signal), and **top influential tokens** ($w_i \cdot x_i$).
- **What to Explain:**
  1. Model is `liar-tfidf-logreg-v1.0` (`63.07%` LIAR test accuracy, `0.6720` ROC-AUC, `0.0511` ECE).
  2. Binary Class `1` includes `{half-true, mostly-true, true}`—it is **not** objective truth.
  3. Abstention suppresses overconfident errors (retaining `67.03%` selective accuracy).
- **Evidence to Capture:** Screenshot of screening probability bar, uncertainty indicator, and token weights.
- **Failure Fallback:** Run a quick Python one-liner in local `.venv` calling `FakeNewsScreeningModel.predict` on sample headlines.

### Step 8: Historical Fact-Check Evidence Retrieval (BM25Plus)
- **Action:** Inspect the **Fact-Check Evidence** section for the selected article (or run an evidence query).
- **Expected Result:** Surfaces ranked historical fact-checks from the `BM25Plus` index (`8` indexed records in readiness check) with source URLs and provenance metadata.
- **What to Explain:** Explain why `BM25Plus` handles term-frequency saturation and document length normalization better than raw TF-IDF for claim matching, while transparently noting the 8-record demo corpus boundary.
- **Evidence to Capture:** Retrieved fact-check card with source attribution.
- **Failure Fallback:** Show `docs/final_submission/METHODOLOGY.md` BM25Plus section.

### Step 9: Story Intelligence & Cross-Publisher Clustering
- **Action:** Navigate to **Story Intelligence** / story clusters view.
- **Expected Result:** Displays grouped coverage clusters showing publisher diversity and timeline progression.
- **What to Explain:** Mention the measured optimization (`build_story_clusters(250)` improved `15.5x` from `1,483.68 ms` to `96.01 ms`).
- **Evidence to Capture:** Cluster card showing multiple Indian publishers covering the same event.
- **Failure Fallback:** Run story clustering benchmark/test locally.

### Step 10: Investigation Dossier & Export Workflow
- **Action:** Open the Investigation / Dossier view for an article or story and trigger a **JSON / CSV export**.
- **Expected Result:** Downloads a valid structured JSON or CSV dossier containing article metadata, screening output, influential tokens, fact-check matches, and source URLs.
- **What to Explain:** Emphasize end-to-end traceability: every exported field preserves provenance and model version (`liar-tfidf-logreg-v1.0`).
- **Evidence to Capture:** Sample downloaded JSON/CSV file opened in editor.
- **Failure Fallback:** Verify export schema via Pytest export tests locally.

### Step 11: Model Methodology, Limitations & Live Close-Out
- **Action:** Open `/api/v1/methodology` (or Methodology page in UI) and summarize `docs/final_submission/LIMITATIONS_AND_ETHICS.md`.
- **Expected Result:** Displays exact model metadata, LIAR provenance, binary label mapping, and screening limitations.
- **What to Explain:** Reiterate why NewsLens India is an academically honest B.Tech engineering project: zero fabricated metrics, honest `degraded` telemetry, explicit LIAR-to-India domain gap disclosure, and reproducible test suites (`450` backend tests, `58` frontend/E2E tests).
- **Evidence to Capture:** `/api/v1/methodology` output.
- **Failure Fallback:** Present `docs/final_submission/ML_MODEL_EVALUATION.md`.
