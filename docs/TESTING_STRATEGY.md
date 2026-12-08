# NewsLens India — Testing Strategy & Quality Architecture

## 1. Executive Summary

NewsLens India employs an evidence-first, multi-tier testing strategy designed to verify functionality across backend data ingestion, machine learning inference, persistent SQLite storage, OpenAPI network contracts, and a responsive React frontend.

The testing architecture guarantees:
- **Hermetic Isolation**: Tests run against isolated in-memory or ephemeral databases without mutating shared development stores (`data/newslens.db`).
- **Zero Network Flake**: All external provider communications (GDELT 2.0, NewsData.io, RSS wire feeds) use deterministic mocks or recorded responses.
- **Contract Enforcement**: Every backend API modification is automatically validated against committed OpenAPI specifications and frontend TypeScript transport interfaces.
- **Cross-Layer Invariants**: Mathematical invariants (canonicalization idempotency, ID collision resistance, sliding-window non-negativity) are rigorously tested.

---

## 2. Test Layer Pyramid

```
                  ┌───────────────────────────────┐
                  │    Playwright E2E Tests       │
                  │ (8 User Journeys + 7 Viewports)
                  ├───────────────────────────────┤
                  │     Contract & Consistency    │
                  │ (OpenAPI Drift, Schema Parity)│
                  ├───────────────────────────────┤
                  │     Integration & Workflows   │
                  │ (DB WAL, Provider Pipelines)  │
                  ├───────────────────────────────┤
                  │       Unit & Invariants       │
                  │ (Normalization, ML, Limiter)  │
                  └───────────────────────────────┘
```

### Layer 1: Unit & Invariant Testing (Pytest & Vitest)
- **Scope**: Core algorithms, text tokenization, TF-IDF vectorization, Logistic Regression threshold evaluation, URL canonicalization, and atomic utilities.
- **Execution**: Fast in-process execution (< 10 seconds total).
- **Key Test Files**:
  - `tests/test_invariants.py`: Mathematical idempotency, sanitization, and quota non-negativity.
  - `tests/test_observability.py`: SLI percentile precision, failure taxonomy, and thread safety.
  - `frontend/src/utils/security.test.ts`: URL sanitization, XSS defense, and protocol validation.

### Layer 2: Integration & Datastore Testing (Pytest)
- **Scope**: SQLite WAL concurrency, transactional rollbacks, index optimization (`idx_articles_url`, `idx_articles_effective_date`), provider pacing, circuit breaking, and online backup/restore cycles.
- **Key Test Files**:
  - `tests/test_database_performance.py`: EXPLAIN QUERY PLAN verification, WAL read-write concurrency, transactional safety.
  - `tests/test_backend_hardening.py`: Fail-closed security policies, administrative authentication, rate limits.
  - `tests/test_newsdata_ingestion.py`: NewsData.io credit accounting and failure recovery.

### Layer 3: Contract & Consistency Testing (Python Scripts & Pytest)
- **Scope**: Cross-layer transport validation, drift detection, documentation synchronization.
- **Tools**:
  - `scripts/export_openapi.py --check`: Validates committed `docs/openapi.json` against FastAPI runtime schema.
  - `scripts/check_frontend_contract.py`: Verifies all 27 transport types in `frontend/src/types/api.ts`.
  - `scripts/check_doc_routes.py`: Verifies route tables in `README.md` and `docs/API.md`.
  - `tests/test_cross_layer_consistency.py`: Traces article lifecycle from ingestion to API serialization and OSINT dossier export.

### Layer 4: End-to-End Browser & Responsive Testing (Playwright)
- **Scope**: Full real-browser evaluation of user workflows in Chromium, desktop and mobile responsive viewports.
- **Key Test Files**:
  - `frontend/e2e/journeys.spec.ts`: 8 critical investigative user journeys.
  - `frontend/e2e/responsive.spec.ts`: 7 device viewports verifying zero horizontal overflow.

---

## 3. Deterministic Fixture Architecture

To eliminate flaky tests and test pollution:
1. **Isolated Database Fixture (`isolated_db` / `isolated_test_db`)**:
   - Every database test generates a fresh, temporary SQLite database via `tmp_path`.
   - Runs migrations 001–005 cleanly.
   - Enforces foreign keys (`PRAGMA foreign_keys = ON`) and WAL journal mode.
2. **Mock Ingestion Providers**:
   - `GdeltClient` and `NewsDataClient` accept mock HTTP transport adapters (e.g. `requests_mock`).
   - Mock payloads verify pagination boundaries, error handling (401, 429, 500, 503), and circuit breaker triggers.
3. **Playwright Mock Handlers (`frontend/e2e/fixtures.ts`)**:
   - Fully typed mock API endpoints simulate healthy feeds, graph topologies, and network errors.
   - Eliminates dependence on live backend execution during UI regression sweeps.

---

## 4. Execution Commands

| Target | Command | Duration |
| :--- | :--- | :--- |
| Backend Full Suite | `python -m pytest tests/ -q` | ~110s (345+ tests) |
| Backend Fast Quality Suite | `python -m pytest tests/test_database_performance.py tests/test_cross_layer_consistency.py tests/test_invariants.py tests/test_observability.py -q` | ~5s (25 tests) |
| Frontend Vitest | `cd frontend && pnpm test` | ~3.5s (28 tests) |
| Frontend Oxlint | `cd frontend && npx oxlint` | ~50ms (0 errors) |
| Playwright E2E Suite | `cd frontend && pnpm exec playwright test --project=chromium` | ~7.7s (15 tests) |
| Performance Benchmark | `python scripts/benchmark_performance.py --iterations 30` | ~15s |
| Contract Parity | `python scripts/export_openapi.py --check && python scripts/check_frontend_contract.py && python scripts/check_doc_routes.py` | ~4s |
