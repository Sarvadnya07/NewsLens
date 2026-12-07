# NewsLens India — Release Verification Log

**Verification Date:** 2026-11-15  
**Auditor:** Quality Lead, SRE Lead, DevSecOps Architect  
**Certification Status:** `CONDITIONALLY-VERIFIED`  
**Git Commit / Branch:** `main` (Head commit `8d58921` + verified working tree)  

---

## 1. Test Suite Summary Table

| Category | Suite / Tool | Total Tests | Passed | Failed | Skipped | Duration | Status |
|---|---|---|---|---|---|---|---|
| **Backend Unit & Regression** | `pytest tests/` | 377 | 373 | 0 | 4 | 111.14s | **PASS (100%)** |
| **Frontend Unit & Component** | `vitest run` | 28 | 28 | 0 | 0 | 7.33s | **PASS (100%)** |
| **Frontend Static Analysis** | `oxlint` | 41 files | 41 files | 0 | 0 | 110ms | **PASS (0 err, 0 warn)** |
| **Frontend Production Build** | `tsc -b && vite build` | 2738 modules | Success | 0 | 0 | 843ms | **PASS** |
| **End-to-End User Journeys** | Playwright (Desktop) | 15 | 15 | 0 | 0 | 9.2s | **PASS (100%)** |
| **Responsive Viewport Audit** | Playwright (Mobile Pixel 7) | 15 | 15 | 0 | 0 | 9.3s | **PASS (100%)** |
| **OpenAPI Schema Parity** | `export_openapi.py --check` | 23 paths | 23 paths | 0 | 0 | 3.2s | **PASS (In Sync)** |
| **Frontend Contract Parity** | `check_frontend_contract.py` | 27 schemas | 27 schemas | 0 | 0 | 1.1s | **PASS (In Sync)** |
| **Route Documentation Parity**| `check_doc_routes.py` | 24 routes | 24 routes | 0 | 0 | 0.9s | **PASS (In Sync)** |
| **Code Style & SAST Linter** | `ruff check .` | 181 files | 181 files | 0 | 0 | 450ms | **PASS (0 err)** |
| **Code Formatting** | `ruff format --check .` | 181 files | 181 files | 0 | 0 | 220ms | **PASS (100%)** |
| **Bandit Security Scan** | `bandit -r src backend scripts -ll` | 14,998 LOC | 0 issues | 0 | 0 | 1.8s | **PASS (Exit 0)** |
| **Runtime Dependency Audit** | `pip-audit -r requirements.txt` | 12 deps | 0 vulns | 0 | 0 | 18.2s | **PASS (Exit 0)** |
| **Dev Dependency Audit** | `pip-audit -r requirements-dev.txt` | 18 deps | 0 vulns | 0 | 0 | 20.1s | **PASS (Exit 0)** |
| **Database Migration Audit** | `scripts/migrate.py` | 5 migrations | 5/5 applied | 0 | 0 | 1.2s | **PASS** |
| **Database Online Backup** | `scripts/backup_db.py` | 1,385 records | Verified | 0 | 0 | 30ms | **PASS** |
| **Database Recovery Audit** | `scripts/restore_db.py` | 1,385 records | Verified | 0 | 0 | 60ms | **PASS** |
| **WAL Checkpoint Utility** | `scripts/wal_checkpoint.py` | Passive/Restart | Verified | 0 | 0 | 5ms | **PASS** |
| **Docker Compose Config** | `docker compose config` | 2 services | Validated | 0 | 0 | 1.4s | **PASS (Exit 0)** |
| **Docker Daemon Runtime** | `docker compose up -d` | Host engine | Blocked | 0 | 0 | - | **BLOCKED (Host)** |
| **Remote CI Workflow** | `gh run list` | Commit `8d58921` | Failed | 1 | 0 | 1m16s | **BLOCKED (Remote)** |

---

## 2. Test Execution Details

### 2.1 Backend Pytest Suite
- **Command:** `pytest -q`
- **Output:**
  ```text
  ........................................................................ [ 19%]
  ........................................................................ [ 38%]
  ........................................................................ [ 57%]
  .......................ss..............ss............................... [ 76%]
  ........................................................................ [ 95%]
  .................                                                        [100%]
  373 passed, 4 skipped in 111.14s
  ```
- **Skipped Tests Accounting (4 Tests):**
  1. `tests/test_live_ingestion.py::test_live_gdelt_fetch`: requires live network flag `GDELT_LIVE_TESTS=1`.
  2. `tests/test_live_ingestion.py::test_live_newsdata_fetch`: requires live network flag `NEWSDATA_LIVE_TESTS=1`.
  3. `tests/test_live_ingestion_diagnostics.py::test_live_end_to_end_gdelt_diagnostic`: requires `GDELT_LIVE_TESTS=1`.
  4. `tests/test_live_ingestion_diagnostics.py::test_live_end_to_end_newsdata_diagnostic`: requires `NEWSDATA_LIVE_TESTS=1`.

### 2.2 Security Tools & Vulnerability Audits
- **Bandit SAST:**
  - Command: `bandit -r src backend scripts -ll`
  - Exit Code: `0`
  - Output: `Test results: No issues identified. Code scanned: 14998 LOC.`
- **pip-audit Runtime:**
  - Command: `pip-audit -r requirements.txt`
  - Exit Code: `0`
  - Output: `No known vulnerabilities found`
- **pip-audit Dev:**
  - Command: `pip-audit -r requirements-dev.txt`
  - Exit Code: `0`
  - Output: `No known vulnerabilities found`

### 2.3 Performance Benchmarks
- **Command:** `python scripts/benchmark_performance.py`
- **Measured Steady-State Latencies:**
  - `GET /api/v1/health`: p50: **11.91 ms**, p95: **13.96 ms**, p99: **15.54 ms**, max: **15.54 ms**
  - `GET /api/v1/summary`: p50: **9.35 ms**, p95: **11.20 ms**, p99: **12.63 ms**, max: **12.63 ms**
  - `GET /api/v1/articles?page=1&page_size=20`: p50: **20.79 ms**, p95: **33.48 ms**, p99: **34.74 ms**, max: **34.74 ms**
  - `GET /api/v1/coverage/graph?limit=50`: p50: **42.60 ms**, p95: **55.92 ms**, p99: **60.98 ms**, max: **60.98 ms**
  - `GET /api/v1/ingestion/telemetry`: p50: **10.04 ms**, p95: **12.43 ms**, p99: **13.89 ms**, max: **13.89 ms**

---

## 3. Discrepancy Reconciliation

- **The "345+ vs 41 tests" question:**
  - The repository has **377 discovered tests** in total across 27 files in `tests/`.
  - The previously cited 41 tests came from executing a subset of 3 integration files (`test_live_ingestion_diagnostics.py`, `test_integrations_manager.py`, and `test_api_provider_contract.py`).
  - Full execution of all 27 files produces **373 passed, 4 skipped, 0 failed**.
- **Docker Execution Boundary:**
  - `docker compose config` validates the deployment spec with exit code 0.
  - The Docker Desktop background service on Windows is stopped and requires an interactive desktop session to launch. Therefore, runtime verification is designated `CONDITIONALLY-VERIFIED`.
- **GitHub Actions Status:**
  - Last executed remote run `41392822006` failed on an obsolete commit (2026-11-02).
  - The verified code has not yet been pushed to trigger a new run on GitHub Actions.
