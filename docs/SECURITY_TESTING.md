# NewsLens India — Security Testing & Verification Guide

**Classification:** Quality Assurance & Automated Security Verification Standard  
**Test Suite:** `tests/test_security_hardening.py`  
**Tooling:** Pytest, Ruff, Oxlint, Vitest, Pip-Audit  

---

## 1. Automated Security Test Suite (`tests/test_security_hardening.py`)

The automated security regression test suite contains 50 rigorous tests covering the entire attack surface of NewsLens:

| Test Group | Test Cases | Target Subsystem | Verification Goal |
| :--- | :--- | :--- | :--- |
| **SSRF Scheme & URL** | 8 tests | `src/ingestion/ssrf.py` | Prohibits non-HTTP schemes (`file:`, `gopher:`, `ftp:`, `data:`, `javascript:`) and malformed URLs. |
| **Userinfo Credentials**| 4 tests | `src/ingestion/ssrf.py` | Rejects embedded authority credentials (`user:pass@host`). |
| **IP Literal Classification** | 18 tests | `src/ingestion/ssrf.py` | Rejects private (RFC 1918), loopback (`127.0.0.1`), link-local, cloud metadata (`169.254.169.254`), and IPv6 ULA. |
| **Blocked Hostnames** | 6 tests | `src/ingestion/ssrf.py` | Blocks `localhost`, `0.0.0.0`, `metadata.google.internal`, `*.localhost`. |
| **DNS Rebinding** | 1 test | `src/ingestion/ssrf.py` | Validates that domains resolving via DNS to internal IPs are rejected. |
| **XML Entity Defenses**| 1 test | `src/ingestion/rss.py` | Verifies `defusedxml` blocks XXE and Billion Laughs entity expansion. |
| **Bounded Responses** | 2 tests | `src/ingestion/transport.py` | Enforces byte ceilings on JSON APIs (12 MB) and RSS feeds (5 MB). |
| **Admin Authentication**| 4 tests | `backend/main.py` | Tests fail-closed behavior in production: 503 on unconfigured key, 401 on invalid key, 200 on valid key. |
| **Rate Limiting** | 1 test | `backend/main.py` | Verifies `SlidingWindowLimiter` trips HTTP 429 when budget is exceeded. |
| **Secret Sanitization** | 2 tests | `src/config.py` | Verifies `redact_secret` masks keys and `sanitize_text` strips tokens and query params from logs. |
| **HTTP Security Headers**| 1 test | `backend/main.py` | Asserts presence of CSP, HSTS, X-Content-Type-Options, X-Frame-Options, Referrer-Policy on API responses. |
| **Frontend URL Sanitizer**| 4 tests | `frontend/src/utils/security.ts`| Validates rejection of `javascript:`, `data:` URLs in article links. |

---

## 2. Running Security Verification Checks

### A. Run Security Regression Test Suite
```bash
python -m pytest tests/test_security_hardening.py -v
```
*Expected Result:* 50 passed in < 10 seconds.

### B. Run Full Test Suite
```bash
python -m pytest tests/ -q
```
*Expected Result:* All tests pass without regression.

### C. Static Security & Code Quality Linting (Python)
```bash
python -m ruff check src/ backend/ tests/
```
*Expected Result:* `All checks passed!` (0 errors).

### D. Dependency Vulnerability Audit (Backend)
```bash
python -m pip_audit -r requirements.txt
```
*Expected Result:* `No known vulnerabilities found`.

### E. Frontend Security & Type Verification
```bash
cd frontend
pnpm test
pnpm lint
pnpm build
```
*Expected Result:*
- Vitest: 9 test files passed (28 tests passed).
- Oxlint: 0 warnings and 0 errors.
- TypeScript (`tsc -b`): 0 compile errors.
- Vite build: production client bundle compiled successfully.

### F. SQLite Persistence Integrity Audit
```bash
python -c "import sqlite3; c=sqlite3.connect('data/newslens.db'); print(c.execute('PRAGMA integrity_check;').fetchall()); print(c.execute('PRAGMA foreign_key_check;').fetchall())"
```
*Expected Result:* `[('ok',)]` and `[]`.
