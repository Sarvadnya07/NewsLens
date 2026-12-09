# NewsLens India — Final Handover Record

**1. Project Identity**  
- **Project:** NewsLens India (`v1.0-prod`)  
- **Scope:** Multi-source Indian news aggregation, FTS5 full-text search, cross-publisher story clustering, `BM25Plus` historical fact-check retrieval, and calibrated `TF-IDF + Logistic Regression` linguistic screening (`liar-tfidf-logreg-v1.0`).  

**2. Repository and Branch**  
- **GitHub Repository:** `https://github.com/Sarvadnya07/NewsLens`  
- **Default Branch:** `main` (base commit `761117f8cecdc0e72d7222f3d597f260fc9e3265`)  
- **Submission Branch:** `docs/final-btech-submission-package`  

**3. Published Commit SHA**  
- **Submission Commit:** `d4a7ea9` (`docs(submission): complete B.Tech academic package, viva, presentation, demo, and certification`)  

**4. Pull Request URL**  
- **PR #14:** `https://github.com/Sarvadnya07/NewsLens/pull/14` (`docs: complete NewsLens India B.Tech submission package`, base `main`, status: open for review, not auto-merged).  

**5. CI Results**  
- **Vercel & Vercel Preview Comments:** `pass` (`https://vercel.com/sarvadnya07s-projects/news-lens/ApdXirCKL4eAgbXXvbnZJQjDvLM2`)  
- **Gitleaks Secret Scanner:** triggered on `d4a7ea9` (`https://github.com/Sarvadnya07/NewsLens/actions/runs/48264945114/job/148167861753`)  
- **Lint, SAST, Contract & Pytest:** triggered on `d4a7ea9` (`https://github.com/Sarvadnya07/NewsLens/actions/runs/48264945058/job/148167862141`)  
- **Frontend Typecheck, Tests & Build:** triggered on `d4a7ea9` (`https://github.com/Sarvadnya07/NewsLens/actions/runs/48264945058/job/148167861814`)  
*(Local equivalent gates all passed after final edits: `pytest tests/ -q` `450 passed, 4 skipped`; `ruff` `0` errors; `mypy` `0` errors; `bandit` `0` Med/High; `pip_audit` `0` CVEs; OpenAPI/frontend/doc contract parity `31/36/33` pass; `oxlint` `0` errors; `tsc -b && vite build` clean; `vitest` `43/43`; Playwright Chromium `15/15`.)*

**6. Completed Academic Deliverables (`docs/final_submission/`)**  
- `PROJECT_REPORT.md` (40-section B.Tech report)  
- `ABSTRACT.md`, `PROJECT_OVERVIEW.md`, `PROBLEM_STATEMENT_AND_OBJECTIVES.md`  
- `SYSTEM_ARCHITECTURE.md` (8 Mermaid diagrams), `METHODOLOGY.md`, `ML_MODEL_EVALUATION.md`  
- `TESTING_AND_RESULTS.md`, `LIMITATIONS_AND_ETHICS.md`, `REFERENCES.md`  
- `VIVA_PREPARATION.md` (65 Q&As + 30s/1m/3m/5m pitches + difficult examiner challenges)  
- `PRESENTATION_OUTLINE.md` (15-slide Markdown deck)  
- `FINAL_DEMO_RUNBOOK.md` (repeatable 10–15 min demo)  
- `EVIDENCE_INDEX.md`, `REQUIREMENTS_TRACEABILITY.md`, `FINAL_RELEASE_CHECKLIST.md`, `RELEASE_NOTES.md`, `FINAL_PROJECT_CERTIFICATION.md`, and `FINAL_HANDOVER.md`.  

**7. Live Deployment Status**  
- **Frontend:** `https://news-lens-opal.vercel.app` — HTTP `200 OK` (`764.4 ms`).  
- **Active Backend:** `https://newslens-api-w81u.onrender.com` — HTTP `200 OK` on `/api/v1/health`, `/api/v1/health/ready` (`database: "connected"`, `ml_model: "loaded"`, `fact_checks_indexed: 8`, `retriever: "ready"`), `/api/v1/dashboard/summary` (`total_articles: 2514`), `/api/v1/integrations` (`23` registered, `16` enabled/degraded, `4` disabled, `2` backlog, `1` retired), CORS `OPTIONS` `200`, and unauthenticated `POST /api/v1/integrations/currents/diagnose` `401`.  
- **Historical/Inactive Alias:** `https://newslens-api-w81o.onrender.com` returns `404` (`x-render-routing: no-server`) and must not be used.  

**8. Production Limitations**  
1. Render free-tier ephemeral filesystem (`/tmp/newslens.db`) resets on sleep/restart/redeploy.  
2. `8`-record curated demonstration fact-check corpus limits real-world retrieval recall.  
3. LIAR U.S. political dataset domain gap (does not prove Indian news objective truth).  
4. Local Windows Docker Desktop daemon was offline (`NOT VERIFIED`).  

**9. Database Persistence Strategy**  
- **Current:** `NEWSLENS_DB_PATH=/tmp/newslens.db` seeded at boot by `scripts/prepare_demo_db.py` from `deploy/demo_snapshot.db` (`2,514` articles).  
- **Consequences:** Live ingested articles do not survive Render container hibernation, restart, or redeployment; recovery simply re-seeds the static demo snapshot.  
- **Recommended Migration Path (Future Work):** Attach a Render Persistent Disk (e.g., `/var/data/newslens.db` with scheduled SQLite `.backup` snapshots) or migrate to managed PostgreSQL / LibSQL (Turso) for durable multi-restart ingestion.  

**10. Security and Authorization Assessment**  
- **Design:** Intentional session-only administrative authorization (`ADMIN_API_KEY` → `POST /api/v1/admin/session` → ephemeral `X-Admin-Session`), verified fail-closed (`401` on unauthenticated `/diagnose` live, `503` if unconfigured). The permanent key is never stored in browser `localStorage`.  

**11. ML Limitations**  
- `liar-tfidf-logreg-v1.0` (`63.07%` test accuracy, `0.6720` ROC-AUC, `0.0511` ECE) groups `{half-true, mostly-true, true}` as Class `1` and `{pants-fire, false, barely-true}` as Class `0`. It is a **linguistic screening tool** with `|p1 - p0| < 0.15` abstention (`35.45%` flagged uncertain, `67.03%` retained selective accuracy), not an objective truth-verification system.  

**12. Outstanding Tasks**  
- Review and merge PR #14 (`https://github.com/Sarvadnya07/NewsLens/pull/14`) into `main` once CI checks complete.  
- Fill `[Placeholder]` institutional/student/guide fields in `PROJECT_REPORT.md` and `PRESENTATION_OUTLINE.md` before university binding.  

**13. Final Release Decision**  
- **`READY WITH DOCUMENTED LIMITATIONS`**
