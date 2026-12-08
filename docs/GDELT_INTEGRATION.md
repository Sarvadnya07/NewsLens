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
[ Ingestion / Diagnostic Request ]
        │
        ▼
[ In-Flight Coalescing & Query Cache (300s TTL) ] ── (Hit?) ──► [ Return Cached (0 calls) ]
        │ (Cache miss)
        ▼
[ Durable Rate Gate (SQLite) ] ── (Last call < 15.0s ago?) ──► [ Wait / Block ]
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
[ HTTP 200 JSON Received? ]
  ├── YES ──► [ Normalize Articles ] ──► [ Upsert SQLite ] ──► [ Reset Failures ]
  └── NO (429 / Plain-Text Rate Limit / 5xx) ──► [ Progressive Cooldown (60s..1800s + jitter) ] ──► [ Record Telemetry ]
```

### 3.1 Hardened Configuration Settings
In `src/config.py`:
- `GDELT_ENABLED = True`
- `GDELT_MIN_INTERVAL_SECONDS = 15.0` (Conservative pacing across shared/NATed egress IPs)
- `GDELT_REQUEST_TIMEOUT = 25.0` (Safely encompasses the 15.5s round trip)
- `GDELT_CIRCUIT_COOLDOWN_SECONDS = 60.0` (Initial cooldown on HTTP 429 or plain-text rate-limit response)
- `GDELT_MAX_COOLDOWN_SECONDS = 1800.0` (30-minute cap for progressive exponential cooldown with jitter)
- `GDELT_QUERY_CACHE_TTL_SECONDS = 300.0`
- `GDELT_FAILURE_THRESHOLD = 2`

### 3.2 Shared-SQLite Rate-Gate Scope & Multi-Tenant Limitation
All outbound GDELT calls — both ingestion (`GdeltClient.fetch_articles()`) and diagnostics (`GdeltClient.probe()` invoked by `ProviderDiagnosticsRunner`) — share the same SQLite-backed `RateGate` (`provider_runtime_state`). However, on shared-egress platforms (such as Render Free) or multi-instance deployments without a shared SQLite volume, other tenants or instances sharing the same public IP can still trigger upstream 429s; progressive exponential cooldown (`60s` doubling up to `1800s` with jitter) isolates NewsLens from retry storms in those cases.

---

## 4. Query Deduplication & Normalization

- **Deduplication Key**: Generated from `MD5(canonical_url)`.
- **Query Caching & Coalescing**: Memory cache with 300s TTL (`GDELT_QUERY_CACHE_TTL_SECONDS`) and in-flight query coalescing deduplicate identical concurrent or repeated queries (`query + timespan + max_records`) before touching the network.
- **Normalization Rules**:
  - GDELT dates formatted as `YYYYMMDDTHHMMSSZ` are parsed into ISO-8601 UTC strings.
  - Missing titles default to clean domain-based fallback titles.
  - Source domain is extracted and standardized.
  - Language and country fields map to canonical ISO 3166-1 / 639-1 standards.
