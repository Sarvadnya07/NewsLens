# NewsLens India — Secrets Management & Credential Governance

**Classification:** Operational Security & Key Governance Standard  
**Compliance Target:** OWASP Top 10 A07:2021 Identification & Authentication Failures  

---

## 1. Secrets Inventory & Hierarchy

NewsLens India relies on administrative credentials and external provider tokens. Secrets are strictly managed through environment variables and server-side configuration.

| Environment Variable | Secret Scope | Sensitivity | Purpose / Usage |
| :--- | :--- | :--- | :--- |
| `ADMIN_API_KEY` | Platform Admin | Critical | Authorizes privileged endpoints (`/refresh`, `/test`). Minimum 16 characters required in production. |
| `NEWSDATA_API_KEY` | Provider API | High | Authenticates requests to NewsData.io news ingestion API. Transmitted exclusively in `X-ACCESS-KEY` header. |
| `GUARDIAN_API_KEY` | Provider API | Medium | Authenticates requests to The Guardian Content API. Transmitted via query or headers. |
| `CURRENTS_API_KEY` | Provider API | Medium | Authenticates requests to Currents API. |
| `BRAVE_API_KEY` | Search API | Medium | Authenticates fact-checking search queries via Brave Search API. |

---

## 2. Core Security Invariants

1. **Zero Hardcoded Secrets:**
   - No secret, token, or password may ever be committed to the Git repository.
   - Default values for secret variables in `src/config.py` are strictly `None`.
   - `.env` is listed in `.gitignore` and must never be checked into version control.

2. **Automated Telemetry Redaction (`redact_secret`):**
   - When API keys are surfaced in provider health status endpoints or diagnostics, they are masked:
     ```python
     # Example: "abc123456789xyz" -> "abc...xyz"
     # Short keys (<= 6 chars) -> "***"
     # Missing keys -> "[Not Configured]"
     ```
   - Unmasked keys are never returned in JSON API responses.

3. **Log Sanitization (`sanitize_text` & `sanitize_url`):**
   - Outbound HTTP URLs logged by transport strip query parameters (`sanitize_url`).
   - Log sanitizers automatically redact `key=...`, `apiKey=...`, `token=...`, and `Authorization: Bearer ...` patterns before emission.

4. **Client-Side Isolation:**
   - Secrets are restricted to the Python backend process.
   - Vite frontend build bundles contain zero secret keys (only public API endpoint routes).

---

## 3. Startup Configuration Validation

When the application boots via `create_app()`, `validate_security_configuration()` enforces the following validation checks:
* **Environment Validation:** `APP_ENV` must be one of `development`, `test`, `staging`, `production`.
* **Credential Length:** In `production`, `ADMIN_API_KEY` must be at least 16 characters. Refuses to start if a weak key is supplied.
* **Privileged Ingestion Fail-Closed:** If `REQUIRE_ADMIN_AUTH_FOR_INGESTION=true` is enabled, `ADMIN_API_KEY` must be set.

---

## 4. Key Rotation Procedure

To rotate an administrative or provider API key with zero downtime:

1. **Staged Dual Verification (Admin Keys):**
   - Update `ADMIN_API_KEY` in the environment configuration (`.env` or container orchestrator secret store).
   - In containerized deployments, perform a rolling update of backend replicas.
   - Update client investigation desks or monitoring scripts with the new key.
2. **Provider Key Rotation (NewsData / Guardian):**
   - Generate a new API key in the provider's developer portal.
   - Update the respective environment variable (`NEWSDATA_API_KEY="new_key"`).
   - Reload or restart the application process.
   - Verify connection health via `POST /api/v1/integrations/{id}/test`.
   - Revoke the superseded key in the provider portal.
