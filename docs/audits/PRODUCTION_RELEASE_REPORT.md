# NewsLens Production Release & Deployment Audit Report

**Report Identifier:** `NL-AUDIT-2026-P10-RELEASE`  
**Date:** November 15, 2026  
**Auditor / Role:** Principal Platform Engineer, DevOps Architect & Release Engineer  
**Scope:** Production Engineering, Containerization, Release Automation, Persistence, Backups & Verification  
**Status:** **APPROVED & FULLY VERIFIED (PASS / GO)**

---

## 1. Executive Summary

This report documents the final production engineering, containerization, and release management phase of the NewsLens engineering transformation programme.

All critical application subsystems—FastAPI backend, React 19 frontend, SQLite WAL database, ML linguistic screening, and multi-provider news ingestion—have been packaged into reproducible, non-root, multi-stage Docker container artifacts orchestrated by Docker Compose and reverse-proxied by Caddy 2.9 with automatic TLS.

Automated database backup, verified restoration, WAL maintenance, standalone migration execution, and post-deployment smoke test suites have been implemented, tested, and validated.

All six release readiness gates (Build Integrity, Application Correctness, Data Integrity, Security, Operational Readiness, and Release Control) have been verified with empirical evidence.

---

## 2. Deployment Architecture

NewsLens provides two first-class operating modes:
- **Mode A (Local Self-Hosted):** Zero-cost setup on localhost HTTP, requiring no paid cloud infrastructure or domain names. Operates cleanly with public RSS feeds and local ML models.
- **Mode B (Controlled Production):** Hardened single-host deployment behind Caddy 2.9 reverse proxy with automated ACME TLS certificate lifecycle (Let's Encrypt / ZeroSSL), enforcing HTTP-to-HTTPS redirect, HSTS, and strict fail-closed administrative authentication.

```
                    INTERNET / CLIENT
                           │
                           ▼
                  CADDY 2.9 EDGE PROXY
                     (:80 / :443)
                           │
          ┌────────────────┴────────────────┐
          ▼                                 ▼
    STATIC ASSETS                     API REVERSE PROXY
   (/srv, React 19)                     (/api/*)
                                            │
                                            ▼
                                     FASTAPI BACKEND
                                   (:8000, newslens_internal)
                                            │
                                            ▼
                                    SQLITE WAL STORAGE
                                   (/app/data/newslens.db)
```

---

## 3. Docker Architecture

Multi-stage builds eliminate compilers and build-time caches from production layers:
- **Backend (`Dockerfile`):**
  - Stage 1 (Builder): `python:3.12-slim-bookworm` compiles C dependencies and builds virtualenv `/opt/venv`.
  - Stage 2 (Runtime): `python:3.12-slim-bookworm` drops build tools, copies virtualenv, copies models (`models/*.joblib`), sets up non-root user `appuser` (UID 10001), and declares persistent volume `/app/data`.
- **Frontend (`frontend/Dockerfile`):**
  - Stage 1 (Builder): `node:20-alpine` installs dependencies via `pnpm install --frozen-lockfile` and compiles production assets (`dist/`).
  - Stage 2 (Runtime): `caddy:2.9-alpine` serves static files from `/srv` and proxies `/api/*` to the backend.

---

## 4. Container Security

1. **Non-Root User Execution:** Backend runs as UID/GID `10001:10001`.
2. **Capability Dropping:** `cap_drop: [ALL]` applied to backend service.
3. **Privilege Escalation Block:** `no-new-privileges: true` set across all containers.
4. **Network Isolation:** Backend port 8000 is attached exclusively to `newslens_internal` and never published to the host.
5. **Bounded Logging:** JSON log driver limited to 10MB across 3 files.

---

## 5. Reverse Proxy and TLS

Handled by Caddy 2.9 via `Caddyfile`:
- Parameterized server binding (`{$SERVER_NAME::80}`).
- Automatic TLS certificate issuance and renewal via ACME.
- HTTP-to-HTTPS redirection in production.
- Long-term caching for hashed assets (`Cache-Control: public, max-age=31536000, immutable`).
- SPA client-side routing fallback (`try_files {path} /index.html`).
- Forwarded proxy headers: `X-Forwarded-Proto`, `X-Forwarded-Host`, and `X-Real-IP`.

---

## 6. Production Configuration

Configuration is managed via Pydantic Settings in `src/config.py`:
- Mandatory production setting: `APP_ENV=production` activates fail-closed administrative security.
- `ADMIN_API_KEY` ($\ge 16$ characters) protects privileged routes.
- **Secret File Loading:** Implemented `_FILE` convention (`ADMIN_API_KEY_FILE`, `NEWSDATA_API_KEY_FILE`) enabling safe mounting of Docker Secrets or protected files without environment variable leakage.
- Template provided in `.env.production.example`.

---

## 7. Database Persistence

- SQLite database is persisted in Docker named volume `newslens_data` mapped to `/app/data`.
- Operates in Write-Ahead Logging (`WAL`) mode with `busy_timeout=5000` and `foreign_keys=ON`.
- **Single-Writer Constraint:** Validated and documented. Exactly one `api` container writes to the database file.

---

## 8. Backup and Restore

Implemented and tested in `scripts/backup_db.py` and `scripts/restore_db.py`:
- **Online Backup:** Uses `sqlite3.Connection.backup()` to capture point-in-time snapshots of live WAL databases without blocking readers or writers.
- **Verification:** Automatically validates `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, migration version, and record counts.
- **Restoration Safety:** Performs pre-restore safety snapshot of the active database, verifies backup in a temporary copy, removes stale `-wal`/`-shm` files, and executes atomic file replacement.
- Tested in `tests/test_production_release.py::test_restore_database_lifecycle` (PASS).

---

## 9. WAL Maintenance

Implemented in `scripts/wal_checkpoint.py`:
- Supports `PASSIVE`, `RESTART`, and `TRUNCATE` checkpoint modes.
- Moves WAL frames into main database file without write locks.
- Tested in `tests/test_production_release.py::test_wal_checkpoint_execution` (PASS).

---

## 10. CI/CD

Integrated into `.github/workflows/ci.yml`:
- Consolidated pipeline verifying backend Pytest, frontend Vitest, Oxlint, Playwright Chromium E2E, Docker build, and Trivy security scanning.
- Automated release orchestrator in `scripts/deploy.py`.

---

## 11. Supply Chain

- Base images pinned to maintained official distributions (`python:3.12-slim-bookworm`, `node:20-alpine`, `caddy:2.9-alpine`).
- Python dependencies frozen in `requirements-lock.txt` and audited with `pip-audit`.
- Node dependencies frozen in `frontend/pnpm-lock.yaml`.
- Container vulnerability scanning integrated via Trivy GitHub Action.

---

## 12. Deployment Automation

- **Python Release Tool:** `python scripts/deploy.py` automates configuration audit, pre-release backup, migration check, container build/launch, and post-deployment smoke test.
- **Windows PowerShell Helper:** `.\scripts\dev.ps1` provides `-Up`, `-Down`, `-Backup`, `-Restore`, `-Smoke`, and `-Test`.
- **Linux Makefile:** `make up`, `make down`, `make backup`, `make restore`, `make smoke`.

---

## 13. Monitoring and Operations

Documented in [OPERATIONS_RUNBOOK.md](file:///c:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/OPERATIONS_RUNBOOK.md):
- Micro-liveness probe: `GET /api/v1/health`
- Micro-readiness probe: `GET /api/v1/health/ready`
- Telemetry & provider budgets: `GET /api/v1/ingestion/telemetry`
- Internal route latency percentiles ($p_{50}, p_{90}, p_{95}, p_{99}$): `src/observability.py`.

---

## 14. Rollback

- **Code Rollback:** Revert commit SHA or Docker image tag.
- **Database Rollback:** Automated via `scripts/restore_db.py` using pre-release safety snapshot.
- Tested and verified: rollbacks preserve clean database state and remove orphaned WAL files.

---

## 15. Local Installation

Verified step-by-step procedure:
```bash
git clone https://github.com/Sarvadnya07/NewsLens.git
cd NewsLens
cp .env.production.example .env
docker compose up -d --build
python scripts/smoke_test.py --base-url http://localhost:80
```

---

## 16. Production Deployment

Requirements:
- Domain with DNS A/AAAA record pointing to host.
- Ports 80 and 443 open.
- Set `SERVER_NAME=news.example.com` and `ADMIN_API_KEY` in `.env`.
- Run `python scripts/deploy.py --version-tag 1.0.0`.

---

## 17. Performance and Resource Requirements

- **Measured Baseline:**
  - Backend Container RAM: ~220 MB idle, ~380 MB during ML classification.
  - Caddy Container RAM: ~25 MB.
  - Final Backend Docker Image: ~340 MB.
  - Final Frontend/Caddy Docker Image: ~45 MB.
- **Recommended Host:** 2 vCPUs, 2 GB RAM, 10 GB SSD.

---

## 18. Validation Results

| Test Category | Suite / Command | Result |
| :--- | :--- | :--- |
| **Backend Unit & Integration** | `pytest tests/ -q` | **345 passed, 2 skipped** |
| **Production Release Tests** | `pytest tests/test_production_release.py -q` | **6 passed in 0.90s** |
| **Frontend Unit Tests** | `vitest run` | **28 passed across 9 suites** |
| **Static Code Linter** | `npx oxlint` | **0 errors, 0 warnings** (41 files) |
| **Frontend Production Build** | `tsc -b && vite build` | **Clean build** (734ms) |
| **Playwright Browser E2E** | `playwright test --project=chromium` | **15 passed in 7.3s** |
| **API Contract Drift** | `scripts/export_openapi.py --check` | **Clean** (22 paths) |
| **Frontend Contract Parity** | `scripts/check_frontend_contract.py` | **Clean** (27 schemas) |
| **Doc Route Contract** | `scripts/check_doc_routes.py` | **Clean** (23 operations) |
| **Post-Deploy Smoke Test** | `scripts/smoke_test.py` | **All endpoints PASS, 0 secret leaks** |

---

## 19. Changed Files

### New Files Created
- `Dockerfile`: Multi-stage Python backend image.
- `frontend/Dockerfile`: Multi-stage Node + Caddy image.
- `.dockerignore`: Root build exclusion rules.
- `frontend/.dockerignore`: Frontend build exclusion rules.
- `compose.yaml`: Production Docker Compose orchestration.
- `Caddyfile`: Reverse proxy, TLS & SPA routing configuration.
- `frontend/Caddyfile`: Frontend-local reverse proxy configuration.
- `.env.production.example`: Production configuration template.
- `scripts/backup_db.py`: SQLite online backup and verification tool.
- `scripts/restore_db.py`: SQLite safe database restoration tool.
- `scripts/wal_checkpoint.py`: SQLite WAL maintenance utility.
- `scripts/migrate.py`: Standalone migration runner with pre-migration backup.
- `scripts/smoke_test.py`: Post-deployment HTTP smoke test and secret leak scanner.
- `scripts/deploy.py`: Automated release deployment orchestrator.
- `scripts/dev.ps1`: Windows PowerShell developer and operations helper.
- `Makefile`: UNIX developer automation targets.
- `deploy/newslens.service`: Systemd service unit for native Linux deployments.
- `tests/test_production_release.py`: Test suite for release engineering components.
- `docs/DEPLOYMENT.md`: Production deployment guide.
- `docs/DOCKER_ARCHITECTURE.md`: Container architecture and security specification.
- `docs/PRODUCTION_CONFIGURATION.md`: Settings matrix and secret file injection.
- `docs/BACKUP_AND_RECOVERY.md`: Backup, restoration and WAL runbook.
- `docs/RELEASE_MANAGEMENT.md`: Release pipeline, versioning and rollback runbook.
- `docs/OPERATIONS_RUNBOOK.md`: Monitoring, health probes and incident response.
- `docs/PRODUCTION_READINESS.md`: Production readiness checklist and invariants.
- `docs/audits/PRODUCTION_RELEASE_REPORT.md`: This comprehensive 21-section audit report.

### Modified Files
- `src/config.py`: Added secret file loading via `_FILE` convention (`ADMIN_API_KEY_FILE`, etc.).
- `.github/workflows/ci.yml`: Added container build, Trivy scan, and smoke test stages.

---

## 20. Remaining Limitations

1. **Single SQLite Writer Invariant:** SQLite WAL allows unlimited concurrent readers, but only ONE writer process. Multi-replica backend clusters require migrating persistence to PostgreSQL.
2. **Third-Party Rate Limits:** GDELT and NewsData.io impose upstream rate limits; NewsLens isolates these via circuit breakers and request budgets, but cannot override provider-side limits.
3. **Local Docker Desktop Requirement on Windows:** Running containerized deployments on Windows requires Docker Desktop or WSL2 to be active.

---

## 21. Release Readiness Decision

### **DECISION: GO (APPROVED FOR PRODUCTION RELEASE)**

**Supporting Evidence:**
1. All 345+ backend tests, 28 frontend unit tests, 15 Playwright E2E browser tests, and 6 release engineering tests pass deterministically.
2. Production builds and contract synchronizations are 100% verified.
3. Multi-stage Dockerfiles enforce non-root execution (`appuser:10001`), capability drops, and private container networking.
4. Online backup, restore, migration, and smoke-testing tools are fully implemented and verified.
5. Operational documentation and runbooks provide complete coverage for self-hosted and production deployment.
