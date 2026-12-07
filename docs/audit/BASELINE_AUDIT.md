# NewsLens 2.0 — Baseline Audit

**Audit Date:** 2026-12-07  
**Branch:** `release/newslens-2.0-remediation`  
**Baseline HEAD:** `8d58921` (`feat: update favicon and logo components`)

---

## 1. Repository State & Baseline Verification

Before applying NewsLens 2.0 remediation changes, the repository was inspected across backend (`backend/`, `src/`), frontend (`frontend/`), storage (`data/`, `models/`), tests (`tests/`, `frontend/src/tests/`, `frontend/e2e/`), and CI/deployment manifests (`.github/workflows/ci.yml`, `Dockerfile`, `compose.yaml`, `Caddyfile`).

### Baseline Checks Observed
- **Backend Lint & Format (`ruff check .`, `ruff format --check .`):** Passed (219 Python files formatted).
- **Backend Typecheck (`mypy backend src`):** Passed (0 issues in 61 source files).
- **Backend SAST (`bandit -r src backend scripts -ll`):** Passed (0 Medium/High issues).
- **Backend Test Suite (`pytest tests/ -q`):** 407 passed, 4 skipped (live network tests gated by `GDELT_LIVE_TESTS=0` / `NEWSDATA_LIVE_TESTS=0`), 0 failed.
- **API & Contract Checks:** `export_openapi.py --check` (24 paths), `check_doc_routes.py` (25 operations), `check_frontend_contract.py` (27 schemas) all passed.
- **Frontend Lint (`oxlint`), Build (`tsc -b && vite build`), Unit (`vitest run`), E2E (`playwright test`):** Passed (0 warnings, 28 Vitest tests passed, 30 Playwright tests passed).

---

## 2. Subsystems Audited

| Subsystem | Location | Baseline Assessment |
| :--- | :--- | :--- |
| **Configuration & Secrets** | `src/config.py`, `backend/config.py`, `.env.example`, `.env.production.example` | Supports `*_FILE` secret loading and regex-based secret redaction (`redact_secret`, `sanitize_text`). Production startup validation in `backend/main.py` checks `APP_ENV`, `ADMIN_API_KEY` length, and `REQUIRE_ADMIN_AUTH_FOR_INGESTION`, but did not explicitly reject `APP_DEBUG=true` or wildcard `*` CORS origins in production. |
| **API Auth & Rate Limiting** | `backend/main.py`, `backend/api/routes/ingestion.py`, `backend/api/routes/integrations.py` | Constant-time `hmac.compare_digest` check on `X-Admin-Key`. In-memory `SlidingWindowLimiter` per process (documented as process-local). |
| **SSRF & Transport** | `src/ingestion/ssrf.py`, `src/ingestion/transport.py` | Validates resolved IPs against private/loopback/link-local/reserved/IPv4-mapped IPv6 ranges, pins connections, and enforces redirect/timeout/size limits. |
| **Database & Search** | `src/storage/database.py`, `src/storage/migrations.py`, `src/search/` | SQLite with WAL mode, 6 versioned migrations, FTS5 virtual tables (`articles_fts`, `fact_check_claims_fts`) with 6 sync triggers, Boolean query parser, and relational fallback. |
| **Deduplication & Clustering** | `src/processing/deduplication.py` | Uses TF-IDF (1,2-gram) cosine similarity, but `find_related_and_duplicates()` used a greedy order-dependent loop (`for i ... for j`), causing cluster assignments to vary with input article order. |
| **ML Screening** | `src/ml/predict.py`, `models/` | Loads `tfidf_vectorizer.joblib` and `classifier.joblib` trained on LIAR benchmark with honest uncertainty/domain-shift advisories, but lacked SHA-256 checksum verification (`models/manifest.json`) before deserialization. |
| **Reproducible Build** | `requirements.txt`, `requirements-lock.txt`, `frontend/pnpm-lock.yaml` | `pnpm-lock.yaml` and `requirements-lock.txt` exist, but `.python-version` and `.nvmrc` were missing from repository root. |
| **Audit Documentation** | `docs/audits/` vs `docs/audit/` | Historical phase reports existed under `docs/audits/`, while the standardized `docs/audit/` deliverable directory was absent. |
