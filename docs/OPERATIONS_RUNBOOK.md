# NewsLens Operations & Incident Runbook

## 1. Routine Operational Commands

### Checking Service Health & Status
```bash
# Docker Compose status:
docker compose ps

# Detailed container resource usage:
docker stats --no-stream

# View API logs with live follow:
docker compose logs -f api

# View Reverse Proxy / Caddy access logs:
docker compose logs -f web
```

### Probing API Health Directly
```bash
# Micro-liveness probe:
curl -i http://localhost/api/v1/health

# Micro-readiness probe:
curl -i http://localhost/api/v1/health/ready

# Provider ingestion status:
curl -i http://localhost/api/v1/ingestion/telemetry
```

---

## 2. Common Incident Response Scenarios

### Scenario A: HTTP 503 "Service Unavailable" on `/api/v1/health/ready`
- **Symptom:** Readiness probe returns 503; frontend displays offline recovery banner.
- **Root Cause:** Database file missing, locked, or failing SQLite ping.
- **Triage Steps:**
  1. Inspect API logs: `docker compose logs api --tail 50`.
  2. Check disk space on host: `df -h`.
  3. Verify POSIX permissions on `/app/data/newslens.db` (must be owned by UID 10001).
  4. Test database integrity manually:
     ```bash
     python -c "import sqlite3; conn = sqlite3.connect('data/newslens.db'); print(conn.execute('PRAGMA integrity_check').fetchall())"
     ```

### Scenario B: Provider Quota Exhaustion (NewsData.io 429)
- **Symptom:** Ingestion telemetry reports `RATE_LIMITED` on NewsData.io.
- **Behavior:** The internal circuit breaker pauses polling for NewsData.io until the quota window resets.
- **Remediation:**
  1. Do NOT spam manual refresh.
  2. NewsLens continues operating normally using cached articles, RSS feeds, and GDELT.
  3. If urgent, update `NEWSDATA_API_KEY` in `.env` and restart `api`.

### Scenario C: GDELT Circuit Breaker Tripped (`OPEN`)
- **Symptom:** Ingestion telemetry indicates GDELT circuit is open with a cooldown timer.
- **Cause:** Upstream `api.gdeltproject.org` returned 2 consecutive timeouts or 5xx errors.
- **Behavior:** Automatic exponential backoff applies ($60\text{s} \to 120\text{s} \to 300\text{s}$). The circuit resets automatically once the upstream stabilizes.

### Scenario D: Database File Lock Contention (`sqlite3.OperationalError: database is locked`)
- **Symptom:** Ingestion logs report lock contention.
- **Triage Steps:**
  1. Verify only ONE instance of `api` is running: `docker compose ps api`.
  2. Execute a passive WAL checkpoint:
     ```bash
     python scripts/wal_checkpoint.py --mode PASSIVE
     ```
  3. Confirm `PRAGMA busy_timeout=5000` is active in `src/storage/database.py`.
