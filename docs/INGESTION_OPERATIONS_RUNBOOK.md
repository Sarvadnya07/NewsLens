# NewsLens Ingestion Operations & SRE Runbook

## 1. Routine Ingestion Operations

### 1.1 Triggering a Full Sync
To perform a complete routine synchronization across all enabled and configured providers (RSS, GDELT, NewsData.io):
```bash
read -rsp "NewsLens admin key: " NEWSLENS_ADMIN_API_KEY; export NEWSLENS_ADMIN_API_KEY; echo
curl -X POST http://localhost:8000/api/v1/ingestion/refresh \
  -H "X-Admin-Key: ${NEWSLENS_ADMIN_API_KEY}"
unset NEWSLENS_ADMIN_API_KEY
```
Or use the **"Sync Now"** button on the `IntegrationsPage` UI.

### 1.2 Inspecting Provider Health
Access `GET /api/v1/integrations` or visit the **API Integration Manager** in the web application (`http://localhost:5173/integrations`).

---

## 2. Diagnosing Provider Incidents

### Incident 1: GDELT Reporting "Rate Limited (429)"
- **Symptom**: GDELT status badge displays orange `Rate Limited` with active cooldown timer.
- **Cause**: Upstream GDELT edge enforced a 429 (or plain-text rate-limit response) due to tight pacing or shared egress IP traffic on cloud hosting (e.g., Render Free).
- **Action**:
  1. Do not spam requests or diagnostics. Wait for the progressive cooldown timer (`60s` initial, doubling up to `1800s` with jitter) to expire before retrying.
  2. Verify that `GDELT_MIN_INTERVAL_SECONDS=15.0` is active in `.env` / server environment.
  3. If persistent on shared-IP hosting, allow the 30-minute backoff window to clear shared-IP pressure; note that SQLite `RateGate` coordinates only processes sharing the same SQLite database file.

### Incident 2: GDELT Reporting "Request Timeout"
- **Symptom**: GDELT requests fail with `Read timed out`.
- **Cause**: GDELT's TLS handshake and stream generation exceeded client timeout window.
- **Action**:
  1. Run diagnostic probe:
     ```bash
     read -rsp "NewsLens admin key: " NEWSLENS_ADMIN_API_KEY; export NEWSLENS_ADMIN_API_KEY; echo
     curl -X POST http://localhost:8000/api/v1/integrations/gdelt_doc_api/diagnose \
       -H "X-Admin-Key: ${NEWSLENS_ADMIN_API_KEY}"
     unset NEWSLENS_ADMIN_API_KEY
     ```
  2. Check stage 4 (`tcp_tls_connection`) latency. If latency exceeds 10s, ensure `GDELT_REQUEST_TIMEOUT=25.0` is configured in `.env`.

### Incident 3: NewsData.io Reporting "Missing Credentials" (`not_configured`)
- **Symptom**: Badge displays `Needs API Key` / `Not Configured`.
- **Action**:
  1. Add valid API key to backend `.env` (local) or Render Dashboard -> Backend Service -> Environment (production; never put `NEWSDATA_API_KEY` in frontend `VITE_*` variables):
     ```bash
     NEWSDATA_API_KEY=pub_xxxxxxxxxxxx
     NEWSDATA_ENABLED=true
     ```
  2. Restart/redeploy the backend server.
  3. Use **Reachability Diagnostic** for a 0-credit network/TLS check, or **Ingestion Test** to perform a 1-credit authenticated verification (`NewsDataClient.probe_credentials()`).

### Incident 4: NewsData.io Reporting "Auth Failed"
- **Symptom**: HTTP 401 error returned from NewsData.io.
- **Action**:
  1. Log into your NewsData.io console and verify that the API key is active.
  2. Verify that your daily free credit allowance has not expired.
  3. Update `NEWSDATA_API_KEY` in `.env` and restart.

---

## 3. SQLite Database Maintenance

### 3.1 Resetting Circuit Breaker State Manually
If an operator needs to manually clear circuit cooldowns across all providers:
```sql
UPDATE provider_runtime_state 
SET circuit_state = 'closed', 
    consecutive_failures = 0, 
    circuit_until = NULL, 
    last_outcome = NULL;
```

### 3.2 Cleaning Up Stale Ingestion Runs
```sql
UPDATE ingestion_runs 
SET status = 'interrupted' 
WHERE status IN ('running', 'abandoned');
```
