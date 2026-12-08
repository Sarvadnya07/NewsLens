# NewsData.io Integration Guide & Operational Specification

## 1. Overview & Service Profile

**NewsData.io** (`https://newsdata.io/api/1/latest`) provides curated, structured news articles from national, regional, and vernacular Indian news publishers. It requires an API access key passed via the `X-ACCESS-KEY` header.

| Property | Value |
|:---|:---|
| **Canonical Provider ID** | `newsdata_io` |
| **Endpoint URL** | `https://newsdata.io/api/1/latest` |
| **Authentication** | `X-ACCESS-KEY: <key>` |
| **Free Tier Credit Limit** | 200 credits / day |
| **Credit Consumption** | 1 request = 1 credit (up to 10 articles) |
| **Internal Governance Budget** | 50 requests/day, 10 requests/15-min rolling |

---

## 2. Root Cause Analysis of Historical Non-Execution

The historical issue where NewsData appeared broken or dormant was traced to two implementation-level defects:

1. **Omission in `refresh_all` Routine Sync**:
   In `src/services/news_service.py`, routine syncs evaluated `should_refresh_newsdata` as:
   ```python
   # Defective logic:
   should_refresh_newsdata = bool(self.newsdata.is_configured and newsdata_query)
   ```
   Because scheduled synchronizations and default `/ingestion/refresh` requests pass `newsdata_query=None`, NewsData was **never triggered during routine runs**, despite credentials being present. This has been resolved by conditioning refresh solely on:
   ```python
   # Corrected logic:
   should_refresh_newsdata = bool(
       self.newsdata.is_configured and getattr(self.newsdata, "enabled", True)
   )
   ```
2. **Diagnostic Credit Accounting & Separation**:
   Testing connectivity historically executed unbudgeted `country=in&size=1` HTTP calls without recording quota usage. Diagnostics now strictly separate:
   - **Network-only Reachability Diagnostic** (`full_ingestion_test=False`): performs DNS, TCP, and TLS checks only (**0 API requests / 0 credits consumed**), and explicitly does not claim API key authentication was verified.
   - **Authenticated API / Full Ingestion Verification** (`full_ingestion_test=True`): routes through `NewsDataClient.probe_credentials()`, reserves 1 credit in SQLite `provider_request_log`, enforces daily/rolling budgets, executes a single minimal `country=in&size=1` call with no retries, and finalizes the ledger outcome.

---

## 3. Discovery Profiles

NewsLens supports three curated discovery profiles for NewsData.io:

| Profile ID | Target Publications | Language / Scope |
|:---|:---|:---|
| `india_publishers` | TOI, The Hindu, Indian Express, Hindustan Times, NDTV, LiveMint | English National Top Stories |
| `india_query` | Query-driven search across all registered Indian domains | Cross-publisher vernacular & English |
| `india_archive` | Historical archive retrieval for evidentiary analysis | Bounded timeframe search |

---

## 4. Quota Governance & Budget Accounting

To prevent accidental exhaustion of API subscriptions, NewsLens enforces an internal request ledger in SQLite:
- **Ledger Table**: `provider_request_log` records each request, HTTP status code, credits consumed, and latency.
- **Budget Tracking**:
  - `GET /api/v1/integrations/newsdata_io/quota` exposes the current usage against the daily limit (50 requests/day default).
  - Hard limit blocks requests before contacting upstream if the daily budget is reached, returning `quota_exhausted`.
- **Secret Protection**: API keys are resolved hierarchically (`constructor arg > os.environ > settings`) and are sanitized from all logs, error messages, and frontend responses.
- **Render / Production Backend Setup**: Configure `NEWSDATA_API_KEY` and `NEWSDATA_ENABLED=true` in the backend hosting environment (Render Dashboard -> Backend Service -> Environment) and redeploy. Never place `NEWSDATA_API_KEY` in frontend build variables (`VITE_*`).
