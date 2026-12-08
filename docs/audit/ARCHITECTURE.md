# NewsLens 2.0 — System Architecture

## 1. High-Level Topology

NewsLens India is a monolithic, locally runnable news monitoring, deduplication, linguistic screening, and fact-check retrieval platform:

```
+-------------------------------------------------------------------+
|                      React 19 + TypeScript UI                     |
|         (Vite build served by Caddy / Static Hosting)             |
+---------------------------------+---------------------------------+
                                  | HTTP/JSON (/api/v1/*)
                                  v
+-------------------------------------------------------------------+
|                        FastAPI Application                        |
|  - Request ID & Security Headers Middleware (backend/main.py)     |
|  - RFC 9457 Problem Details Error Handlers (backend/api/errors.py)|
|  - Constant-Time X-Admin-Key Auth & SlidingWindowLimiter          |
|  - Routers: health, dashboard, articles, analysis, evidence,      |
|             coverage, ingestion, integrations, methodology        |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                     Domain Services (src/services/)               |
|  - NewsLensService (src/services/news_service.py)                 |
|  - IntegrationManager (src/services/integration_service.py)       |
+----+--------------------+--------------------+--------------------+
     |                    |                    |
     v                    v                    v
+-----------+   +-------------------+   +---------------------------+
| Ingestion |   | Intelligence      |   | Storage & Search          |
| (src/     |   | (src/ml/,         |   | (src/storage/,            |
| ingestion)|   |  src/processing/, |   |  src/search/)             |
|           |   |  src/retrieval/)  |   |                           |
| - SSRF    |   | - TF-IDF + LogReg |   | - SQLite (WAL)            |
|   Pinned  |   |   (SHA-256        |   | - Versioned Migrations    |
|   HTTP    |   |    Verified)      |   | - FTS5 + 6 Sync Triggers  |
| - RSS     |   | - Graph-Based     |   | - Boolean Query Parser    |
| - GDELT   |   |   Deduplication   |   | - Relational Fallback     |
| - NewsData|   | - BM25Plus + FTS5 |   |                           |
+-----------+   +-------------------+   +---------------------------+
```

## 2. Core Boundaries

1. **API Boundary (`backend/`):**
   - `backend/main.py` owns middleware, security headers, CORS, OpenAPI contract generation, and centralized admin verification (`verify_admin_access`, `verify_ingestion_access`).
   - `backend/api/routes/*` and `backend/schemas/*` enforce strict Pydantic v2 request/response contracts, matched to `frontend/src/types/api.ts` via `scripts/check_frontend_contract.py`.
2. **Domain Engine (`src/`):**
   - Deliberately decoupled from `backend/` (`src/config.py` has zero FastAPI imports).
   - `src/ingestion/ssrf.py` and `src/ingestion/transport.py` isolate all outbound HTTP calls behind DNS validation, private-IP blocking, redirect validation, and size/timeout bounds.
   - `src/storage/database.py` manages SQLite WAL connections, migrations (`src/storage/migrations.py`), idempotent article upserts, durable provider pacing/circuit state, and bidirectional FTS5 integrity checks.
3. **Frontend (`frontend/`):**
   - React 19 + TypeScript + Vite + Tailwind CSS + TanStack Query + Cytoscape.
   - Communicates exclusively via `frontend/src/services/api.ts` with RFC 9457 Problem Details parsing (`parseProblem`). Never embeds `ADMIN_API_KEY`.
