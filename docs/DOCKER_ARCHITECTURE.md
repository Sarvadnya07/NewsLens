# NewsLens Docker Architecture & Image Hardening

## 1. Multi-Stage Build Specifications

NewsLens utilizes hardened multi-stage Docker builds to eliminate build-time compilers and reduce the production attack surface.

### 1.1 Backend Image (`Dockerfile`)
- **Stage 1 (Builder):** `python:3.12-slim-bookworm`
  - Installs compilation dependencies (`gcc`, `g++`, `libffi-dev`).
  - Installs pinned production dependencies from `requirements.txt` into an isolated virtual environment (`/opt/venv`).
- **Stage 2 (Runtime):** `python:3.12-slim-bookworm`
  - Drops build compilers and toolchains completely.
  - Copies solely `/opt/venv` and necessary application directories (`backend/`, `src/`, `scripts/`, `models/`).
  - Bundles lightweight offline ML model artifacts directly: `classifier.joblib` (80 KB) and `tfidf_vectorizer.joblib` (387 KB).
  - Creates dedicated unprivileged user: `appuser` (UID 10001) / `appgroup` (GID 10001).
  - Switches to `USER appuser:appgroup` before running application.
  - Native healthcheck: `curl -f http://localhost:8000/api/v1/health`.

### 1.2 Frontend & Web Proxy Image (`frontend/Dockerfile`)
- **Stage 1 (Builder):** `node:20-alpine`
  - Uses frozen lockfile install via `pnpm install --frozen-lockfile`.
  - Compiles TypeScript and builds production distribution (`dist/`) in under 1 second.
- **Stage 2 (Runtime):** `caddy:2.9-alpine`
  - Copies compiled static assets into `/srv`.
  - Configures reverse proxy rules and SPA fallbacks via `/etc/caddy/Caddyfile`.
  - Native healthcheck: `wget --spider http://localhost/`.

---

## 2. Container Security Hardening Matrix

| Security Control | Backend (`api`) | Frontend / Proxy (`web`) | Rationale |
| :--- | :--- | :--- | :--- |
| **User Identity** | Non-root (`10001:10001`) | `caddy` unprivileged | Prevents container breakout to host root |
| **Linux Capabilities** | `cap_drop: [ALL]` | Minimal default | Eliminates arbitrary kernel manipulation |
| **Privilege Escalation**| `no-new-privileges: true` | `no-new-privileges: true` | Blocks SUID binary execution |
| **Network Exposure** | Internal network only | Public :80 / :443 | Backend port 8000 is never exposed to host |
| **Resource Limits** | 2.0 CPUs, 1024 MB RAM | 1.0 CPU, 256 MB RAM | Prevents runaway DoS or OOM crashes |
| **Log Rotation** | JSON-file (10MB max, 3 files)| JSON-file (10MB max, 3 files)| Bounded disk utilization |

---

## 3. Storage Persistence & Permissions

SQLite operates in Write-Ahead Logging (`WAL`) mode, creating auxiliary `-wal` and `-shm` shared memory files beside `newslens.db`.

```
/app/data/
├── newslens.db          (POSIX 0644, owned by appuser:appgroup)
├── newslens.db-wal      (Temporary WAL log)
├── newslens.db-shm      (Temporary shared memory index)
├── fact_checks.json     (Seed ClaimReview dataset)
└── backups/             (Timestamped online backup archives)
```

### Single-Writer Invariant
> [!CAUTION]
> Do NOT scale the `api` service horizontally (`replicas > 1`) on top of a single SQLite database file. Multiple containerized processes attempting concurrent writes to a shared network mount (NFS/CIFS) can cause WAL corruption and locking timeouts. Always run exactly one writer instance.

---

## 4. Build & Scan Commands

```bash
# Build images locally
docker compose build

# Scan backend image with Trivy
trivy image --severity HIGH,CRITICAL newslens-backend:ci

# Inspect non-root user execution
docker run --rm newslens-backend:ci id
# Output: uid=10001(appuser) gid=10001(appgroup)
```
