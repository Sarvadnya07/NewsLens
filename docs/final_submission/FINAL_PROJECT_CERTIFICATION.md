# NewsLens India — Final Project Certification

**Project:** NewsLens India (`v1.0-prod`)  
**Repository:** `https://github.com/Sarvadnya07/NewsLens`  
**Reference Baseline Commit:** `761117f8cecdc0e72d7222f3d597f260fc9e3265`  
**Certification Branch:** `docs/final-btech-submission-package`  
**Verification Date:** December 2026 (live verification snapshot recorded in `docs/deployment/live_cloud_verification.json`)  

---

## 1. Technology Stack & Architecture Summary
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS (deployed on Vercel: `https://news-lens-opal.vercel.app`)
- **Backend:** FastAPI, Python `3.12.8`, Uvicorn (deployed on Render: `https://newslens-api-w81u.onrender.com`)
- **Persistence & Search:** SQLite (`WAL` mode + `FTS5` full-text index; `2,514` snapshot articles in `deploy/demo_snapshot.db`)
- **ML & Retrieval:** `scikit-learn` (`TfidfVectorizer` + `LogisticRegression`, `liar-tfidf-logreg-v1.0` with SHA-256 manifest) and `rank_bm25.BM25Plus` historical fact-check retriever
- **Security:** `ADMIN_API_KEY` → `POST /api/v1/admin/session` → ephemeral `X-Admin-Session` token; `CORSMiddleware` restricted to Vercel origin

---

## 2. Completed Remediation & Verification Summary
- **Provider Telemetry & Counters:** Fixed reachability probes overwriting `last_success_at`, enforced `is_ingestion=False` on diagnostics, preserved GDELT `rate_limited` classification, and strictly partitioned `23` registered providers (`20` active [`16` enabled + `4` disabled], `2` backlog, `1` retired).
- **Performance:** Verified speedups across FTS integrity (`38.3x`), search health (`33.1x`), provider status (`61.1x`), integrations route (`28.8x`), and story clustering (`15.5x`), with `5.06 ms` warm ML inference.
- **ML Audit:** Reproduced `63.07%` official LIAR test accuracy (`n=1,278`), `0.6720` ROC-AUC, `0.0511` ECE, and `67.03%` selective accuracy after `margin < 0.15` abstention; rejected `char_wb` candidate after test regression and safety drop across 64 experiments.
- **Documentation Package:** Created all 18 required files under `docs/final_submission/` with zero fabricated institutional/personal details or unsupported metric claims.

---

## 3. Category-by-Category Certification Status

| Category | Status | Evidence & Documented Constraints |
|---|---|---|
| **Backend Automated Tests (`pytest`)** | **PASS** | `450 passed, 4 skipped` (skips reflect optional external environments, not suppressed failures) |
| **Static Analysis & Type Safety (`ruff`, `mypy`)** | **PASS** | `ruff check` & `format`: `0` errors (`320` files); `mypy backend src`: `0` errors (`71` files) |
| **Security & Dependency Audit (`bandit`, `pip_audit`)** | **PASS** | `0` Medium/High Bandit findings; `0` CVEs in `requirements.txt`; live unauthenticated `/diagnose` returns `401` |
| **API / Frontend / Docs Contract Parity** | **PASS** | `export_openapi.py --check`, `check_frontend_contract.py`, `check_doc_routes.py` pass (`31` paths, `36` schemas, `33` ops) |
| **Frontend Lint, Build, Unit & E2E** | **PASS** | `oxlint`: `0` errors (`45` files); `tsc -b && vite build` clean; Vitest `43/43`; Playwright Chromium `15/15` |
| **ML Evaluation & Uncertainty Handling** | **PASS WITH LIMITATIONS** | Reproducible LIAR metrics (`0.6307` Acc, `0.0511` ECE) & abstention verified. **Constraint:** LIAR is U.S. political data and `half-true` is grouped into Class `1`; does not prove Indian news objective truth |
| **News Ingestion & Provider Telemetry** | **PASS WITH LIMITATIONS** | Keyless RSS + GDELT pipeline, deduplication, and partitioned counters verified locally & live. **Constraint:** Live Render admin sync not triggered without prod key; keyed providers disabled |
| **Fact-Check Retrieval (`BM25Plus`)** | **PASS WITH LIMITATIONS** | Retriever readiness (`ready`) and ranking workflow verified. **Constraint:** Seeded demo corpus contains `8` indexed fact-check records |
| **Live Cloud Deployment (`Vercel` + `Render`)** | **PASS WITH LIMITATIONS** | `https://news-lens-opal.vercel.app` (`200`) and `https://newslens-api-w81u.onrender.com` (`200`, commit `761117f`, CORS verified). **Constraint:** Prompt-listed `w81o` URL returns `404` |
| **Database Persistence (Production)** | **PASS WITH LIMITATIONS** | SQLite `WAL` + `FTS5` works reliably with `2,514` seeded articles. **Constraint:** Render uses ephemeral `/tmp/newslens.db`; live ingested articles reset on sleep/redeploy |
| **Local Docker Runtime Execution** | **NOT VERIFIED** | Local Windows host Docker Desktop engine pipe was offline during verification |

---

## 4. Final Release Decision

### **Decision: `READY WITH DOCUMENTED LIMITATIONS`**

**Justification:**  
All automated software quality gates (`450` backend tests, `43` Vitest unit tests, `15` Playwright E2E tests, zero lint/type/security/CVE/contract errors), live Vercel + Render cloud health/readiness/CORS/auth checks, and complete B.Tech academic submission deliverables are verified and passing. The release is certified **with documented limitations** rather than an unqualified `PASS` because of four honest, clearly bounded constraints: (1) Render's ephemeral `/tmp/newslens.db` persistence model, (2) LIAR U.S. political dataset domain transfer boundaries and `8`-record fact-check demo corpus, (3) intentional non-execution of paid/admin-mutating live cloud ingestion during automated checks, and (4) unavailable local Docker Desktop daemon.
