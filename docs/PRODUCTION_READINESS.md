# NewsLens Production Readiness Checklist & Operational Invariants

**Audit Date:** 2026-11-15  
**Certification Status:** `CONDITIONALLY-VERIFIED`  
**Git Branch / Commit:** `main` (Head commit `8d58921` + local working tree verified)  

---

## 1. Production Architecture Invariants

1. **Single SQLite Writer Invariant:** Exactly one backend container process (`api`) may write to the SQLite database. Do not scale `api` horizontally without migrating persistence to PostgreSQL or distributed storage.
2. **Read-Only / Hermetic Container Execution:** Production images run strictly as non-root (`UID 10001:10001`) with dropped Linux capabilities and `no-new-privileges: true`.
3. **Fail-Closed Administrative Gate:** When `APP_ENV=production`, administrative actions (`/test`, `/refresh`, manual submissions) strictly require `ADMIN_API_KEY` ($\ge 16$ characters).
4. **Isolated Internal Networking:** Port 8000 is bound solely to `newslens_internal`. Only Caddy (`web`) exposes public ports 80 and 443.
5. **Zero Secret Leakage:** HTTP responses, logs, telemetry, and frontend bundle assets never contain unmasked API tokens or database credentials.

---

## 2. Pre-Flight Production Readiness Checklist

| Readiness Requirement | Verification Command / Metric | Verified Status | Evidence Detail |
| :--- | :--- | :--- | :--- |
| **All Backend Tests Passing** | `pytest tests/ -q` | **PASS (100%)** | 373 passed, 0 failed, 4 skipped across 377 collected (111.1s) |
| **All Frontend Tests Passing** | `vitest run` | **PASS (100%)** | 28 passed across 9 test files (7.33s) |
| **Playwright E2E Tests Passing** | `playwright test` | **PASS (100%)** | 30 passed across Chromium Desktop & Mobile Pixel 7 (18.5s) |
| **Frontend Production Build** | `tsc -b && vite build` | **PASS** | Built in 843ms (2,738 modules transformed) |
| **Oxlint Static Code Quality** | `npx oxlint` | **PASS** | 0 errors, 0 warnings across 41 files with 116 rules |
| **Ruff Code Style & Lint** | `ruff check .` | **PASS** | 0 errors across 181 files |
| **Ruff Code Formatting** | `ruff format --check .` | **PASS** | 181 files 100% formatted |
| **Bandit SAST Security Scan** | `bandit -r src backend scripts -ll` | **PASS** | 0 issues identified, 14,998 lines scanned (exit code 0) |
| **Dependency Vulnerability Audit** | `pip-audit -r requirements.txt` | **PASS** | 0 known vulnerabilities found (exit code 0) |
| **API Contract Synchronization** | `scripts/export_openapi.py --check` | **PASS** | 23 OpenAPI paths in sync |
| **Frontend Contract Parity** | `scripts/check_frontend_contract.py`| **PASS** | 27 TypeScript schemas in sync |
| **Route Documentation Parity**| `scripts/check_doc_routes.py` | **PASS** | 24 documented routes in sync |
| **Online SQLite Backup System** | `scripts/backup_db.py` | **PASS** | Verified integrity check = ok; 1,385 articles, 2,012 discoveries |
| **Database Restore Verification** | `scripts/restore_db.py` | **PASS** | Atomic replace and post-restore integrity verified |
| **WAL Maintenance Tooling** | `scripts/wal_checkpoint.py` | **PASS** | PASSIVE and TRUNCATE modes verified |
| **Articles Endpoint Latency** | `scripts/benchmark_performance.py` | **PASS** | p50: 20.79ms, p95: 33.48ms, p99: 34.74ms (15.5x reduction via composite index) |
| **Docker Compose Config** | `docker compose config` | **PASS** | Syntactically and structurally valid (exit code 0) |
| **Docker Runtime Execution** | `docker compose up -d` | **BLOCKED** | Docker Desktop host engine stopped on Windows; requires user interactive launch |
| **GitHub Actions Pipeline** | `gh run list` | **BLOCKED** | Last remote run on 2026-11-02 failed; local commits not yet pushed |

---

## 3. Resource Requirements & Measured Benchmarks

Measured against active local database (1,385 articles, 2,012 discoveries):

| Endpoint | Method | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `/api/v1/health` | GET | 11.91 | 13.96 | 15.54 | 15.54 | PASS (< 50ms) |
| `/api/v1/summary` | GET | 9.35 | 11.20 | 12.63 | 12.63 | PASS (< 100ms) |
| `/api/v1/articles?page=1&page_size=20` | GET | 20.79 | 33.48 | 34.74 | 34.74 | PASS (< 50ms p50, < 100ms p95) |
| `/api/v1/coverage/graph?limit=50` | GET | 42.60 | 55.92 | 60.98 | 60.98 | PASS (< 100ms) |
| `/api/v1/ingestion/telemetry` | GET | 10.04 | 12.43 | 13.89 | 13.89 | PASS (< 50ms) |
