# NewsLens 2.0 — Security Certification

**Audit Date:** 2026-12-08

## Independently Verified Controls
- **Authentication & Fail-Closed Production Config (`backend/main.py`):**
  - Constant-time `hmac.compare_digest` check on `X-Admin-Key`.
  - Startup validation (`validate_security_configuration`) rejects invalid `APP_ENV`, `ADMIN_API_KEY` < 16 chars, `REQUIRE_ADMIN_AUTH_FOR_INGESTION=true` without key, `APP_DEBUG=true` in production, and wildcard `*` in `CORS_ORIGINS` in production.
  - Verified HTTP `401` on unauthenticated `POST /api/v1/ingestion/refresh` in live clean-room `uvicorn` run.
- **No Frontend Secret Exposure:** `Select-String` on `frontend/dist/assets/*.js` for `ADMIN_API_KEY` returned 0 matches.
- **Git History:** `git log --all --full-history --stat -- .env` returned empty (no committed `.env`).
- **SSRF & Transport (`src/ingestion/ssrf.py`, `src/ingestion/transport.py`):** Blocks private/loopback/link-local/reserved/multicast/IPv4-mapped IPv6 addresses, validates resolved DNS at connection time, enforces redirect/timeout/size caps (`tests/test_security_hardening.py`).
- **Model Artifact Integrity (`models/manifest.json`, `src/ml/predict.py`):** Enforces SHA-256 digest and estimator class verification before/on `joblib.load()` (`tests/test_model_integrity.py`).
- **SAST & Dependencies:** `bandit -r src backend scripts -ll` (0 Medium/High), `pip-audit -r requirements.txt` (0 CVEs).

**Public HTTPS / Edge Proxy Note:** Live public TLS/Caddy edge headers are **UNVERIFIED** (no public URL accessible).
