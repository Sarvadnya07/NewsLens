# NewsLens Ingestion Failure Taxonomy

## 1. Overview

To prevent ambiguous error states, NewsLens classifies all external provider anomalies into 17 standardized failure categories. These categories are surfaced in API responses, persisted to SQLite telemetry tables, and rendered in the frontend diagnostic drawers.

---

## 2. Standardized Failure Categories

| Code | Failure Category | Description | Typical HTTP / Exception | Remediation Action |
|:---|:---|:---|:---|:---|
| `none` | **Healthy / No Error** | Request or diagnostic cycle completed successfully. | HTTP 200 OK | Normal operation. |
| `config_error` | **Configuration Error** | Provider is disabled or misconfigured in application settings. | N/A | Check `.env` setting (e.g. `GDELT_ENABLED=true`). |
| `missing_credentials` | **Missing Credentials** | Required API key is absent from environment variables. | N/A | Populate credential in `.env` (e.g. `NEWSDATA_API_KEY`). |
| `auth_error` | **Authentication Error** | Upstream provider rejected the supplied API key or token. | HTTP 401 Unauthorized | Verify API key validity on provider dashboard. |
| `authz_error` | **Authorization Error** | Account lacks permissions or endpoint subscription tier. | HTTP 403 Forbidden | Upgrade plan or verify IP allowlisting. |
| `dns_error` | **DNS Resolution Failure** | System could not resolve provider endpoint hostname. | `socket.gaierror` | Verify host DNS configuration and internet connectivity. |
| `connection_error` | **TCP Connection Error** | TCP socket connection refused, reset, or timed out. | `ConnectionRefusedError`, `socket.timeout` | Check egress firewall and network proxy routing. |
| `tls_error` | **TLS Handshake Error** | SSL certificate verification failed or cipher mismatch. | `ssl.SSLError`, `ssl.CertificateError` | Verify CA trust bundle and system clock accuracy. |
| `timeout` | **Request Timeout** | Server failed to respond within configured read timeout window. | `requests.exceptions.Timeout` | Increase timeout setting (e.g. `GDELT_REQUEST_TIMEOUT=25.0`). |
| `rate_limited` | **Rate Limited** | Upstream provider rejected request due to request volume. | HTTP 429 Too Many Requests | Respect circuit cooldown; increase `min_interval_seconds`. |
| `provider_unavailable` | **Provider Unavailable** | Upstream provider returned 5xx server error. | HTTP 500, 502, 503, 504 | Upstream outage; circuit breaker will retry after cooldown. |
| `http_error` | **HTTP Protocol Error** | Unexpected HTTP response code or protocol violation. | HTTP 400, 404, 405, etc. | Verify endpoint path and query parameter formatting. |
| `invalid_response` | **Corrupt Response** | Response body is not valid JSON or XML (e.g. HTML error page). | `json.JSONDecodeError` | Verify endpoint URL and upstream service status. |
| `schema_error` | **Schema Mismatch** | Response body does not match expected structure or fields. | Missing `articles` / `results` | Check if provider API version or contract has changed. |
| `normalization_error` | **Normalization Failure** | Mandatory article fields could not be extracted or transformed. | Missing `url` / `title` | Update adapter field extraction logic. |
| `persistence_error` | **Persistence Failure** | Database write failed during article insertion or deduplication. | `sqlite3.Error` | Check SQLite disk space, write permissions, and locks. |
| `budget_exhausted` | **Budget Exhausted** | Internal NewsLens request budget cap reached for this provider. | Internal Governor Gate | Wait for daily window reset or increase budget limit. |
| `unknown` | **Unknown Failure** | Unclassified exception caught during execution. | Uncaught Exception | Inspect server application logs. |

---

## 3. Circuit Breaker State Transition Rules

1. **Closed (Normal)**: All requests permitted. Each consecutive failure increments counter.
2. **Open (Tripped)**: When failures reach `failure_threshold` (default 2) or upon receiving `HTTP 429`, circuit trips open for `cooldown_seconds` (default 30s). All requests rejected locally with `STATUS_RATE_LIMITED`.
3. **Half-Open (Testing)**: When cooldown expires, exactly one probe request is permitted. Success resets to Closed; failure returns to Open with doubled cooldown.
