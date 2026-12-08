# NewsLens 2.0 — Production Go-Live Report

**Date:** 2026-12-08  
**Go-Live Classification:** **C. LOCALLY VERIFIED — external hosting setup remains incomplete.**

---

## 1. Phase Execution Summary

| Phase | Status | Evidence / Outcome |
| :--- | :--- | :--- |
| **Phase 1 — Review Existing Release Docs** | **COMPLETED** | Inspected `docs/final/*` and `docs/deployment/*`. Confirmed local release candidate status (`415` pytest passed / `4` opt-in live skipped, `28` Vitest, `30` Playwright, clean-room `uvicorn` simulation passed). |
| **Phase 2 — Select & Verify Hosting** | **COMPLETED** | Evaluated free-tier compatibility against SQLite WAL architecture (see Section 2). |
| **Phase 3 — Production Configuration** | **COMPLETED** | Verified `.env.production.example`, `Dockerfile`, `frontend/Dockerfile`, `compose.yaml`, `Caddyfile`, and `deploy/newslens.service`. |
| **Phase 4 — Provision Infrastructure** | **BLOCKED** | No external hosting account/credentials (`vercel` CLI not installed, no plugin accounts signed in, Docker Desktop daemon not running). |
| **Phases 5–10 — Live DB, Backend, Ingestion, Frontend, Integration, Public Security** | **BLOCKED** | Blocked pending Phase 4 hosting provisioning and public URLs. |

---

## 2. Free-Tier Hosting Compatibility Assessment

1. **Selected Topology (`₹0` Mandatory Recurring Cost, Persistent Storage Safe):**
   - **Single-Instance Persistent Linux Host / Always-Free VM (e.g., Oracle Cloud Always Free VM or existing Linux host) + `compose.yaml`:**
     - Runs `web` (Caddy 2.9 Alpine + React 19 SPA with automatic Let's Encrypt HTTPS when `SERVER_NAME` is set to your domain) and `api` (Python 3.12 FastAPI + SQLite WAL + `models/manifest.json`) on `newslens_internal` bridge network with `newslens_data` persistent volume.
     - Periodic ingestion can be scheduled cleanly via host `cron` or `systemd` timer calling `POST /api/v1/ingestion/refresh` with `X-Admin-Key`.
2. **Why Ephemeral Serverless / Free PaaS Containers (`vercel.json`, Render Free) Are Rejected Without PostgreSQL:**
   - `src/storage/database.py` uses `sqlite3` directly. Deploying the backend to ephemeral serverless or sleeping PaaS containers without persistent disks will lose ingested articles, provider state, and FTS5 indexes on every restart/redeploy.

---

## 3. Exact Blocked Step & Manual Go-Live Instructions

To transition from **C. LOCALLY VERIFIED** to **A. LIVE AND VERIFIED**:

1. **Provision a Persistent Linux Host** (e.g., an Always-Free VM with Docker Engine + Docker Compose v2 and ports `80`/`443` open, DNS `A` record pointing `your-domain.example` to the host IP).
2. **Clone & Configure Secrets on the Host (never commit `.env`):**
   ```bash
   git clone https://github.com/Sarvadnya07/NewsLens.git
   cd NewsLens
   cp .env.production.example .env
   # Edit .env:
   #   APP_ENV=production
   #   APP_DEBUG=false
   #   ADMIN_API_KEY=<generate >=32-char random secret>
   #   REQUIRE_ADMIN_AUTH_FOR_INGESTION=true
   #   REQUIRE_ADMIN_AUTH_IN_DEV=true
   #   ALLOW_UNAUTHENTICATED_ADMIN_IN_DEV=false
   #   SERVER_NAME=your-domain.example
   ```
3. **Launch Production Stack:**
   ```bash
   docker compose up -d --build
   ```
4. **Configure Periodic Ingestion (Cron example, every 6 hours):**
   ```cron
   0 */6 * * * curl -fsS -X POST -H "X-Admin-Key: $ADMIN_API_KEY" -H "Content-Type: application/json" -d '{"source_type":"rss"}' https://your-domain.example/api/v1/ingestion/refresh >/dev/null
   ```
5. **Run Live Verification & Security Checks:**
   ```bash
   python3 scripts/smoke_test.py --base-url https://your-domain.example
   ```
   Verify `/api/v1/health/ready` returns `200`, unauthenticated `POST /api/v1/ingestion/refresh` returns `401`, and `https://your-domain.example` loads with valid TLS and zero console errors.
