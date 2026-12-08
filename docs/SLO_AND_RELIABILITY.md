# NewsLens Service Level Objectives (SLOs) & Reliability Engineering

## 1. Scope & Reliability Principles

NewsLens operates as an evidence-first news intelligence and misinformation-screening platform. Its primary reliability goal is to maintain uninterrupted read accessibility for analysts while isolating the platform from third-party provider failures and bursty traffic spikes.

---

## 2. Service Level Indicators (SLIs) & Objectives (SLOs)

### 2.1 API Availability
- **Indicator (SLI):** Percentage of total API requests returning non-5xx HTTP status codes over a rolling 30-day window.
- **Objective (SLO):** **99.9% Availability** ($\le 0.1\%$ 5xx server errors).
- **Measurement Formula:**
  $$\text{SLI}_{\text{avail}} = \frac{N_{\text{total}} - N_{5xx}}{N_{\text{total}}} \times 100\%$$

### 2.2 Route Latency Percentiles (p95 / p99)
Under standard operating concurrency (5–20 concurrent read requests):

| Route Family | Description | Target p50 | Target p95 | Target p99 |
| :--- | :--- | :--- | :--- | :--- |
| **System Health** (`/health`) | Micro-liveness probe | $< 15\text{ms}$ | $< 35\text{ms}$ | $< 60\text{ms}$ |
| **Dashboard Summary** (`/dashboard/summary`) | Aggregate metrics | $< 25\text{ms}$ | $< 50\text{ms}$ | $< 100\text{ms}$ |
| **Article Feeds** (`/articles`) | Paginated news search | $< 35\text{ms}$ | $< 80\text{ms}$ | $< 180\text{ms}$ |
| **Coverage Graph** (`/coverage/graph`) | Cytoscape graph nodes | $< 60\text{ms}$ | $< 150\text{ms}$ | $< 350\text{ms}$ |
| **Investigation** (`/analysis/claims`) | ML screening + BM25 | $< 120\text{ms}$ | $< 300\text{ms}$ | $< 600\text{ms}$ |

---

## 3. Error Budgets & Burn Rates

For a monthly budget based on a 99.9% availability target:
- Total Allowable Error Budget: **0.1% of requests**.
- E.g., for 1,000,000 requests/month, the error budget is 1,000 5xx responses.

### Burn Rate Alert Policy
1. **Critical Alert (Page on-call):** 14.4x burn rate (consumption of 2% of error budget in 1 hour).
2. **Warning Alert (Slack/Email):** 3x burn rate (consumption of 5% of error budget in 6 hours).
3. **Budget Exhaustion Action:** Freeze production deployments; prioritize stability, database vacuuming, and circuit breaker tuning.

---

## 4. Failure Isolation & Degraded Operating Modes

NewsLens employs architectural isolation patterns to prevent cascading failures:

```mermaid
flowchart TD
    subgraph External Dependencies
        RSS[RSS Feeds]
        GDELT[GDELT API]
        NewsData[NewsData.io API]
        FactCheck[Google Fact Check API]
    end

    subgraph Protective Layer
        CB[Circuit Breaker & Backoff]
        SSRF[SSRF / IP Sanitizer]
        Quota[Quota Budget Manager]
    end

    subgraph Core System
        Ingest[Ingestion Worker]
        WAL[(SQLite WAL DB)]
        API[FastAPI Server]
        UI[React 19 Frontend]
    end

    RSS & GDELT & NewsData --> SSRF
    SSRF --> CB
    CB --> Quota
    Quota --> Ingest
    Ingest --> WAL
    WAL --> API
    API --> UI
```

### 4.1 External Ingestion Circuit Breaking
- If an upstream news provider fails with 5 consecutive HTTP timeouts or 5xx errors, its circuit transitions to `OPEN`.
- Ingestion jobs for that provider are paused for an exponential backoff period ($30\text{s} \to 60\text{s} \to 120\text{s} \to 300\text{s}$).
- The platform continues serving cached articles from SQLite WAL storage.

### 4.2 SQLite WAL Concurrency & Readers Isolation
- SQLite runs in `PRAGMA journal_mode=WAL` with `busy_timeout=5000`.
- Concurrent HTTP read requests never block background ingestion write transactions.
- In the event of a write transaction lock, writes retry up to 5000ms before returning a structured 503 rather than corrupting the database.

### 4.3 Frontend Offline & Error Recovery
- TanStack Query implements exponential backoff on retry (1000ms base, 3 attempts).
- If the backend is completely unreachable, the UI surfaces contextual error banners with an interactive "Retry Connection" action, preserving analyst input state.
