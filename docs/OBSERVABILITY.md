# NewsLens System Observability & Telemetry Architecture

## 1. Observability Principles

NewsLens is designed for high auditability and operational transparency. The observability system adheres to four core tenets:

1. **Request Correlation:** Every incoming HTTP request and internal ingestion run carries a deterministic correlation identifier (`X-Request-ID`).
2. **Standardized Failure Taxonomy:** Failures across external ingestion providers and internal processing pipelines are categorized into typed failure buckets rather than arbitrary strings.
3. **In-Memory Thread-Safe Telemetry:** Core latency percentiles (p50, p90, p95, p99) and status distribution counters are collected in-process via thread-safe rolling windows with zero external APM dependencies.
4. **Structured JSON Logging:** Logs emit structured context suitable for ingestion by Logstash, Vector, FluentBit, or CloudWatch.

---

## 2. In-Memory Metrics Engine (`src/observability.py`)

The telemetry engine provides the `MetricsCollector` singleton, exposed globally as `global_metrics`:

### 2.1 Latency Percentile Profiling
For each normalized route pattern (e.g., `GET /api/v1/articles`), request latencies in milliseconds are stored in a rolling buffer (capacity: 10,000 samples). Percentiles are computed using linear interpolation:

$$\text{Percentile}(P) = X_{\lfloor P \cdot (N - 1) \rfloor}$$

Key metrics recorded per route:
- Total requests count.
- Minimum, average, and maximum latency.
- p50 (median), p90, p95, and p99 latency percentiles.

### 2.2 Status Distribution & Error Budgets
HTTP status codes are categorized into:
- `2xx`: Successful requests.
- `3xx`: Redirects.
- `4xx`: Client errors (bad requests, validation failures, rate limits).
- `5xx`: Server errors (internal failures, database locks, unhandled exceptions).

Availability SLI calculation:

$$\text{Availability} = \frac{N_{\text{total}} - N_{5xx}}{N_{\text{total}}} \times 100\%$$

---

## 3. Ingestion Failure Taxonomy

External news providers (GDELT, NewsData.io, RSS feeds) exhibit distinct failure characteristics. The `FailureCategory` enumeration standardizes categorization:

| Category | Description | Mitigation Strategy |
| :--- | :--- | :--- |
| `NETWORK_TIMEOUT` | Provider socket or connect timeout | Exponential backoff with jitter |
| `HTTP_ERROR` | Provider responded with 4xx or 5xx | Circuit breaker trippoint |
| `RATE_LIMITED` | Provider 429 Too Many Requests | Pause polling until quota window reset |
| `PAYLOAD_PARSE_ERROR`| Malformed XML, invalid JSON, or broken feed | Isolate item, skip, and record error |
| `SECURITY_BLOCKED` | URL resolved to private/SSRF target | Permanent drop, log security alert |
| `DATABASE_ERROR` | SQLite lock or transaction rollback | Re-queue for next worker tick |

Recorded via:
```python
global_metrics.record_provider_failure(
    provider_name="gdelt",
    category=FailureCategory.NETWORK_TIMEOUT,
    details="Socket timeout connecting to api.gdeltproject.org:443",
)
```

---

## 4. Request Correlation & Context Middleware

Configured in `backend/main.py`:

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Middleware as RequestContextMiddleware
    participant API as FastAPI Router
    participant Metrics as MetricsCollector

    Client->>Middleware: HTTP GET /api/v1/articles (Optional X-Request-ID)
    Note over Middleware: Generate or propagate UUID4 correlation ID
    Middleware->>API: Process request with request_id in context
    API-->>Middleware: HTTP 200 OK
    Middleware->>Metrics: record_request("GET", "/api/v1/articles", 200, elapsed_ms)
    Middleware-->>Client: HTTP 200 OK (X-Request-ID, X-Response-Time-Ms)
```

1. **Header Propagation:** If the caller provides `X-Request-ID`, it is validated and preserved. If omitted, a fresh UUID4 is generated.
2. **Downstream Logging:** All log entries emitted during request handling attach `request_id` to their structured payload.
3. **Response Headers:** Responses include both `X-Request-ID` and `X-Response-Time-Ms` for transparent client-side auditing.

---

## 5. Telemetry API Endpoints

The metrics engine is exposed to operators via:

- `GET /api/v1/health`: Returns liveness and database connection status.
- `GET /api/v1/ingestion/telemetry`: Returns provider quota budgets, historical sync runs, error rates, and circuit breaker status.
- `GET /api/v1/metrics`: Internal route returning complete p50/p90/p95/p99 latency breakdowns across all API routes.
