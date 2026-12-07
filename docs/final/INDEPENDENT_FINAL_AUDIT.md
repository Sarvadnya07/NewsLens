# NewsLens 2.0 — Independent Final Audit

**Audit Date:** 2026-12-08  
**Branch:** `release/newslens-2.0-remediation`  

## 1. Scope & Independent Verification
This audit independently verified source code (`src/`, `backend/`, `frontend/src/`, `scripts/`), Git history, CI workflows (`.github/workflows/ci.yml`), container definitions (`Dockerfile`, `frontend/Dockerfile`, `compose.yaml`), automated test suites, and runtime behavior.

## 2. Independent Findings Register

| Finding ID | Severity | Affected File / Area | Technical Evidence & Impact | Remediation / Status |
| :--- | :--- | :--- | :--- | :--- |
| **AUD-001** | **HIGH** *(Environmental)* | Live Public Deployment | No public frontend/backend URL or hosting account (`vercel`, Render, Railway, Docker host) is present or connected in this environment. Public HTTPS, live scheduled ingestion, and live hosting limits cannot be independently verified. | **UNVERIFIED** — Classified transparently; operator must run `smoke_test.py` against live host post-deploy. |
| **AUD-002** | **MEDIUM** | `backend/main.py`, `compose.yaml` | `SlidingWindowLimiter` is process-local in-memory, and SQLite WAL supports a single writer process. Multi-replica scaling is unsupported without PostgreSQL + Redis. | **Accepted for single-instance deployment** (`compose.yaml` runs a single `api` container). |
| **AUD-003** | **LOW** | `README.md` | Version badges list `TypeScript-5.7+`, `Vite-6.0+`, `Tailwind_CSS-3.4+` whereas `frontend/package.json` uses TypeScript `~7.0.2`, Vite `^8.3.5`, and Tailwind CSS `^4.3.3`; feature table summary lags FTS5 search details. | **Documented** in `docs/final/KNOWN_LIMITATIONS.md`. |
| **AUD-004** | **LOW** | `models/*.joblib` | Artifacts serialized with `scikit-learn==1.9.1` emit `InconsistentVersionWarning` under `scikit-learn==1.7.2`. | **Documented**; SHA-256 verification in `models/manifest.json` passes. |
| **AUD-005** | **INFORMATIONAL** | `src/`, `backend/`, `frontend/src/` | Scans for `breakpoint()`, `pdb.set_trace`, `except Exception: pass`, `console.log(`, `debugger;`, `TODO/FIXME`, and `ADMIN_API_KEY` in `frontend/dist/assets/*.js` all returned 0 matches. | **Clean.** |
