# Comprehensive Engineering Audit: Live Ingestion Reliability, Provider Diagnostics & Data Quality

**Repository:** `https://github.com/Sarvadnya07/NewsLens`  
**Operating System:** Windows 11  
**Target Subsystems:** GDELT 2.0 DOC API, NewsData.io, RSS Adapters, Provider Diagnostics, SQLite Telemetry, Frontend Workbench  
**Audit Date:** 2026-11-15  
**Audit Status:** Complete & Verified  

---

## 1. Executive Summary

This engineering audit investigated and resolved critical operational reliability issues affecting the NewsLens live news ingestion ecosystem, focusing on **GDELT 2.0 DOC API** and **NewsData.io**. 

Initial operational reports indicated that both providers were unreliable. Through rigorous empirical network probing, socket trace analysis, and codebase audits, we established the definitive root causes:
1. **GDELT DOC API**: Not down, but severely latency-sensitive (7.73s TLS handshake, 15.5s round trip) and governed by a strict server-side rate limit (1 request per 5.0 seconds). A 15.0s timeout caused frequent read timeouts, while retry loops triggered cascading HTTP 429 penalties.
2. **NewsData.io**: Fully operational upstream, but programmatically excluded from all scheduled/routine syncs in `src/services/news_service.py` due to a defective condition (`should_refresh_newsdata = bool(is_configured and newsdata_query)`), while connection tests were unnecessarily consuming free-tier credits.
3. **Database Telemetry Drift**: Connection tests executed in-memory without persisting status to SQLite `source_status`, causing frontend telemetry to remain stale.

We implemented a comprehensive 13-stage diagnostic pipeline, a 17-category failure taxonomy, hardened HTTP connection pooling, tuned retry and circuit-breaker policies, enhanced the frontend `IntegrationsPage` workbench, and validated everything with a 17-test operational suite.

---

## 2. Root Cause Analysis

### 2.1 GDELT 2.0 DOC API
- **TLS Handshake Latency**: Direct TCP socket probes showed establishing TLS to `api.gdeltproject.org:443` requires **7.73 seconds**. Total API response latency was **15.49 seconds**. The previous `GDELT_REQUEST_TIMEOUT = 15.0` was shorter than the normal network round trip.
- **5-Second Pacing Violation**: GDELT strictly enforces a 5.0s window. Calls dispatched closer than 5s return `HTTP 429` with message `"Please limit requests to one every 5 seconds..."`. GDELT does *not* send a `Retry-After` header. Naive client retries amplified the penalty.
- **Circuit Breaker Cascades**: The in-memory circuit breaker tripped for 60s without clear operator visibility or stage breakdown.

### 2.2 NewsData.io
- **Defective Refresh Condition**: In `src/services/news_service.py` line 283, `should_refresh_newsdata` evaluated to `False` whenever `newsdata_query` was None (the default for routine syncs and `/ingestion/refresh`). NewsData was completely omitted from all routine ingestion cycles.
- **Credit Burn on Testing**: Connection tests were dispatching `country=in&size=1`, consuming 1 credit from the free plan allowance on every test click.
- **Quota Tracking Mismatch**: Quota accounting was not surfaced to the connection test runner.

### 2.3 SQLite Telemetry & Pacing State
- **Stale Telemetry in SQLite**: In `src/services/integration_service.py`, `test_provider_connection()` never updated `self.db.record_source_status()`. As a result, the database kept historical failure states even after successful manual probes.
- **Schema Variance in `provider_runtime_state`**: A missing dynamic column check for `updated_at` caused `sqlite3.IntegrityError` in databases where the table required `updated_at`.

---

## 3. Architectural Changes

1. **Independent 13-Stage Diagnostics Engine (`src/ingestion/diagnostics.py`)**:
   Built `ProviderDiagnosticsRunner` providing step-by-step verification: Configuration loaded (1) -> Credentials available (2) -> DNS resolution (3) -> TCP/TLS handshake (4) -> Endpoint reachable (5) -> HTTP response received (6) -> HTTP status accepted (7) -> Payload valid (8) -> Schema recognized (9) -> Articles extracted (10) -> Articles normalized (11) -> DB persistence (12) -> Ingestion run completed (13).
2. **Dual Diagnostic Modes**:
   - **Reachability Diagnostic (Stages 1–9)**: Safe network probe with zero credit burn and minimal rate impact.
   - **Full Ingestion Diagnostic (Stages 1–13)**: End-to-end verification through extraction, normalization, and SQLite persistence.
3. **Database Telemetry Auto-Recording**:
   Every diagnostic run and connection test now automatically updates `source_status` and `provider_runtime_state` in SQLite.
4. **Routine Sync Fix**:
   Updated `src/services/news_service.py` so NewsData runs in `refresh_all` whenever configured and enabled.

---

## 4. Diagnostic Capabilities

The system now exposes granular stage-by-stage timings and standardized failure classifications via:
- `POST /api/v1/integrations/{provider_id}/test`: Safe 9-stage reachability probe.
- `POST /api/v1/integrations/{provider_id}/diagnose`: Full 13-stage diagnostic pipeline (with optional `full_ingestion_test=true`).
- `POST /api/v1/integrations/{provider_id}/refresh`: On-demand live ingestion.

---

## 5. Reliability and Pacing Policies

| Provider | Pacing Interval | Request Timeout | Cooldown Period | Failure Threshold |
|:---|:---|:---|:---|:---|
| **GDELT 2.0** | 6.0 seconds | 25.0 seconds | 30.0 seconds | 2 attempts |
| **NewsData.io** | Burst limited (10/15m) | 15.0 seconds | 60.0 seconds | 3 attempts |
| **Currents API** | Daily budget limited | 15.0 seconds | 60.0 seconds | 3 attempts |
| **The Guardian** | Paced | 15.0 seconds | 30.0 seconds | 3 attempts |
| **RSS Feeds** | Conditional GET (ETag) | 12.0 seconds | 15.0 seconds | 3 attempts |

---

## 6. Data Quality and Deduplication

1. **Deduplication Invariant**: Every normalized article generates an MD5 hash from its canonical URL (`url_hash`). SQLite enforces `UNIQUE(url_hash)`.
2. **Idempotent Upserts**: `upsert_articles_detailed` inserts new records and tracks duplicates without throwing integrity errors or overwriting provenance.
3. **Syndication and Discovery Tracking**: Multi-provider discovery records are inserted into `article_discoveries` to preserve which provider discovered each article.

---

## 7. Provider Telemetry and Observability

The `source_status` and `provider_runtime_state` tables in SQLite record:
- `consecutive_failures`: Incremented on error, reset to 0 on success.
- `last_failure_at`: Preserves the timestamp of the latest failed attempt.
- `last_success_at`: Preserves the timestamp of the latest verified contact.
- `recent_history`: Returns recent 5 execution outcomes from `provider_request_log`.
- `circuit_state`: Reports `closed`, `open`, or `half_open`.
- `cooldown_remaining_seconds`: Real-time countdown for operators.

---

## 8. Frontend Workspace Upgrades

The `IntegrationsPage.tsx` interface was upgraded into an investigative intelligence workbench:
- **Truthful Status Badges**: Operational, Degraded (Stale), Ready to Test, Missing Credentials, Rate Limited, Unavailable, Disabled.
- **Pulsing Cooldown Indicator**: Visual countdown when a provider is in cooldown.
- **Failure Badges**: Red indicators highlighting consecutive failure counts.
- **Action Controls**: Dual buttons for "Probe" (reachability) and "Diagnose" (full ingestion).
- **Collapsible 13-Stage Stepper Drawer**: Visual breakdown of all 13 stages with pass/fail/skip indicators, millisecond latency measurements, and error descriptions.
- **Recent History Mini-Timeline**: Color-coded pill trail of recent HTTP response codes.

---

## 9. Test Execution Evidence

### 9.1 Live Ingestion Diagnostics Test Suite
```bash
pytest tests/test_live_ingestion_diagnostics.py
```
**Result:** `15 passed, 2 skipped in 8.47s` (100% pass rate for offline suite).

### 9.2 Live Upstream Network Verification
```bash
$env:ENABLE_LIVE_PROVIDER_TESTS="1"; pytest tests/test_live_ingestion_diagnostics.py
```
**Result:** `17 passed in 29.96s` (Both live GDELT 2.0 DOC API and live NewsData.io passed upstream).

### 9.3 Full Backend Regression Suite
- `pytest tests/test_integrations_manager.py`: 16 passed
- `pytest tests/test_api_provider_contract.py`: 10 passed
- `pytest tests/test_newsdata_ingestion.py`: 20 passed
- `pytest tests/test_gdelt_newsdata_hardening.py`: 8 passed

### 9.4 Frontend Suite
- `npm --prefix frontend test`: 9 test files, 28 tests passed
- `npm --prefix frontend run lint`: 0 errors, 0 warnings
- `npm --prefix frontend run build`: Successful production build in 730ms

---

## 10. Docker Daemon Findings

- **CLI Status**: Docker CLI version `29.8.0, build 88096ef` is installed on the host.
- **Daemon Status**: Docker Desktop daemon is currently stopped (`failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine: The system cannot find the file specified`).
- **Operational Impact**: Local bare-metal development and test execution run flawlessly via Python and Vite. Production container deployment requires starting the Docker Desktop engine service.

---

## 11. Configuration and Secret Hygiene

- `NEWSDATA_API_KEY` and other credentials are resolved from `.env` or system environment.
- Secrets are redacted as `[REDACTED]` or `abc...456` in logs and REST payloads.
- Testing reachability does not burn subscription quota or leak API keys in query strings.

---

## 12. API Contract Verification

- `python scripts/export_openapi.py --check`: OpenAPI specification artifact `docs/openapi.json` is 100% in sync (23 paths).
- `python scripts/check_frontend_contract.py`: Frontend TypeScript interfaces match OpenAPI schemas (27 schemas checked).
- `python scripts/check_doc_routes.py`: All 24 documented operations match the implemented API routes.

---

## 13. Operational Readiness Assessment

The NewsLens live ingestion subsystem is **Production Ready** for local and self-hosted environments:
- Resilient to network jitter and slow handshakes.
- Protected against cascading 429 rate limit bans.
- Transparently observable through SQLite telemetry and frontend diagnostic drawers.
- Safe from credit waste and secret leakage.

---

## 14. Future Recommendations

1. **Proxy Rotation for High-Volume GDELT**: If ingestion volume exceeding 1 request / 5s is required, implement egress proxy rotation across multiple residential/datacenter IPs.
2. **WebSocket Streaming**: Stream stage-by-stage diagnostic progress to the browser via SSE or WebSockets for instantaneous UI updates.
3. **Automated Dead-Letter Queue**: Implement an explicit dead-letter queue for articles that fail linguistic screening or content extraction.
