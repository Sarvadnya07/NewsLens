# NewsLens India — Final Release Checklist

**Target Release:** `v1.0-prod` (`761117f8cecdc0e72d7222f3d597f260fc9e3265` + final submission documentation on `docs/final-btech-submission-package`)

| # | Release Gate | Requirement | Status | Notes / Evidence |
|---|---|---|---|---|
| 1 | **Feature Freeze Compliance** | No new product features, architectural rewrites, or unnecessary dependencies added | **PASS** | Verified (`python-pptx` not installed; pure doc/verification completion) |
| 2 | **Backend Test Suite** | Full `pytest tests/ -q` passes without weakened assertions | **PASS** | `450 passed, 4 skipped` |
| 3 | **Backend Lint & Format** | `ruff check .` and `ruff format --check .` clean | **PASS** | `0` errors across `320` files |
| 4 | **Static Type Safety** | `mypy backend src` passes with zero errors | **PASS** | `0` errors across `71` files |
| 5 | **Security & Dependency Scan** | `bandit` (`-ll`) clean and `pip_audit` shows 0 known CVEs | **PASS** | `0` Medium/High findings; `0` CVEs |
| 6 | **API & Frontend Contract Parity** | `export_openapi.py --check`, `check_frontend_contract.py`, `check_doc_routes.py` pass | **PASS** | `31` paths, `36` schemas, `33` ops aligned |
| 7 | **Frontend Lint & Build** | `oxlint` clean; `tsc -b && vite build` succeeds | **PASS** | `0` lint errors (`45` files); clean production bundle |
| 8 | **Frontend Unit & E2E Tests** | `vitest run` and Playwright Chromium E2E pass | **PASS** | `43/43` Vitest; `15/15` Playwright |
| 9 | **Provider Telemetry Accuracy** | Reachability probes do not fake `last_success_at`; counters strictly partition | **PASS** | Verified in unit tests & live `newslens-api-w81u.onrender.com/api/v1/integrations` |
| 10 | **Admin Auth Fail-Closed** | `ADMIN_API_KEY` never stored in browser; ephemeral `X-Admin-Session` enforced | **PASS** | Verified locally + live HTTP `401` on unauthenticated `/diagnose` |
| 11 | **ML Baseline & Honesty** | Reproducible metrics, SHA-256 manifest, explicit LIAR `half-true` & domain caveats | **PASS** | Test Acc `0.6307`, ROC-AUC `0.6720`, ECE `0.0511`; abstention verified |
| 12 | **Live Cloud Verification** | Vercel frontend & Render backend health/readiness/CORS verified | **PASS WITH LIMITATIONS** | `news-lens-opal.vercel.app` (`200`) & `newslens-api-w81u.onrender.com` (`200`); `w81o` URL returns `404` |
| 13 | **Database Persistence Audit** | Production DB durability documented honestly | **PASS WITH LIMITATIONS** | Uses `/tmp/newslens.db` seeded from `deploy/demo_snapshot.db`; resets on sleep/redeploy |
| 14 | **Local Docker Container Check** | Container build/boot verified locally | **NOT VERIFIED** | Windows host Docker Desktop daemon unavailable |
| 15 | **Academic Submission Package** | All 18 required documents in `docs/final_submission/` complete without fabricated claims | **PASS** | Report, 9 supporting docs, viva, slides, runbook, evidence, traceability, certification complete |
