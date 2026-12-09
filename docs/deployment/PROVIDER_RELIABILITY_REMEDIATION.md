# NewsLens India — Provider & Ingestion Reliability Remediation Report

**Branch:** `fix/provider-telemetry-remediation` (from `main` `eebf8fe`)  
**Date:** 2026-12-09  
**Scope:** Feature-freeze remediation across provider configuration parity, telemetry integrity, overview summary counter arithmetic, administrative session security, and live RSS/GDELT verification.

---

## 1. Root Causes Identified & Remediated

1. **Disabled Free Keyless Providers in Render Configuration (`render.yaml`):**
   - *Defect:* `GDELT_ENABLED`, `PIB_ENABLED`, `ABP_RSS_ENABLED`, and `AMAR_UJALA_RSS_ENABLED` were set to `"false"`, disabling free keyless Indian RSS and GDELT ingestion on Render despite `src/config.py` defaults.
   - *Fix:* Enabled `GDELT_ENABLED`, `PIB_ENABLED`, `ABP_RSS_ENABLED`, and `AMAR_UJALA_RSS_ENABLED` (`"true"`) in [render.yaml](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/render.yaml), while keeping API-key-based providers (`NEWSDATA_ENABLED`, `GOOGLE_FACTCHECK_ENABLED`, `GUARDIAN_ENABLED`, `CURRENTS_ENABLED`) `"false"` when keys are absent.

2. **Reachability Probes Forging Ingestion `last_success_at` & `"operational"` Status:**
   - *Defect:* `IntegrationManager._record_connection_outcome()` and `ProviderDiagnosticsRunner._conclude_report()` called `record_source_status(..., status="success")` during HTTP probes (`test_provider_connection`, `diagnose_provider`). `DatabaseManager._write_source_status()` then updated `last_successful_refresh_at = now` even when `0` articles were ingested. Meanwhile `IntegrationManager._assemble_provider_status()` evaluated freshness against `last_attempt_at` instead of `last_successful_refresh_at`, causing probes or recent failed attempts to masquerade as healthy operational ingestion.
   - *Fix:*
     - Added `is_ingestion: bool = True` to `DatabaseManager._write_source_status()` and `DatabaseManager.record_source_status()` in [database.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/src/storage/database.py). Probes (`is_ingestion=False`) update `last_attempt_at`, `last_attempt_status`, `last_http_status`, `last_latency_ms`, and `error_message` without touching `last_successful_refresh_at`.
     - Updated [diagnostics.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/src/ingestion/diagnostics.py) to pass `is_ingestion=False` and skip persisting fake `STATUS_PROVIDER_UNAVAILABLE` (`500`) rows when `overall_status` is `misconfigured`, `not_configured`, or `disabled`.
     - Updated [integration_service.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/src/services/integration_service.py) to measure health freshness strictly from `last_successful_refresh_at`, require `has_successful_ingestion` before marking `"operational"` (`"configured_not_tested"` when only probes succeeded; `"degraded"` when ingestion is stale), skip corrupting `source_status` on `not_configured`/`disabled`/`unsupported` connection tests, and inject `db=self.db` into `RssIngestionService` and `GdeltClient` so conditional cache and GDELT durable circuit/rate-gate state persist across requests.

3. **Overlapping & Misleading Overview Summary Counters (`IntegrationsOverview`):**
   - *Defect:* `GET /api/v1/integrations` double-counted disabled providers lacking API keys into both `disabled_count` and `awaiting_credentials_count`, excluded `backlog`/`retired`/`degraded`/`rate_limited`/`provider_error`/`configured_not_tested` counts, and the frontend labeled `disabled_count` as `"Disabled / Inactive"`.
   - *Fix:* Extended [integrations.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/backend/schemas/integrations.py) and [integrations.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/backend/api/routes/integrations.py) with an exact mutually exclusive partition over `total_registered` (`operational_count + degraded_or_failed_count + configured_not_tested_count + awaiting_credentials_count + disabled_count + backlog_count + retired_count == total_registered`) plus explicit capability flags (`active_count`, `enabled_count`, `configured_count`). Reconciled [types/api.ts](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/frontend/src/types/api.ts), [IntegrationsPage.tsx](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/frontend/src/pages/IntegrationsPage.tsx), and [openapi.json](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/openapi.json).

4. **Ingestion Admin Session Signature Parity (`backend/main.py`):**
   - Explicitly declared `X-Admin-Session` on `verify_ingestion_access()` in [main.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/backend/main.py) and verified full `ADMIN_API_KEY -> POST /admin/session -> X-Admin-Session -> POST /diagnose & /refresh -> DELETE /admin/session -> 401` lifecycle via automated tests.

---

## 2. Files Modified

- [render.yaml](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/render.yaml)
- [src/storage/database.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/src/storage/database.py)
- [src/ingestion/diagnostics.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/src/ingestion/diagnostics.py)
- [src/services/integration_service.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/src/services/integration_service.py)
- [backend/main.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/backend/main.py)
- [backend/schemas/integrations.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/backend/schemas/integrations.py)
- [backend/api/routes/integrations.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/backend/api/routes/integrations.py)
- [docs/openapi.json](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/openapi.json)
- [frontend/src/types/api.ts](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/frontend/src/types/api.ts)
- [frontend/src/pages/IntegrationsPage.tsx](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/frontend/src/pages/IntegrationsPage.tsx)
- [tests/test_provider_telemetry_remediation.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/tests/test_provider_telemetry_remediation.py)
