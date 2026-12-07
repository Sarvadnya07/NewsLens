# NewsLens: Architecture Evolution & System Design Masterplan

**Audit Date:** November 15, 2026  
**Auditor:** Principal Software & Systems Architect  

---

## 1. Architectural Baseline vs. Target State

NewsLens is currently structured as an efficient monolithic FastAPI application backed by a single-node SQLite WAL database. While highly performant for local single-analyst workflows (<10,000 articles), expanding into a multi-source intelligence platform requires clean modular separation across the ingestion, feature extraction, indexing, and serving boundaries.

```mermaid
graph TD
    subgraph Current Monolithic Architecture
        A1[FastAPI Monolith] --> B1[In-Memory Ingestion Manager]
        A1 --> B2[Linear TF-IDF Classifier]
        A1 --> B3[In-Memory BM25 JSON]
        A1 --> B4[SQLite Database newslens.db]
    end

    subgraph Target Modular Intelligence Pipeline
        direction TB
        T1[Ingestion & Discovery Daemon] -->|Raw Articles| Q1[(Async Job Queue / In-Memory Channel)]
        Q1 --> T2[Enrichment & NLP Pipeline<br/>Trafilatura, FastText LID, NER]
        T2 --> T3[(SQLite WAL + FTS5 Index)]
        T2 --> T4[(Local CPU Vector Index sqlite-vec)]
        
        T3 --> S1[Query & Analysis Engine]
        T4 --> S1
        
        S1 --> G1[FastAPI REST / OpenAPI Gateway]
        G1 --> W1[React 19 Analyst Workbench]
        G1 --> W2[Outbound Webhooks / Alerts]
    end
```

---

## 2. Storage & Database Scaling Strategy

The database layer represents the foundation of NewsLens's reliability. The system must scale gracefully without prematurely introducing distributed database operational overhead.

### Step 1: Current State (SQLite WAL Mode with Versioned Migrations)
- **Current Performance:** SQLite in `WAL` mode with `synchronous=NORMAL` and composite indexing (`idx_articles_ingested`).
- **Verified Latency:** p50: 20.79ms, p95: 33.48ms for paginated article list.
- **Capacity:** Excellent up to 25,000 articles (~50 MB disk). Zero operational maintenance.

### Step 2: Immediate Evolution (SQLite FTS5 + `sqlite-vec`)
- **Action:** Add SQLite Full-Text Search (FTS5) virtual tables for article bodies and titles. Add `sqlite-vec` or in-process FAISS/numpy indexing for dense semantic vectors.
- **Triggers:** Automatically keep FTS5 synchronized with relational rows using SQLite `AFTER INSERT` and `AFTER UPDATE` triggers.
- **Capacity:** Reliably supports 50,000 to 100,000 articles (~300 MB disk) with sub-10ms full-text keyword and Boolean search.

### Step 3: Enterprise Scale Threshold (When to Migrate to PostgreSQL + `pgvector`)
NewsLens will **NOT** prematurely migrate to PostgreSQL. SQLite remains the default zero-config engine. A formal database migration adapter to PostgreSQL + `pgvector` will be activated **only when any of the following empirical thresholds are breached**:

| Dimension | SQLite Threshold (Stay on SQLite) | PostgreSQL + `pgvector` Trigger (Migrate) |
| :--- | :--- | :--- |
| **Total Article Volume** | $< 100,000$ articles | $\ge 100,000$ articles with multi-year archives |
| **Concurrent Writers** | Single ingestion process writing in background | Multiple distributed crawler instances writing concurrently |
| **Multi-Tenancy** | Single-user local analyst or small workgroup | Enterprise deployment with hundreds of concurrent analysts & RBAC |
| **Vector Index Size** | $< 50,000$ claim vectors | $> 500,000$ claim vectors requiring HNSW clustering |

---

## 3. Modular System Boundary Definitions

To ensure maintainability, the system is organized into six strictly decoupled subsystems:

```
┌────────────────────────────────────────────────────────────────────────┐
│                   NEWSLENS MODULAR SUBSYSTEM BOUNDARIES                │
├────────────────────────────────────────────────────────────────────────┤
│ 1. INGESTION SUBSYSTEM (`src/ingestion/`)                              │
│    • Provider Adapters (RSS, GDELT, NewsData.io, PIB)                  │
│    • Ingestion Orchestration, Rate Limiting, SSRF Guardrails           │
│    • Outputs: Standardized `RawArticlePayload` records                 │
├────────────────────────────────────────────────────────────────────────┤
│ 2. PREPROCESSING & ENRICHMENT (`src/preprocessing/`)                   │
│    • HTML extraction (`trafilatura`), language detection (`fasttext`)  │
│    • Text normalization, Indic transliteration (`aksharamukhi`)       │
│    • Entity extraction (`spacy`), sensationalism metrics               │
├────────────────────────────────────────────────────────────────────────┤
│ 3. STORAGE & INDEXING SUBSYSTEM (`src/storage/`)                       │
│    • Relational Storage (SQLite WAL / PostgreSQL adapter)              │
│    • Full-Text Search Index (SQLite FTS5)                              │
│    • Vector Index (embedded CPU vectors)                               │
├────────────────────────────────────────────────────────────────────────┤
│ 4. ANALYSIS & FORENSICS SUBSYSTEM (`src/analysis/`)                    │
│    • Calibrated veracity screening (Scikit-Learn + Platt scaling)      │
│    • Feature attribution & coefficient explainability                  │
│    • Story clustering & syndication lineage tracking                   │
├────────────────────────────────────────────────────────────────────────┤
│ 5. API GATEWAY SUBSYSTEM (`backend/`)                                  │
│    • FastAPI routing, Pydantic v2 serialization, RFC 9457 errors       │
│    • Correlation IDs (`X-Request-ID`), rate limiting, health probes    │
├────────────────────────────────────────────────────────────────────────┤
│ 6. ANALYST WORKBENCH (`frontend/`)                                     │
│    • React 19 SPA, Tailwind CSS v4, TanStack Query, Cytoscape.js       │
│    • Persistent dossiers, interactive evidence graphs, report export   │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Concurrency & Asynchronous Task Processing Model

In the target architecture, heavy ingestion and text extraction tasks run decoupled from the user-facing web request cycle:

1. **User Web Requests:** Handled by FastAPI async event loop with sub-30ms target latency.
2. **Ingestion Polling:** Triggered periodically via background async tasks (`asyncio.create_task` or lightweight Celery/Huey task queue if scaled).
3. **Database Write Isolation:** Dedicated single-writer connection pool for SQLite to eliminate `SQLITE_BUSY` contention during simultaneous heavy ingestion and user analysis.
