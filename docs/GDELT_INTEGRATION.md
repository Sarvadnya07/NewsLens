# GDELT 2.0 DOC API Integration Guide & Operational Specification

## 1. Overview & Service Profile

The **GDELT 2.0 DOC API** (`https://api.gdeltproject.org/api/v2/doc/doc`) provides real-time, global news monitoring across broadcast, print, and web sources in over 100 languages. In NewsLens India, GDELT serves as a key discovery engine for pan-Indian news coverage, state-level journalism, and syndicated reporting across vernacular outlets.

| Property | Value |
|:---|:---|
| **Canonical Provider ID** | `gdelt_doc_api` |
| **Endpoint URL** | `https://api.gdeltproject.org/api/v2/doc/doc` |
| **Authentication** | Public Keyless (no API key required) |
| **Default Format** | `output=artlist&format=json` |
| **Default Country Filter** | `sourcecountry:IN` |
| **Default Language** | `sourcelang:eng` (or vernacular filters) |

---

## 2. Root Cause Analysis of Historical Instability

Empirical network probing revealed two distinct structural characteristics of the upstream GDELT DOC API that caused historical failures when naive client policies were applied:

1. **High Latency & Slow TLS Handshakes**:
   Direct TCP/TLS measurements demonstrated that establishing an encrypted connection to `api.gdeltproject.org:443` requires **7.73 seconds** from Indian network vantage points, and a full query cycle spans **15.49 seconds**. The previous default timeout of `15.0s` triggered frequent `ReadTimeout` exceptions before the server finished streaming results.
2. **Strict Server-Side Rate Window (1 request / 5 seconds)**:
   GDELT's edge proxies enforce an IP-level rate gate: `"Please limit requests to one every 5 seconds..."`. Requests dispatched faster than 5 seconds return an immediate `HTTP 429 Too Many Requests`. GDELT does *not* provide a `Retry-After` HTTP header. Naive client retry loops amplified the penalty, triggering extended IP lockouts.

---

## 3. Reliability & Pacing Architecture

NewsLens implements a durable, multi-tier defense system for GDELT:

```
[ Ingestion Request ]
        │
        ▼
[ Durable Rate Gate (SQLite) ] ── (Last call < 6.0s ago?) ──► [ Wait / Block ]
        │ (Passed pacing check)
        ▼
[ Circuit Breaker Check ] ───── (Circuit OPEN?) ───────────► [ Reject Fast (429) ]
        │ (Circuit CLOSED)
        ▼
[ Transport Session (Keep-Alive) ]
  • Connect Timeout: 10.0s
  • Read Timeout:    25.0s (GDELT_REQUEST_TIMEOUT)
  • Headers: Accept: application/json, User-Agent: NewsLensIndia/0.1
        │
        ▼
[ HTTP 200 Received? ]
  ├── YES ──► [ Normalize Articles ] ──► [ Upsert SQLite ] ──► [ Update Source Status ]
  └── NO (429/5xx) ──► [ Trip Circuit (30s Cooldown) ] ──► [ Record Failure Telemetry ]
```

### 3.1 Hardened Configuration Settings
In `src/config.py`:
- `GDELT_ENABLED = True`
- `GDELT_MIN_INTERVAL_SECONDS = 6.0` (Enforces 1.0s buffer above GDELT's 5s window)
- `GDELT_REQUEST_TIMEOUT = 25.0` (Safely encompasses the 15.5s round trip)
- `GDELT_CIRCUIT_COOLDOWN_SECONDS = 30.0` (Backs off immediately upon 429 without aggressive retries)
- `GDELT_MAX_COOLDOWN_SECONDS = 900.0`
- `GDELT_FAILURE_THRESHOLD = 2`

---

## 4. Query Deduplication & Normalization

- **Deduplication Key**: Generated from `MD5(canonical_url)`.
- **Query Caching**: Memory cache with 120s TTL caches identical queries (`keyword + timespan + max_records`) to prevent repeat upstream dispatch during concurrent user queries.
- **Normalization Rules**:
  - GDELT dates formatted as `YYYYMMDDTHHMMSSZ` are parsed into ISO-8601 UTC strings.
  - Missing titles default to clean domain-based fallback titles.
  - Source domain is extracted and standardized.
  - Language and country fields map to canonical ISO 3166-1 / 639-1 standards.
