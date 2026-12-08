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
- **Cause**: More than one request arrived within 5.0 seconds, tripping GDELT's server rate limiter and engaging NewsLens's local circuit breaker.
- **Action**:
  1. Do not spam requests. Wait for the cooldown timer on the card to expire (default 30 seconds).
  2. Verify that `GDELT_MIN_INTERVAL_SECONDS=6.0` is active in `.env`.
  3. If persistent, check if another process or instance is querying GDELT from the same public IP address.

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

### Incident 3: NewsData.io Reporting "Missing Credentials"
- **Symptom**: Badge displays `Needs API Key`.
- **Action**:
  1. Add valid API key to `.env`:
     ```bash
     NEWSDATA_API_KEY=pub_xxxxxxxxxxxx
     NEWSDATA_ENABLED=true
     ```
  2. Restart backend server.
  3. Click **"Probe"** on the NewsData card to verify authentication without credit consumption.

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
