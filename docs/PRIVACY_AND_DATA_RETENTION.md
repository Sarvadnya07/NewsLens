# NewsLens India — Privacy & Data Retention Policy

**Classification:** Privacy Engineering & Data Governance Standard  
**Compliance Context:** Digital Personal Data Protection Act (DPDPA 2023, India) / GDPR Principles  

---

## 1. Data Classification & Scope

NewsLens India is an open-source research and news intelligence platform. The system operates on publicly disseminated journalistic material and operational metadata.

### Data Types Collected & Processed

| Category | Data Fields | Sensitivity | Storage Location |
| :--- | :--- | :--- | :--- |
| **Public Journalism** | Headline, summary, canonical publication URL, publisher domain, publication date, language code, query tags. | Low (Public) | `articles` table in `data/newslens.db` |
| **ClaimReview Metadata** | Claim reviewed, fact-checking organization name, rating explanation, review date, original fact-check URL. | Low (Public) | `data/fact_checks.json` & database |
| **Operational Telemetry** | Provider name, HTTP status, request latency, inserted counts, circuit breaker state. | Internal Operational | `provider_status`, `provider_runs` |
| **Request Correlation** | `X-Request-ID` (UUIDv4), client IP (ephemeral in rate limiters), route template, duration. | Ephemeral Operational | In-memory limiter & access logs |

### Personal Data Invariants
* **Zero User PII:** NewsLens does not collect user accounts, names, email addresses, passwords, phone numbers, or user tracking cookies.
* **No Behavioral Tracking:** The frontend contains zero advertising SDKs, third-party trackers, Google Analytics, or social sharing pixels.
* **Ephemeral IP Addresses:** Client IP addresses are processed in memory solely for sliding-window rate limiting (maximum 512 active client entries) and are automatically pruned.

---

## 2. Retention Periods & Lifecycle Management

| Dataset | Retention Period | Purge / Archival Mechanism |
| :--- | :--- | :--- |
| **Ingested Articles** | 180 Days (default rolling) | Retained for temporal misinformation analysis and trend tracking. |
| **Ingestion Run History** | 30 Days | `ingestion_runs` table records are audited and pruned via periodic maintenance. |
| **Provider Telemetry** | 14 Days | High-frequency attempt logs aggregated into summary counters. |
| **Server Access Logs** | 14 Days | Standard rotating log files (`newslens.log`). |
| **Rate Limiting Buckets** | 60 Seconds (sliding) | Automatically pruned from memory when the window expires. |

---

## 3. Publisher Provenance & Takedown Protocol

NewsLens respects journalistic copyright and publisher provenance:
1. **Attribution & Deep-Linking:** NewsLens stores only article titles and brief lead snippets. Full article bodies are never re-hosted. All articles link directly to original publisher URLs.
2. **Canonical Hash De-duplication:** Articles are tracked by their SHA-256 canonical URL hash, preventing duplicate index bloat.
3. **Editorial Takedown Requests:** If a publisher withdraws an article or requests exclusion:
   - Run administrative deletion via SQLite:
     ```sql
     DELETE FROM articles WHERE url = 'https://publisher.com/story-to-delete';
     ```
   - Re-indexing verifies that deleted URLs are omitted from downstream clustering and graph visualization.
