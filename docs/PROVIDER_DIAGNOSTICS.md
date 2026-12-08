# NewsLens Provider Diagnostics Framework

## 1. Overview

The NewsLens Provider Diagnostics Framework provides deterministic, multi-stage diagnostic verification across the full news ingestion lifecycle. It replaces generic "connection failed" errors with actionable stage-level telemetry.

The framework supports two distinct diagnostic execution modes:
1. **Network / Reachability Diagnostic (Stages 1–9)**: Safe, bounded reachability probe that verifies DNS resolution, TCP socket establishment, TLS handshake, HTTP endpoint responsiveness, and schema recognition without consuming third-party API credits or tripping rate gates.
2. **Full Ingestion Diagnostic (Stages 1–13)**: End-to-end verification that executes bounded article extraction, field normalization, deduplication, and SQLite database persistence.

---

## 2. The 13-Stage Diagnostic Pipeline

| Stage | Name | Mode | Objective | Failure Category |
|:---|:---|:---|:---|:---|
| **1** | `configuration_loaded` | Both | Verifies provider configuration is active and flags are enabled. | `config_error` |
| **2** | `credentials_available` | Both | Verifies required API keys exist (or marks keyless providers). | `missing_credentials` |
| **3** | `dns_resolution` | Both | Resolves hostname to IP address via system DNS. | `dns_error` |
| **4** | `tcp_tls_connection` | Both | Performs raw TCP connect and TLS 1.2/1.3 handshake with cipher inspection. | `connection_error` / `tls_error` |
| **5** | `endpoint_reachable` | Both | Dispatches HTTP probe request and measures network latency. | `timeout` / `connection_error` |
| **6** | `http_response_received` | Both | Receives response headers and initial byte stream. | `http_error` |
| **7** | `http_status_accepted` | Both | Evaluates HTTP status code (accepts 200; handles 401, 403, 429, 5xx). | `auth_error` / `rate_limited` / `provider_unavailable` |
| **8** | `response_body_valid` | Both | Parses and verifies payload format (JSON or XML/RSS). | `invalid_response` |
| **9** | `response_schema_recognized` | Both | Confirms required top-level fields (e.g. `articles` or `results`). | `schema_error` |
| **10** | `articles_extracted` | Full | Extracts individual raw article objects from response array. | `normalization_error` |
| **11** | `articles_normalized` | Full | Converts raw items to canonical `NormalizedArticle` DTOs. | `normalization_error` |
| **12** | `database_persistence` | Full | Upserts normalized articles into SQLite via `upsert_articles_detailed`. | `persistence_error` |
| **13** | `ingestion_run_completed` | Full | Records run outcome into `ingestion_runs` and `source_status`. | `unknown` |

---

## 3. Diagnostic API Endpoints

### 3.1 Bounded Connection Test
```http
POST /api/v1/integrations/{provider_id}/test
X-Admin-Key: <ADMIN_API_KEY>
```
Executes safe connectivity diagnostics (stages 1–9) and records outcome in SQLite.

**Response (`ConnectionTestResult`):**
```json
{
  "success": true,
  "data": {
    "provider_id": "gdelt_doc_api",
    "status": "connected",
    "connected": true,
    "configured": true,
    "implemented": true,
    "success": true,
    "message": "GDELT connectivity verified successfully.",
    "checked_at": "2026-11-15T00:30:00Z",
    "http_status": 200,
    "latency_ms": 1549.2,
    "error": null,
    "failure_category": "none",
    "diagnostic_stages": [
      {
        "stage_number": 1,
        "stage_name": "configuration_loaded",
        "status": "passed",
        "latency_ms": 0.1,
        "message": "GDELT configuration loaded."
      },
      ...
    ]
  }
}
```

### 3.2 Full Multi-Stage Diagnostic
```http
POST /api/v1/integrations/{provider_id}/diagnose?full_ingestion_test=true
X-Admin-Key: <ADMIN_API_KEY>
```
Executes complete 13-stage diagnostic pipeline including database persistence verification.

---

## 4. Frontend Integration

The `IntegrationsPage` UI surfaces diagnostic results in real time:
- **Badge Indicators**: Direct visual representation of the 17 standardized failure categories.
- **Interactive Controls**: Dedicated buttons for "Probe" (reachability) and "Diagnose" (full ingestion).
- **Collapsible Stepper Drawer**: Expandable 13-stage visual breakdown showing status, per-stage latency in milliseconds, and detailed step diagnostics.
