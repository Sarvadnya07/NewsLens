# NewsLens 2.0 — Functional Verification

**Verification Date:** 2026-12-08

## 1. Automated Verification Observed
- **Backend (`pytest tests/ -q`):** `415 passed, 4 skipped` (the 4 skipped tests are opt-in live network tests gated by `GDELT_LIVE_TESTS=0` / `NEWSDATA_LIVE_TESTS=0`).
- **Frontend Unit/Component (`vitest run`):** `28 passed` across 9 test files.
- **Frontend E2E & Responsive (`playwright test --workers=4`):** `30 passed` (21.5s across Chromium & Mobile Chrome), covering shell navigation, global search modal, News Monitor search/filters, Analyze Article & uncertainty disclosure, Evidence Coverage graph & dossier export, Methodology page, Integrations telemetry, error/offline recovery, and responsive viewports.
- **Contract Parity:** `export_openapi.py --check` (24 paths), `check_doc_routes.py` (25 operations), `check_frontend_contract.py` (27 schemas) all passed.

## 2. Live Clean-Room Backend Workflow Verification
Against live `uvicorn` (`127.0.0.1:8011`, `APP_ENV=production`, clean SQLite DB):
- `/api/v1/health` and `/api/v1/health/ready` returned HTTP `200` (`ready=true`).
- `POST /api/v1/articles` created `manual_8611cd408db4983f` and persisted across process restart.
- `POST /api/v1/analysis` executed SHA-256-verified ML screening cleanly.
- `POST /api/v1/evidence/search` returned `5` matching fact-check records.
