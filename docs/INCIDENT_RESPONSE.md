# NewsLens India — Incident Response Runbook

**Classification:** Site Reliability & Operational Security Runbook  
**Trigger Context:** Security Breaches, Upstream Disruption, Data Corruption, Rate Limit Storms  

---

## 1. Incident Severity Levels

| Severity | Definition | Examples | Response Target |
| :--- | :--- | :--- | :--- |
| **SEV-1 (Critical)** | Active security compromise, secret leakage, persistent database corruption, total system outage. | Exposed `ADMIN_API_KEY`, corrupted SQLite database, remote code execution vulnerability. | Immediate (< 1 hour) |
| **SEV-2 (Major)** | Core provider failure, upstream rate-limit cascade, widespread SSRF probe alerts. | GDELT or NewsData permanent 429 lockout, circuit breaker permanently open across providers. | < 4 hours |
| **SEV-3 (Moderate)** | Single provider transient disruption, non-critical parsing failures. | One RSS feed unreachable, minor schema changes in single publisher XML. | < 24 hours |
| **SEV-4 (Minor)** | Minor telemetry reporting discrepancies, documentation gaps. | Outdated documentation URL in integrations table. | Next release cycle |

---

## 2. Emergency Operational Procedures

### Runbook A: Exposed Administrative or Integration Secret
**Symptom:** API key accidentally logged, committed, or detected in public git history.
1. **Immediate Revocation:**
   - For `ADMIN_API_KEY`: Generate a new 32-character random key:
     ```bash
     python -c "import secrets; print(secrets.token_hex(32))"
     ```
   - Update `ADMIN_API_KEY` in server environment file (`.env`) or secret manager.
   - Restart Uvicorn / backend service immediately.
2. **Upstream Token Rotation:**
   - Log into NewsData.io or provider developer console and revoke compromised token.
   - Insert newly minted token into environment variables.
3. **Audit History:**
   - Inspect access logs for unauthorized calls to `/refresh` or `/test` matching the compromised key:
     ```bash
     grep "X-Admin-Key" logs/newslens.log
     ```

---

### Runbook B: Upstream Rate-Limit Storm (HTTP 429 Lockout)
**Symptom:** Upstream provider (e.g. GDELT or NewsData) continuously returns HTTP 429. Provider circuit trips open.
1. **Verify Circuit State:**
   - Check provider health via `GET /api/v1/ingestion/status` or `GET /api/v1/integrations/summary`.
   - Inspect `circuit_state` ("open") and `cooldown_remaining_seconds`.
2. **Prevent Thundering Herd:**
   - Durable circuit breakers in `src/ingestion/gdelt.py` and `src/ingestion/newsdata.py` automatically block outgoing network calls and return cached or empty responses until cooldown expires.
   - Do NOT repeatedly trigger `/refresh`. The `RefreshCoordinator` will reject concurrent invocations with HTTP 409 Conflict.
3. **Manual Circuit Reset (If Legitimate Cooldown Elapsed):**
   - In Python shell:
     ```python
     from src.ingestion.gdelt import GdeltClient

     GdeltClient.reset_circuit()
     ```

---

### Runbook C: Database Corruption or Lockout
**Symptom:** `sqlite3.DatabaseError: database disk image is malformed` or persistent database locking.
1. **Integrity Audit:**
   ```bash
   python -c "import sqlite3; c=sqlite3.connect('data/newslens.db'); print(c.execute('PRAGMA integrity_check;').fetchall())"
   ```
2. **Restore from Clean Backup:**
   - Stop backend process.
   - Backup corrupted file:
     ```bash
     mv data/newslens.db data/newslens.db.corrupt.$(date +%s)
     ```
   - Restore latest verified backup or regenerate schema:
     ```bash
     python -c "from src.storage.database import DatabaseManager; db = DatabaseManager('data/newslens.db')"
     ```
   - Restart service and trigger a clean RSS refresh to populate active news articles.

---

### Runbook D: SSRF Probe Alert
**Symptom:** `SSRFSecurityError` logged with target IP in private, loopback, or cloud metadata ranges (`169.254.169.254`).
1. **Identify Source URL:**
   - Locate the offending feed URL or redirect source in application error logs.
2. **Disable Offending Feed:**
   - If a monitored publisher feed has been compromised or hijacked to redirect to internal endpoints, set `enabled = False` in `src/ingestion/registry.py` or database provider table.
3. **Confirm Network Isolation:**
   - Verify that outbound egress rules in hosting firewall / security group prevent direct traffic to internal cloud VPC metadata from application containers.
