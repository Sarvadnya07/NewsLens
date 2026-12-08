# NewsLens India — Threat Model & Security Boundaries

**Classification:** Technical Architecture & Defense Specification  
**System:** NewsLens India (Evidence-First News Monitoring & Misinformation Screening)  
**Standard:** STRIDE Framework / OWASP Top 10 / NIST SP 800-53  

---

## 1. System Overview & Asset Inventory

NewsLens India aggregates, analyzes, and correlates news coverage from Indian and international publications, fact-checking registries, and open news intelligence feeds (GDELT, NewsData.io, RSS/Atom feeds).

### High-Value Assets
1. **Durable News Database (`data/newslens.db`):** Stores ingested article records, publisher provenance, ClaimReview extractions, clustering history, and discovery metadata.
2. **Integration Secrets & API Credentials:** Third-party API keys (`NEWSDATA_API_KEY`, `GUARDIAN_API_KEY`, `CURRENTS_API_KEY`, `BRAVE_API_KEY`) and administrative access token (`ADMIN_API_KEY`).
3. **ML Inference Pipeline & Models (`models/`):** Pretrained TF-IDF vectorizer and Logistic Regression linguistic classifier artifacts.
4. **Investigation Dossiers & Research Artifacts:** OSINT evidence graphs, similarity clusters, and methodology metrics.
5. **System Compute & Network Resources:** HTTP socket pools, database threadpool slots, and upstream API request quotas.

---

## 2. Trust Boundaries & Architecture Diagram

```
[ Untrusted Public Internet / Client ]
                 │
                 ▼
┌────────────────────────────────────────────────────────┐
│ Boundary 1: Inbound Web & API Gateway                  │
│ • Reverse proxy / Uvicorn server                       │
│ • HTTP Security Headers & Content-Security-Policy      │
│ • Request correlation (X-Request-ID)                   │
│ • Rate limiting (SlidingWindowLimiter)                 │
│ • Administrative Authentication (verify_admin_access)  │
└────────────────────────────────────────────────────────┘
                 │
                 ▼
┌────────────────────────────────────────────────────────┐
│ Boundary 2: Application Core & ML Pipeline             │
│ • FastAPI routers & Pydantic request validation        │
│ • Text normalization and input bounding (20k chars)    │
│ • Model inference (read-only serialized artifacts)     │
│ • Single-flight refresh coordinator                    │
└────────────────────────────────────────────────────────┘
                 │
                 ▼
┌────────────────────────────────────────────────────────┐
│ Boundary 3: Persistence & File Confinement             │
│ • SQLite parameterized queries (SQL injection immune)  │
│ • Strict path confinement (no arbitrary path read)     │
│ • PRAGMA integrity checks & foreign key enforcement    │
└────────────────────────────────────────────────────────┘
                 │
                 ▼
┌────────────────────────────────────────────────────────┐
│ Boundary 4: Outbound Network & Ingestion Transport     │
│ • Scheme enforcement (HTTPS/HTTP only)                 │
│ • Userinfo / Credential rejection                      │
│ • IP classification & blocklist (RFC 1918, Link-local) │
│ • Cloud metadata blocking (169.254.169.254)            │
│ • DNS pre-resolution against rebinding attacks         │
│ • Step-by-step redirect hop validation                 │
│ • Bounded response streaming (MAX_FEED_BYTES = 5MB)    │
│ • defusedxml entity expansion defense                  │
└────────────────────────────────────────────────────────┘
                 │
                 ▼
[ Upstream Providers / News Publishers / RSS Feeds ]
```

---

## 3. Threat Actor Personas & Capabilities

| Actor | Capability / Vector | Motivation | Potential Impact |
| :--- | :--- | :--- | :--- |
| **Malicious External Client** | Direct HTTP requests to API, payload manipulation, rapid request bursting. | Service disruption, scraping, triggering unauthenticated provider quota burn. | Denial of Service, quota exhaustion, unauthorized state changes. |
| **Hostile News Publisher / Upstream** | Serves malicious RSS/XML feeds, gigantic responses, infinite redirects, internal redirects. | SSRF pivot into cloud metadata/intranet, parser resource exhaustion (XXE/Billion laughs). | Host compromise, credential theft, server crash. |
| **Intranet Attacker** | Exploits SSRF to probe RFC 1918 networks, loopback ports, or internal cloud instances. | Lateral movement, accessing internal cluster services or AWS/GCP instance credentials. | Unauthorized internal network access. |
| **Malicious Article Author** | Crafts articles with `javascript:` links, malicious HTML payloads, or deceptive claims. | Cross-Site Scripting (XSS) against analysts investigating articles in the Workbench. | Session compromise, analyst manipulation. |

---

## 4. STRIDE Threat Assessment & Mitigation Matrix

### Spoofing
* **Threat:** Caller impersonates administrator to trigger expensive provider ingestion runs.
* **Mitigation:**
  - Production fails closed: `verify_admin_access` enforces constant-time HMAC check against `ADMIN_API_KEY` via `X-Admin-Key` header.
  - In development, unauthenticated bypass is restricted strictly to loopback clients (`127.0.0.1`, `::1`, `localhost`).

### Tampering
* **Threat:** SQL injection or tampering with database articles and provenance logs.
* **Mitigation:**
  - 100% parameterized queries in `src/storage/database.py`. No raw SQL string interpolation.
  - Foreign key constraints enforced (`PRAGMA foreign_keys = ON`).
  - SHA-256 canonical identity hashing (`generate_article_id`).

### Repudiation
* **Threat:** Actions taken cannot be audited or traced to a specific request.
* **Mitigation:**
  - End-to-end request correlation via `X-Request-ID` header.
  - Structured access logging recording method, template route, status code, latency, and request identifier.
  - Persistent execution runs stored in `ingestion_runs` table with telemetry and duration.

### Information Disclosure
* **Threat:** API keys or cloud metadata leaked in logs, error traces, or external redirects.
* **Mitigation:**
  - Sensitive parameters and tokens automatically masked via `sanitize_text` and `redact_secret`.
  - Credentials stripped from query strings in transport logs (`sanitize_url`).
  - RFC 9457 Problem Details errors never echo raw stack traces or internal secrets to clients.
  - SSRF protection blocks requests to `169.254.169.254` and cloud metadata hostnames.

### Denial of Service
* **Threat:** Upstream 429 rate limit storms, memory exhaustion from giant feeds, or XML bombs.
* **Mitigation:**
  - Bounded response reads: `read_bounded_json` caps API bodies at 12 MB; RSS caps downloads at 5 MB.
  - Single-flight refresh coordinator (`RefreshCoordinator`) prevents concurrent stacked runs.
  - Durable circuit breakers pace calls and back off exponentially on 429 / provider failure.
  - XML parsing guarded with `defusedxml.ElementTree` preventing entity expansion and DTD bombs.
  - Inbound sliding window rate limiter protects privileged API endpoints.

### Elevation of Privilege
* **Threat:** Developer dev-mode bypasses inadvertently deployed to production.
* **Mitigation:**
  - `validate_security_configuration()` executes at application startup.
  - Rejects unknown `APP_ENV` values and fails closed to `production`.
  - Enforces minimum 16-character administrative keys.
  - `verify_ingestion_access` in production unconditionally requires administrative authorization regardless of optional dev flags.
