# NewsLens — Code Quality Remediation Matrix

**Date:** 2026-12-08  
**Branch:** `refactor/code-quality-remediation`  
**Base:** `origin/main` (`4f17d6180aa2c040853f9af2d56b90842abf3942`)

---

## 1. Summary by Remediation Theme

| Area | Baseline Issue / Hotspot | Change Implemented | Files Changed | Verification |
|---|---|---|---|---|
| **Shared Provider HTTP & Probe Handling (Duplication / Complexity)** | Duplicated HTTP dispatch, status classification, and exception mapping across `currents.py`, `guardian.py`, and `factcheck.py` | Created shared helper module `src/ingestion/provider_http.py` (`dispatch_provider_request`, `classify_probe_http_failure`, `classify_probe_exception`) and refactored all three clients while preserving caller `http_get=requests.get` patching and `(400, 403)` vs `(401, 403)` status codes | `src/ingestion/provider_http.py`, `src/ingestion/currents.py`, `src/ingestion/guardian.py`, `src/ingestion/factcheck.py` | `pytest tests/test_integrations_manager.py -q` (16 passed); `CurrentsClient.fetch_profile` and `GuardianClient.fetch_profile` C901 reduced to `<= 10` |
| **GDELT Retry & Response Classification (Complexity)** | Monolithic `GdeltClient.fetch_articles` (`C901 = 21`) mixing retry loops, backoff, `Retry-After` tracking, and HTTP classification | Extracted `_get_with_retries` and `_classify_non_200_response` returning `(response, failure_result, retry_after)` | `src/ingestion/gdelt.py` | `GdeltClient.fetch_articles` C901 reduced from `21` to `11`; `pytest tests/test_ingestion_reliability.py -q` (56 passed) |
| **NewsData Request & Normalization (Complexity / Duplication)** | High-complexity `NewsDataClient.fetch_profile` (`28`), `_execute_request` (`24`), and `_normalize_items` (`15`) | Extracted `_build_profile_params`, `_classify_http_response`, `_resolve_publisher_country`, `_resolve_language_code`, and `_normalize_single_item` | `src/ingestion/newsdata.py` | `fetch_profile` reduced `28 -> 19`, `_execute_request` reduced `24 -> 17`, `_normalize_items` reduced `<= 10`; `pytest tests/test_newsdata_ingestion.py -q` |
| **RSS Feed Fetching (Complexity / Duplication)** | Monolithic `RssIngestionService.fetch_feed_result` (`C901 = 25`) mixing error-result creation, HTTP streaming, and feed parsing | Extracted `_error_result` and `_fetch_feed_bytes` | `src/ingestion/rss.py` | `fetch_feed_result` reduced from `25` to `<= 10`; `_fetch_feed_bytes` at `17` |
| **Integration Manager Dispatch & Status (Complexity / Coupling)** | `IntegrationManager.get_provider_status` (`C901 = 17`) and branching `refresh_provider` | Extracted `_compute_cooldown_remaining`, `_resolve_status_label`, `_persist_fetch_refresh`, and handler dispatch mapping in `refresh_provider` | `src/services/integration_service.py` | `get_provider_status` reduced from `17` to `<= 10`; `pytest tests/test_integrations_manager.py tests/test_gdelt_newsdata_hardening.py -q` |
| **NewsService Provider Upsert Consolidation (Duplication)** | Duplicated provider persistence logic between `refresh_gdelt` and `refresh_newsdata` | Extracted shared helper `_upsert_provider_result` used by both `refresh_gdelt` and `refresh_newsdata` | `src/services/news_service.py` | `pytest tests/test_backend_validation.py tests/test_quality_remediation.py -q` |
| **Database Article Upsert Consolidation (Duplication)** | Duplicated SQL parameter construction and row insertion between `upsert_article` and `upsert_articles` | Extracted `_article_insert_params` and `_insert_article_row` shared across single and batch upserts | `src/storage/database.py` | `pytest tests/test_database_performance.py tests/test_quality_remediation.py -q` |
| **Test Fixture Hygiene (Security Scanner Findings)** | Static synthetic key strings in tests (`super_secret_key_12345`, `curr_secret_key_67890`, `guard_secret_key_99999`, `env_secret_key_xyz`, `secret_key_val`) | Replaced with runtime-generated `secrets.token_hex(8)` placeholders | `tests/test_integrations_manager.py`, `tests/test_newsdata_ingestion.py` | `pytest tests/test_integrations_manager.py tests/test_newsdata_ingestion.py -q` (36 passed) |
| **Regression Coverage Expansion** | Needed dedicated parity & retry-edge tests for refactored paths | Added `tests/test_quality_remediation.py` covering provider reservation lifecycle, GDELT retry scenarios, and single vs batch upsert parity | `tests/test_quality_remediation.py` | Included in full suite (`418 passed, 4 skipped`) |

---

## 2. McCabe Complexity Delta (`ruff check --select C901 --config "lint.mccabe.max-complexity = 10" src backend`)

- **Baseline functions > 10:** `22`
- **Post-remediation functions > 10:** `18` (`-4` functions eliminated from >10; several others reduced significantly)
- **Eliminated from >10 list (`<= 10` after refactor):**
  - `CurrentsClient.fetch_profile` (`19` -> `<= 10`)
  - `GuardianClient.fetch_profile` (`18` -> `<= 10`)
  - `IntegrationManager.get_provider_status` (`17` -> `<= 10`)
  - `NewsDataClient._normalize_items` (`15` -> `<= 10`)
  - `RssIngestionService.fetch_feed_result` (`25` -> `<= 10`; extracted `_fetch_feed_bytes` at `17`)
- **Reduced in complexity (still >10):**
  - `NewsDataClient.fetch_profile`: `28` -> `19`
  - `NewsDataClient._execute_request`: `24` -> `17`
  - `GdeltClient.fetch_articles`: `21` -> `11`
