# NewsLens 2.0 — Main Branch Consolidation Report

**Date:** 2026-12-08  
**Repository:** `https://github.com/Sarvadnya07/NewsLens`

---

## 1. Forensic Root Cause of Missing `render.yaml` on `release/newslens-2.0-remediation`
- **Original `origin/main` commit:** `8d58921` (`feat: update favicon and logo components`)
- **Original `release/newslens-2.0-remediation` commit (local & remote):** `8d58921` (`feat: update favicon and logo components`)
- **Finding:** Commit `2ca72513ae7fe2940813bd0ab978a2e940ab6a8b` (`chore(release): harden NewsLens 2.0 and configure Vercel + Render deployment`) was committed on **local `main`** (ahead of `origin/main` by 1 commit), while `git push -u origin release/newslens-2.0-remediation` pushed the unmoved `release/newslens-2.0-remediation` branch at `8d58921`. Consequently, `origin/release/newslens-2.0-remediation` never contained `render.yaml`, causing Render Blueprint to report `Blueprint file render not found on release/newslens-2.0-remediation branch`.

---

## 2. Consolidation & Merge Strategy
- **Strategy:** Fast-forward / direct ancestry preservation on `main` (zero force-push, zero history rewrite).
- Because `origin/main` and `release/newslens-2.0-remediation` both pointed to `8d58921` (the direct parent of local `main` at `2ca72513ae7fe2940813bd0ab978a2e940ab6a8b`), no three-way merge or conflict resolution was required.
- **Configuration Update on `main`:** Updated `render.yaml` `branch` from `release/newslens-2.0-remediation` to `main` and updated `docs/deployment/LIVE_DEPLOYMENT_REPORT.md` to reference `main`.
- **Files Consolidated on `main`:** All `258` files from `2ca72513ae7fe2940813bd0ab978a2e940ab6a8b` (including `render.yaml`, `vercel.json`, `frontend/vercel.json`, `scripts/prepare_demo_db.py`, `deploy/demo_snapshot.db`, `models/manifest.json`, `docs/deployment/`, `docs/audit/`, `docs/final/`, `docs/operations/`) plus this consolidation commit.
- **Conflicts:** None (`0` merge conflicts, `0` binary conflicts).

---

## 3. Verification Results on `main`
- **Backend Tests (`pytest tests/ -q`):** **415 passed, 4 skipped** (opt-in live network tests gated by `*_LIVE_TESTS=0`).
- **Ruff (`ruff check .`, `ruff format --check .`):** Passed (`0` errors, `274` files formatted).
- **Mypy (`mypy backend src`):** Passed (`0` issues in `61` source files).
- **Bandit (`bandit -r src backend scripts -ll`):** Passed (`0` Medium/High issues).
- **API & Frontend Contracts:** `export_openapi.py --check` (`24` paths), `check_doc_routes.py` (`25` operations), `check_frontend_contract.py` (`27` schemas) all passed.
- **Frontend (`pnpm install --frozen-lockfile`, `oxlint`, `tsc -b && vite build`, `vitest`):** Passed (`0` warnings/errors, Vite built in `813 ms`, **28 passed**).
- **Bundle Secret Scan:** `0` occurrences of `ADMIN_API_KEY` in `frontend/dist/assets/*.js`.

---

## 4. Render Blueprint & Demo Snapshot Validation
- **`render.yaml`:** Validated at repository root (`type: web`, `name: newslens-api`, `runtime: python`, `PYTHON_VERSION: 3.12.8`, `plan: free`, `branch: main`, `healthCheckPath: /api/v1/health`, `startCommand: python scripts/prepare_demo_db.py && uvicorn backend.main:app --host 0.0.0.0 --port $PORT --timeout-graceful-shutdown 15`, `ADMIN_API_KEY` and `CORS_ORIGINS` `sync: false`, all live ingestion providers `false`, no paid disk/DB).
- **`frontend/vercel.json`:** Validated (`outputDirectory: dist`, SPA rewrite `/(.*) -> /index.html`).
- **`deploy/demo_snapshot.db`:** Validated (`PRAGMA integrity_check: ok`, `journal_mode: delete`, `2,514` articles, `8` fact-checks, `all_healthy: True`).

---

## 5. GitHub Push Confirmation & Branch Cleanup Status
- **Target Branch:** `main` (pushed without `--force` to `origin/main`).
- **Expected Remote Blueprint URL:** `https://github.com/Sarvadnya07/NewsLens/blob/main/render.yaml`
- **Release Branch (`release/newslens-2.0-remediation`) Deletion Safety:** **SAFE TO DELETE** (both local and `origin/release/newslens-2.0-remediation` sit at `8d58921`, which is a strict ancestor of `main`; zero unmerged commits exist on `release/newslens-2.0-remediation`). Retained pending explicit user approval.
- **Remaining Blockers:** Live Render Free & Vercel Hobby dashboard deployment and post-deploy public URL smoke testing require user dashboard execution.
