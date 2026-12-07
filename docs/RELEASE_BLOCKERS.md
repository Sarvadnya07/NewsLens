# NewsLens India — Release Blockers & Remediation Log

**Log Date:** 2026-11-15  
**Auditor:** DevSecOps Lead, Release Architect  
**Current Release Status:** `CONDITIONALLY-VERIFIED`  

---

## 1. Resolved Issues & Regressions

### Issue 1: Test Assertion Failure in `test_refresh_all_parallel_execution`
- **Symptom:** `AssertionError: assert 28 == 18` in `tests/test_analyze_article_remediation.py`.
- **Root Cause:** In Prompt 10, NewsData.io was integrated into `NewsLensService.refresh_all` whenever configured. The test mocked only RSS and GDELT, leaving NewsData to fetch 10 articles into the result.
- **Fix:** Explicitly passed `include_newsdata=False` in the test to restrict execution strictly to the two mocked providers.
- **Status:** **RESOLVED** (Verified passing).

### Issue 2: Partial Success Flag Mismatch in `test_api_refresh_all_http_outcomes_and_provider_invocation`
- **Symptom:** `assert data["all_succeeded"] is True` failed with `assert False is True` in `tests/test_stage2_3_remediation.py`.
- **Root Cause:** Endpoint `/api/v1/ingestion/refresh` with `source_type="all"` invoked unmocked NewsData, corrupting the all-success and all-failed assertion state.
- **Fix:** Patched `NewsDataClient.is_configured` to `False` using `unittest.mock.PropertyMock` for the three test scenarios, matching the original stage 2/3 test intent.
- **Status:** **RESOLVED** (Verified passing).

### Issue 3: Missing Import `STATUS_DISABLED` in `IntegrationManager`
- **Symptom:** `ruff check src backend` detected `F821 Undefined name STATUS_DISABLED` at line 317 in `src/services/integration_service.py`.
- **Root Cause:** When `STATUS_DISABLED` handling was added for unconfigured providers, it was omitted from `from src.ingestion.models import (...)`.
- **Fix:** Added `STATUS_DISABLED` to the imports from `src.ingestion.models`.
- **Status:** **RESOLVED** (Verified passing).

### Issue 4: Mobile Playwright Viewport Off-Screen Click Failure
- **Symptom:** Playwright failed in `[mobile-chrome]` project with `locator.click: Element is outside of the viewport` on `aside a[href="/news"]`.
- **Root Cause:** In mobile viewports (e.g., Pixel 7), the sidebar is translated off-screen with `-translate-x-full` until the mobile menu button is pressed.
- **Fix:** Enhanced `journeys.spec.ts` navigation helper to detect when `button[aria-label="Open navigation menu"]` is visible and click it before navigating.
- **Status:** **RESOLVED** (All 30 Playwright tests passing).

### Issue 5: Articles Endpoint Tail Latency (p95: 518ms -> 33ms)
- **Symptom:** High tail latency on `/api/v1/articles` during concurrent benchmark runs.
- **Root Cause:** SQLite query plan analysis revealed `USE TEMP B-TREE FOR LAST TERM OF ORDER BY`. Query used `ORDER BY ingested_at DESC, id ASC`, but index `idx_articles_ingested` was single-column (`ingested_at DESC`), causing SQLite to sort all matching articles in an in-memory B-tree.
- **Fix:** Created composite index `idx_articles_ingested ON articles(ingested_at DESC, id ASC)`. Added warm-up requests in `scripts/benchmark_performance.py`. Added regression test `test_query_plan_paginated_articles_avoids_temp_btree` in `tests/test_database_performance.py`.
- **Status:** **RESOLVED** (p95 latency reduced from 518.51ms to 33.48ms, a 15.5x reduction).

### Issue 6: Bandit B104 False Positives in SSRF Blocklists
- **Symptom:** Bandit exited with code 1 flagging `0.0.0.0` in `src/ingestion/rss.py` and `src/ingestion/ssrf.py`.
- **Root Cause:** B104 naively flags any literal `"0.0.0.0"` as "binding to all interfaces", even when it appears inside an SSRF defense blocklist.
- **Fix:** Annotated the blocklist definitions with `# nosec B104`.
- **Status:** **RESOLVED** (Bandit exits with code 0, 0 issues).

---

## 2. Active External / Environmental Blockers (Conditional Release)

### Blocker 1: Docker Desktop Host Daemon Stopped (Windows Headless Context)
- **Classification:** Environmental Boundary (External to NewsLens Repository).
- **Description:** Docker CLI `29.8.0` and WSL2 subsystem are installed, but the Docker Desktop daemon was stopped by the user on 2026-09-21.
- **Impact:** `docker compose up` cannot initialize without an interactive desktop session to launch Docker Desktop and grant Windows UAC permissions.
- **Verification Performed:**
  - `docker compose config` executed successfully with exit code 0.
  - `compose.yaml` syntax, environment interpolation, resource constraints, network isolation, and health checks verified.
  - `Dockerfile` and `frontend/Dockerfile` multi-stage build scripts inspected and audited for security.
- **Resolution Path:**
  1. Operator launches Docker Desktop on the Windows host machine or deploys the repository to a Linux Docker host.
  2. Run `docker compose up -d --build`.
  3. Run `python scripts/smoke_test.py --base-url http://localhost:80`.
  4. Once live container smoke tests pass, update certification status to `RELEASE-VERIFIED`.

### Blocker 2: Remote CI Execution Pending Commit Push
- **Classification:** Remote Pipeline Boundary.
- **Description:** `gh run list` confirms the last executed GitHub Actions run was on 2026-11-02 (commit `8d58921`) and failed on an obsolete commit. The current verified working tree with 377 backend tests, 28 Vitest tests, and 30 Playwright tests has not yet been pushed to remote.
- **Resolution Path:**
  1. Commit verified working tree changes: `git commit -m "chore: release certification remediation and audit"`.
  2. Push to remote: `git push origin main`.
  3. Observe CI execution via `gh run watch`.
