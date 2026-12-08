# NewsLens Continuous Integration (CI) Quality Gates

## 1. Overview & Quality Gate Philosophy

NewsLens maintains a strict "Zero Regression" policy across code quality, contract parity, test coverage, and security postures. Every pull request and push to `main` must pass through a 7-stage quality gate pipeline enforced by GitHub Actions (`.github/workflows/ci.yml`).

A failure at any stage immediately aborts subsequent steps.

---

## 2. CI Pipeline Stages

```mermaid
flowchart LR
    S1[Stage 1: Lint & Format] --> S2[Stage 2: Typecheck]
    S2 --> S3[Stage 3: Contract Parity]
    S3 --> S4[Stage 4: Backend Pytest]
    S4 --> S5[Stage 5: Frontend Vitest]
    S5 --> S6[Stage 6: Frontend Build]
    S6 --> S7[Stage 7: Playwright E2E]
```

### Stage 1: Static Code Analysis & Linting
- **Backend:** `flake8` and custom lint rules enforce PEP 8 style, unused imports, and defensive syntax.
- **Frontend:** `npx oxlint` audits TypeScript/React files at ultra-fast speeds for structural errors, missing keys, and hook dependency issues.
- **Gate Threshold:** Zero errors, zero warnings.

### Stage 2: Type Safety Verification
- **Backend:** `mypy` or Pydantic runtime schema validation ensures type integrity across services.
- **Frontend:** `pnpm run check` (`tsc -b`) performs strict TypeScript compilation without emitting JS.
- **Gate Threshold:** Zero type errors.

### Stage 3: Schema & API Contract Parity
Verifies that the backend API, OpenAPI schema, and frontend TypeScript transport interfaces are 100% synchronized:
1. `python scripts/export_openapi.py --check`: Validates that `docs/openapi.json` exactly matches the running FastAPI route registry (22 paths).
2. `python scripts/check_frontend_contract.py`: Audits `frontend/src/types/api.ts` against OpenAPI schemas (27 schemas verified).
3. `python scripts/check_doc_routes.py`: Verifies that documentation references valid API operations (23 operations).
- **Gate Threshold:** All 3 scripts must exit with code `0`.

### Stage 4: Backend Unit & Integration Tests
- **Runner:** `pytest -q`
- **Scope:** 345+ tests covering database migrations, multi-provider ingestion, linguistic screening, claim retrieval, SSRF prevention, invariant safety, and observability metrics.
- **Gate Threshold:** 100% pass rate.

### Stage 5: Frontend Unit & Component Tests
- **Runner:** `vitest run`
- **Scope:** 28 tests across 9 test suites verifying component rendering, utility functions, modal state, and search hooks.
- **Gate Threshold:** 100% pass rate.

### Stage 6: Frontend Production Build
- **Runner:** `pnpm run build` (`vite build`)
- **Scope:** Production bundling, tree-shaking, CSS generation, and asset chunking.
- **Gate Threshold:** Clean build exit code `0` with zero chunk size violations.

### Stage 7: End-to-End (E2E) Browser Validation
- **Runner:** `pnpm exec playwright test --project=chromium`
- **Scope:** 15 E2E browser tests covering 8 critical user journeys and 7 responsive screen viewports with zero horizontal scroll overflow.
- **Gate Threshold:** 100% pass rate.

---

## 3. Local Pre-Commit Quality Verification

Developers can run the full local validation sweep using the following command sequence:

```bash
# 1. Backend Verification
python -m pytest tests/test_observability.py tests/test_cross_layer_consistency.py tests/test_invariants.py tests/test_database_performance.py -q
python scripts/export_openapi.py --check
python scripts/check_frontend_contract.py
python scripts/check_doc_routes.py

# 2. Frontend Verification
cd frontend
npx oxlint
pnpm run check
pnpm test
pnpm run build
pnpm exec playwright test --project=chromium
```
