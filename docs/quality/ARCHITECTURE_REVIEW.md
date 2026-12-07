# NewsLens — Architecture & Maintainability Review

**Date:** 2026-12-08  
**Branch:** `refactor/code-quality-remediation`

---

## 1. Architectural Boundaries Preserved

The remediation kept the existing layered architecture intact without introducing breaking changes to public APIs, database schemas, ML artifacts, or deployment configurations:

1. **API Layer (`backend/api/routes/*`)**: All 24 OpenAPI paths / 25 operations remain unchanged (`scripts/export_openapi.py --check`, `scripts/check_doc_routes.py`, and `scripts/check_frontend_contract.py` all pass).
2. **Service Layer (`src/services/*`)**:
   - `IntegrationManager` (`src/services/integration_service.py`) now delegates cooldown math, status resolution, fetch-refresh persistence, and per-provider refresh routing via clean helpers and a dispatch map.
   - `NewsLensService` (`src/services/news_service.py`) shares `_upsert_provider_result` across `refresh_gdelt` and `refresh_newsdata` instead of duplicating persistence and telemetry bookkeeping.
3. **Ingestion Layer (`src/ingestion/*`)**:
   - Extracted `src/ingestion/provider_http.py` to centralize bounded HTTP dispatch (`dispatch_provider_request`) and probe error classification (`classify_probe_http_failure`, `classify_probe_exception`) across `currents.py`, `guardian.py`, and `factcheck.py`.
   - Caller-level `http_get=requests.get` injection preserves existing test monkeypatching (`@patch("src.ingestion.currents.requests.get")`, `@patch("src.ingestion.guardian.requests.get")`) and SSRF/transport boundaries.
   - `gdelt.py`, `newsdata.py`, and `rss.py` separate retry/transport mechanics from response normalization.
4. **Storage Layer (`src/storage/database.py`)**:
   - Unified single (`upsert_article`) and batch (`upsert_articles`) SQLite writes behind `_article_insert_params` and `_insert_article_row`, eliminating schema-drift risk between single and bulk insertion paths.

---

## 2. Diff Footprint

Across the 11 modified tracked files (compared against `origin/main` at `4f17d6180aa2c040853f9af2d56b90842abf3942`):
- **Insertions:** `909`
- **Deletions:** `1314`
- **Net reduction:** `-405` lines in existing files, alongside focused shared module `src/ingestion/provider_http.py` and dedicated regression tests `tests/test_quality_remediation.py`.

---

## 3. Remaining Complexity Hotspots (Deferred / Low-Risk)

The remaining 18 functions with McCabe complexity `> 10` (`ruff C901`) are concentrated in:
- Query/text parsing and FTS5 sanitization (`src/search/query_parser.py:parse_search_query` = `37`, `src/search/engine.py:_execute_fts_search` = `15`, `src/search/fact_check_search.py:_merge_results` = `11`)
- Diagnostics state inspection (`src/ingestion/diagnostics.py:_diagnose_gdelt` = `23`, `_diagnose_newsdata` = `15`)
- Investigation assembly (`src/services/news_service.py:get_article_investigation` = `20`)
- Security-critical URL/body validation (`src/ingestion/ssrf.py:validate_outbound_url` = `17`, `src/ingestion/transport.py:_bounded_body` = `15`)

These were intentionally left untouched where further splitting risked altering subtle security, diagnostic, or FTS5 parsing edge cases outside the scope of safe, minimal refactoring.
