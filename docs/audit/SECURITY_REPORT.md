# NewsLens 2.0 — Security Report

**Audit Date:** 2026-12-07

---

## 1. Security Controls Verified

| Domain | Control | Implementation | Verification |
| :--- | :--- | :--- | :--- |
| **Production Fail-Closed Config** | Reject invalid `APP_ENV`, short `ADMIN_API_KEY` (< 16 chars), missing key when `REQUIRE_ADMIN_AUTH_FOR_INGESTION=true`, `APP_DEBUG=true` in production, and wildcard `*` in `CORS_ORIGINS` in production. | `backend/main.py::validate_security_configuration` | `tests/test_api_contract.py`, `tests/test_model_integrity.py` |
| **Admin Authentication** | Constant-time `hmac.compare_digest` check on `X-Admin-Key`. Development loopback bypass disabled in production or when `REQUIRE_ADMIN_AUTH_IN_DEV=true`. | `backend/main.py::verify_admin_access`, `verify_ingestion_access` | `tests/test_security_hardening.py` |
| **Frontend Secret Isolation** | `ADMIN_API_KEY` is never bundled or referenced in `frontend/dist/assets/*.js`. | `frontend/src/services/api.ts`, Vite build | `Select-String` scan on `frontend/dist/assets/*.js` (0 matches) |
| **SSRF Protection** | Blocks private/loopback/link-local/reserved/multicast/IPv4-mapped IPv6 addresses, validates resolved DNS IPs, pins connections, and enforces redirect, timeout, and response size limits. | `src/ingestion/ssrf.py`, `src/ingestion/transport.py` | `tests/test_security_hardening.py` |
| **Model Artifact Integrity** | SHA-256 digest and expected estimator class verification against `models/manifest.json` before/on `joblib.load()`, failing closed (`is_ready=False`) on mismatch or missing manifest. | `models/manifest.json`, `src/ml/predict.py` | `tests/test_model_integrity.py` |
| **HTTP Security Headers** | Sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Content-Security-Policy`, and `Strict-Transport-Security` (HTTPS/production). | `backend/main.py::request_context_middleware` | `tests/test_security_hardening.py` |
| **Static Analysis (SAST)** | Zero Medium/High findings across `src/`, `backend/`, and `scripts/`. | `bandit -r src backend scripts -ll` | Exit code 0 (0 Medium/High) |
| **Dependency Audit** | Zero known CVEs in production dependencies. | `pip-audit -r requirements.txt --progress-spinner off` | Exit code 0 (`No known vulnerabilities found`) |

---

## 2. Remaining Security Limitations

1. **Process-Local Rate Limiting:** `SlidingWindowLimiter` in `backend/main.py` is in-memory per worker process. Multi-worker deployments require an external shared store (e.g., Redis) if global rate limits across workers are required.
2. **Sklearn Serialization Format:** Model artifacts remain `joblib` pickles verified by SHA-256 against `models/manifest.json`. Only repository-controlled artifacts with matching manifest digests should be loaded.
