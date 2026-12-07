# NewsLens 2.0 — Final Release Decision

**Date:** 2026-12-08  
**Branch:** `release/newslens-2.0-remediation`

## Certification
- **Go-Live Execution Status:** **C. LOCALLY VERIFIED — external hosting setup remains incomplete.** *(See `docs/deployment/PRODUCTION_GO_LIVE_REPORT.md`)*
- **Codebase & Local Release Candidate:** **B — CONDITIONALLY APPROVED**
- **Live Public Deployment Verification:** **D — INSUFFICIENT EVIDENCE** *(no public URL, running Docker daemon, or hosting account accessible in this session)*

## Evidence Summary
- **Backend Tests:** `415 passed, 4 skipped` (opt-in live network tests gated by `*_LIVE_TESTS=0`).
- **Frontend Tests:** `28 passed` (Vitest), `30 passed` (Playwright across Chromium & Mobile Chrome).
- **Static, SAST & Supply Chain:** `ruff check .` (0 errors, 255 files formatted), `mypy backend src` (0 errors in 61 files), `bandit -r src backend scripts -ll` (0 Medium/High), `pip-audit -r requirements.txt` (0 CVEs), `oxlint` (0 warnings/errors), `tsc -b && vite build` clean.
- **Contracts:** OpenAPI (24 paths), doc routes (25 operations), and frontend types (27 schemas) all in parity.
- **Clean-Room Local Simulation:** Clean migrations, production `uvicorn`, live smoke tests, `401` auth enforcement, restart persistence, and online backup/restore all passed.

## Conditions for Full Production Approval
1. Execute `docker compose up -d --build` and `python scripts/smoke_test.py` on the target container host with production `.env` secrets.
2. Operate as a single-instance persistent-volume deployment (`compose.yaml`) until PostgreSQL + Redis are adopted.
