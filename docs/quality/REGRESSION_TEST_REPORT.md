# NewsLens — Regression Test & Contract Verification Report

**Date:** 2026-12-08  
**Branch:** `refactor/code-quality-remediation`

---

## 1. Backend Test Execution

- **Targeted Ingestion Reliability Run:**
  - Command: `pytest tests/test_ingestion_reliability.py -q`
  - Result: `56 passed in 12.33s`
  - Key regression verified: `test_gdelt_429_honours_retry_after_once` passed after fixing `_get_with_retries` / `_classify_non_200_response` to propagate `last_retry_after` across 429-then-200 retries.

- **Full Backend Test Suite:**
  - Command: `pytest tests/ -q`
  - Result: `418 passed, 4 skipped, 287 warnings in 107.98s`
  - New regression suite: `tests/test_quality_remediation.py` covering provider reservation lifecycle, GDELT retry scenarios, and single (`upsert_article`) vs batch (`upsert_articles`) parity.

---

## 2. Frontend Verification (`frontend/`)

| Check | Command | Result |
|---|---|---|
| Linter | `pnpm run lint` (`oxlint`) | `0 warnings and 0 errors` (41 files, 116 rules) |
| Typecheck + Build | `pnpm run build` (`tsc -b && vite build`) | `dist/` built cleanly (`2738` modules transformed, `565ms`) |
| Unit / Component Tests | `pnpm run test` (`vitest run`) | `Test Files 9 passed (9)`, `Tests 28 passed (28)` |

---

## 3. API, Documentation & Snapshot Contracts

- `python scripts/export_openapi.py --check` — `OpenAPI artifact is up to date (24 paths).`
- `python scripts/check_doc_routes.py` — `Documented routes match the OpenAPI contract (README.md: 19, docs/API.md: 25; 25 operations).`
- `python scripts/check_frontend_contract.py` — `Frontend transport types match the OpenAPI contract (27 schemas checked).`
- `deploy/demo_snapshot.db` (read-only) — `PRAGMA integrity_check` returned `('ok',)`; `articles = 2514`; `fact_check_claims = 8`.
