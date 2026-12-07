# NewsLens India — End-to-End Data Flow Validation

**Validation Date:** 2026-11-15  
**Auditor:** Data Platform Architect, Staff Software Engineer  
**Status:** `VERIFIED`  

---

## 1. End-to-End Architecture Overview

```
                      [ Upstream Providers ]
             ┌───────────────────┼───────────────────┐
             ▼                   ▼                   ▼
      [ RSS Feeds ]       [ GDELT 2.0 DOC ]     [ NewsData.io ]
      (The Hindu, NDTV,   (Global Query Engine) (Targeted Profiles)
       Economic Times)           │                   │
             │                   ▼                   ▼
             └───────────► [ Ingestion Service ] ◄───┘
                                 │
                                 ▼
                     [ SSRF & Validation Filter ]
                                 │
                                 ▼
                   [ Canonical Normalization & Hash ]
                    (URL Canonicalization, SHA256 ID)
                                 │
                                 ▼
               [ SQLite 3 Database (WAL Mode) ]
          ┌──────────────────────┴──────────────────────┐
          ▼                                             ▼
   [ articles Table ]                       [ article_discoveries Table ]
  (Idempotent Upsert)                      (Provenance & Recency Audit)
          │                                             │
          └──────────────────────┬──────────────────────┘
                                 │
                                 ▼
                    [ NewsLens Service Layer ]
           ┌─────────────────────┼─────────────────────┐
           ▼                     ▼                     ▼
     [ ML Subsystem ]    [ BM25Plus Fact Check ]  [ Coverage Graph ]
     (TF-IDF + LogReg)    (Poynter/AltNews Claims) (Cytoscape Graph)
           │                     │                     │
           └─────────────────────┼─────────────────────┘
                                 │
                                 ▼
                    [ FastAPI REST Boundary ]
                   (/api/v1/articles, /summary, etc.)
                                 │
                                 ▼
                 [ React 19 Frontend Workbench ]
```

---

## 2. Ingestion Pipeline & Provider Behavior

### 2.1 RSS Feeds (`src/ingestion/rss.py`)
- **Authoritative Indian Feeds:** The Hindu, NDTV India, Economic Times, Indian Express.
- **SSRF Hardening:** Private IPs, RFC1918 ranges, localhost, and cloud metadata addresses are rejected prior to socket connection.
- **Fail-Safe Processing:** Individual feed failures do not abort aggregate synchronization. Each feed logs status, latency, and counts into `source_status`.

### 2.2 GDELT 2.0 DOC API (`src/ingestion/gdelt.py`)
- **Query Canonicalization:** Standard query parameter `India` with canonical domain identity prevents query-string cache thrashing.
- **Circuit Breaker:** 3 consecutive timeouts trigger a 60-second cooldown period to protect upstream quotas and prevent thread starvation.
- **Fallback Recovery:** Rate limits or timeouts log honest telemetry (`STATUS_TIMEOUT` / `STATUS_RATE_LIMITED`) without crashing the ingest coordinator.

### 2.3 NewsData.io Integration (`src/ingestion/newsdata.py`)
- **Profiles:** Three canonical profiles supported: `india_publishers`, `global_latest`, and `india_global_coverage`.
- **Budgeting & Quota Tracking:** Atomic SQLite reservation prevents exceeding the 50 daily / 10 15-minute credit quotas.
- **Graceful Unconfigured Mode:** Missing API keys log a structured notice and mark status as `STATUS_DISABLED`, permitting RSS and GDELT to synchronize uninhibited.

---

## 3. Database Persistence & Provenance

### 3.1 Idempotent Upserts
- **Primary Key:** Deterministic article ID derived from canonical URL:
  `sha256(canonical_url)[:16]`.
- **Conflict Handling:** `ON CONFLICT(id) DO UPDATE` refreshes metadata while preserving first-seen ingestion timestamp and manual review flags.

### 3.2 Discoveries Table (`article_discoveries`)
- Tracks multi-source reporting provenance. Every time an article is rediscovered via GDELT or NewsData, an immutable discovery record is appended with provider name, profile, and timestamp.
- Current active database contains **1,385 unique articles** backed by **2,012 discovery events**.

---

## 4. REST API & UI Transformation

- **Paginated Monitoring (`/api/v1/articles`):** Tested with limits and offset; supports query filtering, publisher filtering, and sorting.
- **Analysis Desk (`/api/v1/analysis/screen`):** Accepts headline or article body; runs ML classifier with confidence score and uncertainty disclosure.
- **Coverage Graph (`/api/v1/coverage/graph`):** Produces multi-publisher story nodes and syndication edges for Cytoscape.js rendering.
- **Frontend Verification:** All 30 Playwright end-to-end user journeys pass, validating real user flows from search to deep investigation.
