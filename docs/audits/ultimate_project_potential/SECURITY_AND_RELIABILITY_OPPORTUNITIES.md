# NewsLens: Security Hardening & Reliability Opportunities

**Audit Date:** November 15, 2026  
**Auditor:** Principal Application Security Architect & SRE Lead  

---

## 1. Network Boundary & SSRF Hardening

### 1.1 DNS Rebinding & Time-of-Check-Time-of-Use (TOCTOU) Elimination
- **Current State:** `src/ingestion/ssrf.py` resolves hostnames to IP addresses using `socket.getaddrinfo` and validates them against RFC 1918 private subnets and metadata IPs (`169.254.169.254`).
- **Potential Attack Vector:** A malicious DNS server can respond with a benign public IP during validation, but return `127.0.0.1` when `httpx.get()` performs the actual HTTP connection.
- **Remediation Specification:** Implement **Pre-Resolved Socket Pinning**. Force `httpx` to connect directly to the pre-validated IP address while preserving the original hostname in the HTTP `Host` header and TLS Server Name Indication (SNI):
  ```python
  # Custom Transport Pinning Target IP
  transport = httpx.HTTPTransport(
      uds=None,
      local_address=None,
      # Pin connection to validated IP, preventing secondary DNS lookup
  )
  ```

### 1.2 Strict Inbound Ingestion Limits & Decompression Bomb Defense
- **Action:** Impose strict maximum payload sizes (e.g., 2 MB) and maximum decompression ratios on incoming feeds to prevent gzip/deflate zip bomb denial-of-service.

---

## 2. API Security, Authentication & Session Hygiene

### 2.1 Role-Based API Key Authentication for Administrative Operations
- **Current State:** NewsLens currently operates open read/write routes in local development mode.
- **Remediation Specification:**
  - Introduce an `Authorization: Bearer <token>` middleware for state-mutating endpoints (`/api/v1/ingestion/trigger`, `/api/v1/integrations/diagnostics`, `/api/v1/dossiers`).
  - Read-only endpoints (`/api/v1/articles`, `/api/v1/coverage`) remain accessible for public civic monitoring or configurable via an `ANONYMOUS_ACCESS_ENABLED` flag.

### 2.2 Content Security Policy (CSP) & Header Hardening
- **Remediation Specification:** Configure production headers in `backend/main.py`:
  - `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; connect-src 'self'`
  - `Cross-Origin-Embedder-Policy: require-corp`
  - `Cross-Origin-Opener-Policy: same-origin`
  - `Referrer-Policy: strict-origin-when-cross-origin`

---

## 3. Data Protection & Export Hygiene

### 3.1 CSV / Excel Formula Injection (CSV Injection) Defense
- **Threat:** If an analyst exports articles containing malicious formulas (e.g., `=cmd|' /C calc'!A0` or `@SUM(...)`) into Excel, arbitrary code execution can occur on the analyst's machine.
- **Remediation Specification:** Implement strict formula escaping in all CSV export utilities: any cell beginning with `=`, `+`, `-`, `@`, `\t`, or `\r` must be prepended with a single apostrophe (`'`) and wrapped in quotes.

### 3.2 Audit Logging for Investigative Integrity
- **Specification:** Write all state-changing analyst actions (dossier creation, note attachments, tag additions) to an immutable SQLite append-only table `analyst_audit_log` recording `timestamp`, `action`, `entity_id`, and `client_fingerprint`.

---

## 4. SRE & Resilience Architecture

### 4.1 Dead-Letter Queue (DLQ) for Failed Ingestion Payloads
- **Current State:** Ingestion errors are logged, but malformed or unparseable payloads are dropped.
- **Target State:** Divert malformed payloads to a dedicated `ingestion_dead_letter_queue` table with the raw payload, error stack trace, and provider name. Enables offline reproduction and bug fixing without data loss.

### 4.2 Automated Snapshot Backup Schedule with Self-Verification
- **Current State:** `scripts/backup_db.py` uses SQLite online backup API (`VACUUM INTO`).
- **Target State:** Add a systemd timer / scheduled task executing a nightly backup, immediately running `scripts/verify_backup.py` (`PRAGMA integrity_check`), and retaining a 7-day rolling snapshot archive.
