# NewsLens — Baseline Code Quality & Polyscan Audit Report

**Audit Date:** 2026-12-08  
**Branch:** `refactor/code-quality-remediation` (branched from `origin/main` at `4f17d6180aa2c040853f9af2d56b90842abf3942`)  

---

## 1. Analyzer Availability & Baseline Tooling
- **Polyscan / pyscn 1.33.4:** Not installed in the local execution environment (`polyscan: NOT_FOUND`, `pyscn: NOT_FOUND`). Historical Polyscan baseline (`88/100 (B)`, `59` issues) is used as the reference register alongside live local static analysis (`ruff check --select C901`, `bandit`, `mypy`).
- **Live McCabe Complexity Baseline (`ruff check --select C901 --config "lint.mccabe.max-complexity = 10" src backend`):**
  - `22` functions exceeded complexity `10`:
    - `parse_search_query` (`37`) — `src/search/query_parser.py`
    - `NewsDataClient.fetch_profile` (`28`) — `src/ingestion/newsdata.py`
    - `RssIngestionService.fetch_feed_result` (`25`) — `src/ingestion/rss.py`
    - `NewsDataClient._execute_request` (`24`) — `src/ingestion/newsdata.py`
    - `IntegrationDiagnostics._diagnose_gdelt` (`23`) — `src/ingestion/diagnostics.py`
    - `GdeltClient.fetch_articles` (`21`) — `src/ingestion/gdelt.py`
    - `NewsLensService.get_article_investigation` (`20`) — `src/services/news_service.py`
    - `CurrentsClient.fetch_profile` (`19`) — `src/ingestion/currents.py`
    - `GuardianClient.fetch_profile` (`18`) — `src/ingestion/guardian.py`
    - `IntegrationManager.get_provider_status` (`17`) — `src/services/integration_service.py`
    - `validate_outbound_url` (`17`) — `src/ingestion/ssrf.py`
    - `NewsDataClient._normalize_items` (`15`), `IntegrationDiagnostics._diagnose_newsdata` (`15`), `_bounded_body` (`15`), `ArticleSearchEngine._execute_fts_search` (`15`), `NewsDeduplicator.find_related_and_duplicates` (`14`), `IntegrationManager.test_provider_connection` (`13`), `detect_text_language` (`12`), `_generate_evidence_assessment` (`11`), `IngestionOrchestrator.run` (`11`), `normalize_published_at` (`11`), `FactCheckSearchEngine._merge_results` (`11`).

## 2. Historical Polyscan Issue Breakdown (59 Issues)
| Category | Reported Issues |
|---|---:|
| Complexity | 11 |
| Dead code | 0 |
| Duplication | 28 |
| Coupling | 3 |
| Cohesion | 1 |
| Dependencies | 0 |
| Architecture | 10 |
| Security | 6 |
| **Total** | **59** |

## 3. Baseline Security Verification
- `tests/test_integrations_manager.py:366-368` and `tests/test_newsdata_ingestion.py:100,258` contained synthetic static test strings (`super_secret_key_12345`, `curr_secret_key_67890`, `guard_secret_key_99999`, `env_secret_key_xyz`, `secret_key_val`) that trigger generic secret-pattern scanners.
- `bandit -r src backend scripts -ll` reported `0` Medium/High issues.
- `pip-audit -r requirements.txt` reported `No known vulnerabilities found`.
