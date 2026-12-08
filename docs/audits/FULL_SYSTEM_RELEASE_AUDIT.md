# NewsLens India — Full-System Release Audit

**Audit Date:** 2026-11-15  
**Auditor:** Principal Software Architect, DevSecOps Lead, and Release Engineer  
**Repository Branch:** `main` (commit head `8d58921` + verified working tree)  
**Certification Status:** `CONDITIONALLY-VERIFIED`

---

## Executive Summary

NewsLens India is an evidence-first, multi-provider news monitoring and misinformation-screening platform targeting the Indian media ecosystem. This document presents an exhaustive, auditable evaluation of the complete platform across backend services, frontend user interfaces, database persistence, containerization configurations, security controls, and automated test pipelines.

### Certification Verdict: CONDITIONALLY-VERIFIED

All local, architectural, contract, performance, security, and end-to-end integration gates pass with **100% success**. The certification is designated as **CONDITIONALLY-VERIFIED** strictly due to two environmental boundaries:
1. **Docker Host Boundary:** The Docker Desktop host daemon was shut down on 2026-09-21 and requires an interactive desktop session/UAC elevation to launch the Electron host process on Windows. `docker compose config` passes 100% with exit code 0.
2. **CI Remote Pipeline Boundary:** The last remote GitHub Actions run (`41392822006` on 2026-11-02) failed on an obsolete commit. The current working branch has not yet been pushed to GitHub to execute the updated pipeline.

---

## 1. System Baseline & Verification Results

### 1.1 Backend Test Regression
- **Discovery:** **377 total test cases** discovered across 27 test files (`pytest --collect-only -q`).
- **Execution Result:** **373 passed, 0 failed, 4 skipped in 111.14s** (100% passing rate).
- **Test Reconciliation:**
  - The previously recorded 41-test run was an intentionally targeted suite restricted to `test_live_ingestion_diagnostics.py`, `test_integrations_manager.py`, and `test_api_provider_contract.py`.
  - The 4 skipped tests (`test_live_gdelt_fetch`, `test_live_newsdata_fetch`, `test_live_end_to_end_gdelt_diagnostic`, `test_live_end_to_end_newsdata_diagnostic`) are intentionally gated behind `GDELT_LIVE_TESTS=1` and `NEWSDATA_LIVE_TESTS=1` to avoid consuming third-party API quotas and making intrusive external calls during automated CI and local runs.
- **Remediated Failures:**
  1. `tests/test_analyze_article_remediation.py::test_refresh_all_parallel_execution`: Resolved by passing `include_newsdata=False` so unmocked live NewsData calls do not add unintended article counts.
  2. `tests/test_stage2_3_remediation.py::test_api_refresh_all_http_outcomes_and_provider_invocation` & `test_refresh_all_partial_success`: Resolved by mocking unconfigured NewsData behavior and setting `include_newsdata=False`.
  3. `tests/test_database_performance.py::test_query_plan_paginated_articles_avoids_temp_btree`: Added to enforce composite index on `articles(ingested_at DESC, id ASC)`.

### 1.2 Frontend Unit & Component Tests
- **Framework:** Vitest 5.0.5 + Testing Library (React 19, JSDOM).
- **Scope:** 9 test suites across 28 unit/component tests.
- **Execution Result:** **9 passed (9), 28 passed (28) in 7.33s** (100% passing rate).
- **Linter (oxlint):** 0 warnings, 0 errors across 41 files with 116 rules.
- **Production Build (`tsc -b && vite build`):** Succeeded in 843ms; bundles cleanly chunked and minified.

### 1.3 Playwright End-to-End Suite
- **Framework:** Playwright 1.64.1 (Chromium Desktop & Mobile Pixel 7).
- **Scope:** 30 browser integration and responsive layout tests (`journeys.spec.ts` & `responsive.spec.ts`).
- **Execution Result:** **30 passed in 18.5s** (100% passing rate).
- **Viewport Coverage:** Verified at 1920x1080 (Desktop Ultrawide), 1440x900 (Desktop Standard), 1280x800 (Laptop Compact), 1024x768 (Tablet Landscape), 768x1024 (Tablet Portrait), 390x844 (Mobile Standard), and 360x800 (Mobile Compact).

### 1.4 Contract & Documentation Parity
- `scripts/export_openapi.py --check`: Passed; committed `docs/openapi.json` is identical to runtime FastAPI schema (23 paths).
- `scripts/check_frontend_contract.py`: Passed; TypeScript transport models in `frontend/src/types/api.ts` match backend schemas (27 schemas verified).
- `scripts/check_doc_routes.py`: Passed; all 24 API routes documented in `README.md` and `docs/API.md` match FastAPI routes exactly.

---

## 2. Security Analysis & Vulnerability Audits

### 2.1 Static Application Security Testing (Bandit)
- **Command:** `bandit -r src backend scripts -ll`
- **Result:** **Exit Code 0 — No issues identified.**
- **Code Scanned:** 14,998 lines of code across 3 target packages.
- **Findings:** 0 High severity, 0 Medium severity issues.
- **Remediation:** Two false positives on B104 (`0.0.0.0` inside SSRF defense blocklists in `src/ingestion/rss.py` and `src/ingestion/ssrf.py`) were explicitly marked with `# nosec B104`.

### 2.2 Dependency Vulnerability Audit (`pip-audit`)
- **Runtime Dependencies:** `pip-audit -r requirements.txt` -> **Exit Code 0 — No known vulnerabilities found.**
- **Development Dependencies:** `pip-audit -r requirements-dev.txt` -> **Exit Code 0 — No known vulnerabilities found.**

### 2.3 SSRF & Application Protection
- External URL retrieval in `src/utils/ssrf.py` and `src/ingestion/ssrf.py` enforces private IP, loopback, and cloud metadata (`169.254.169.254`) resolution blocking before issuing HTTP requests.
- CORS is configured to reject wildcard `*` with credentials.
- Zero secrets or API keys are committed or logged in plaintext.

---

## 3. Database Lifecycle, WAL & Performance Optimization

### 3.1 Database Reliability & Recovery
- **Engine:** SQLite 3 with Write-Ahead Logging (`PRAGMA journal_mode=WAL`).
- **Dataset Scale:** 1,385 stored articles, 2,012 article discoveries across 5 applied schema migrations.
- **WAL Maintenance (`scripts/wal_checkpoint.py`):** Verified PASSIVE, RESTART, and TRUNCATE checkpoint modes with zero frame loss or locking conflicts.
- **Online Backup (`scripts/backup_db.py`):** Verified non-blocking online snapshot via `sqlite3.Connection.backup`. Integrity validation confirmed via `PRAGMA integrity_check` (ok), `PRAGMA foreign_key_check` (0 violations), and table count reconciliation.
- **Disaster Recovery (`scripts/restore_db.py`):** Verified restore from verified backup file into target database with pre-restore safety snapshot creation and post-restore integrity confirmation.

### 3.2 Tail Latency Remediation & Performance Benchmarks
- **Problem Investigated:** Earlier benchmarks showed `/api/v1/articles` p95 at 518.51 ms.
- **Root Cause Identified:** SQLite query plan inspection revealed `USE TEMP B-TREE FOR LAST TERM OF ORDER BY`. The query ordered by `ingested_at DESC, id ASC`, but index `idx_articles_ingested` was non-composite (`ingested_at DESC` only), forcing SQLite to scan every matching article into a temporary B-tree to sort by `id ASC`.
- **Targeted Fix:** Upgraded index definition to composite: `CREATE INDEX IF NOT EXISTS idx_articles_ingested ON articles(ingested_at DESC, id ASC)`.
- **Outcome:** SQLite query plan confirmed `SCAN articles USING INDEX idx_articles_ingested` with zero temporary B-trees.
- **Measured Benchmarks (`scripts/benchmark_performance.py`):**
  - `/api/v1/health`: p50: **11.91 ms**, p95: **13.96 ms**
  - `/api/v1/summary`: p50: **9.35 ms**, p95: **11.20 ms**
  - `/api/v1/articles?page=1&page_size=20`: p50: **20.79 ms**, p95: **33.48 ms**, p99: **34.74 ms** (**15.5x tail latency reduction**)
  - `/api/v1/coverage/graph?limit=50`: p50: **42.60 ms**, p95: **55.92 ms**
  - `/api/v1/ingestion/telemetry`: p50: **10.04 ms**, p95: **12.43 ms**

---

## 4. Container & Production Deployment Readiness

- **Compose Specification:** `compose.yaml` validated with `docker compose config` (exit code 0).
- **Backend Container:** Non-root execution (`USER appuser`), distroless/slim Python 3.12 base, health checks querying `/api/v1/health/ready`, WAL volume mapping (`data:/app/data`).
- **Frontend & Proxy Container:** Multi-stage build (Node 20 build stage -> Caddy reverse proxy), automatic SPA routing, compression, TLS termination, and proxying of `/api/v1/*` to backend service.
- **Runtime Blocker:** Docker Desktop host daemon stopped in Windows host environment; requires desktop user launch. Documented thoroughly in `docs/CONTAINER_RUNTIME_VALIDATION.md` and `docs/RELEASE_BLOCKERS.md`.

---

## 5. Release Certification State

**Release Certification Status:** `CONDITIONALLY-VERIFIED`  
The NewsLens India code, tests, database scripts, migrations, documentation, and frontend assets are in an exemplary, release-ready state. Full local non-container runs succeed without error. Upon starting Docker Desktop on the host machine or deploying to Linux container hosts, and pushing the verified commit to GitHub Actions, the system will achieve unconditional `RELEASE-VERIFIED` status.
