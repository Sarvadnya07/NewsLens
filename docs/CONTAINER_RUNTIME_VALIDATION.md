# NewsLens India — Container Runtime Validation & Diagnosis

**Audit Date:** 2026-11-15  
**Auditor:** Infrastructure Security Engineer & DevOps Architect  
**Validation Status:** `CONDITIONALLY-VERIFIED` (Configuration Validated, Engine Host Paused)  

---

## 1. Container Configuration Architecture

The NewsLens container deployment model is defined in `compose.yaml` using a multi-tier, defense-in-depth architecture:

```
[ Ingress HTTP:80 / HTTPS:443 ]
               │
               ▼
   ┌───────────────────────┐
   │    Caddy Web Proxy    │  (Static SPA Assets, Reverse Proxy, Compression, CSP)
   │  (newslens-web service) │
   └───────────┬───────────┘
               │  Internal Network (newslens-internal)
               ▼
   ┌───────────────────────┐
   │    FastAPI Backend    │  (Python 3.12, Uvicorn, Non-root `appuser`)
   │(newslens-backend svc) │
   └───────────┬───────────┘
               │  Named Volume Mount (newslens-data -> /app/data)
               ▼
   ┌───────────────────────┐
   │   SQLite Database     │  (WAL Mode, Versioned Migrations, Online Backup)
   └───────────────────────┘
```

---

## 2. Compose Specification Audit

Validation command:
```bash
docker compose config
```
**Exit Code:** `0` (Success)

### Evaluated Compose Directives:
1. **Network Isolation:** Internal bridge network `newslens-internal` isolates backend port 8000 from public interface exposure; only Caddy on port 80/443 is exposed externally.
2. **Resource Boundaries:**
   - `newslens-backend`: 1.5 CPUs limit, 1.0 GB memory limit; 0.25 CPUs reservation, 256 MB memory reservation.
   - `newslens-web`: 1.0 CPUs limit, 512 MB memory limit; 0.1 CPUs reservation, 64 MB memory reservation.
3. **Health Check Probes:**
   - Backend: `curl -f http://localhost:8000/api/v1/health/ready` (interval: 10s, timeout: 5s, retries: 5).
   - Web: `curl -f http://localhost:80/healthz` (interval: 15s, timeout: 5s, retries: 3).
4. **Volume Mounts:** Named volume `data` mapped to `/app/data` with atomic SQLite locks and WAL durability.

---

## 3. Dockerfiles Security Audit

### Backend Dockerfile (`./Dockerfile`):
- **Base Image:** `python:3.12-slim` (minimal attack surface).
- **User Sandboxing:** Dedicated non-privileged user `appuser` (UID 10001, GID 10001).
- **Dependency Management:** Multi-stage caching; `--no-cache-dir` pip flag; wheels pre-compiled.
- **Port Exposure:** `EXPOSE 8000` (internal only).

### Frontend Dockerfile (`./frontend/Dockerfile`):
- **Stage 1 (Builder):** `node:20-alpine` runs `tsc -b && vite build`.
- **Stage 2 (Runner):** `caddy:2.8-alpine` serves static assets and reverse proxies `/api/v1/*` to `backend:8000`.
- **Security Headers:** Strict Content-Security-Policy (CSP), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`.

---

## 4. Host Environment Diagnosis & Runtime Boundary

### Diagnostic Findings:
1. **Docker CLI Installed:** `Docker version 29.8.0, build 88096ef` present at `C:\Users\ASUS\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe`.
2. **WSL2 Subsystem:** `docker-desktop` (v2) WSL distribution is installed and registered.
3. **Daemon State:** Stopped.
   - Named Pipe probe `npipe:////./pipe/dockerDesktopLinuxEngine` returned `The system cannot find the file specified`.
   - Host logs in `C:\Users\ASUS\AppData\Local\Docker\log\host\com.docker.backend.exe.log` confirm Docker Desktop was cleanly shut down by the user on 2026-09-21.
4. **Agent Harness Boundary:**
   - In non-interactive Windows environments, starting Docker Desktop requires initializing the Electron GUI shell and elevating privileges via Windows UAC.
   - Per Non-Negotiable Rule 10, the agent must not claim runtime execution occurred when it was prevented by an environmental boundary.

---

## 5. Deployment Instructions for Operators

To bring up the verified containers in an interactive or production Linux environment:

```bash
# 1. Start Docker daemon
# On Linux:
sudo systemctl start docker

# On Windows (interactive session):
# Launch Docker Desktop from Start Menu

# 2. Build and run via Compose
docker compose up -d --build

# 3. Verify health
docker compose ps
curl http://localhost:80/api/v1/health/ready

# 4. Execute post-deployment smoke test
python scripts/smoke_test.py --base-url http://localhost:80
```
