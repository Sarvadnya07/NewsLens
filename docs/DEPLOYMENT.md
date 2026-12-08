# NewsLens Production Deployment Guide

## 1. Operating Modes

NewsLens supports two first-class deployment architectures:

### Mode A — Local Self-Hosted Deployment (Zero-Cost, Minimal Footprint)
A lightweight setup for researchers, local analysts, and offline evaluation that requires zero cloud infrastructure, paid subscriptions, or external orchestrators.
- **Port:** Localhost HTTP (Port 80 via Docker or 8000 natively).
- **Storage:** Local SQLite WAL database on local filesystem.
- **TLS:** Disabled for loopback traffic (`auto_https off`).
- **External Providers:** Operates fully on free public RSS feeds and local models even without API keys.

### Mode B — Controlled Production Deployment (Secure Edge, Single-Host)
A hardened single-host topology exposed to authorized analysts via a public domain or secure intranet:
- **Port:** HTTP (80) redirected to HTTPS (443).
- **Edge Proxy:** Caddy 2.9 reverse proxy with automated ACME TLS certificate lifecycle (Let's Encrypt / ZeroSSL).
- **Storage:** Persistent Docker volumes mounted with strict POSIX permissions.
- **Access Control:** Privileged administrative actions (`/test`, `/refresh`, manual submissions) strictly protected by `ADMIN_API_KEY` ($\ge 16$ characters).
- **Single-Writer Guarantee:** Exactly one application writer process mounts the SQLite WAL database.

---

## 2. Deployment Architecture Topology

```mermaid
flowchart TD
    Client([Browser / Analyst]) -->|HTTP :80| Redirect[HTTP to HTTPS Redirect]
    Client -->|HTTPS :443| Caddy[Caddy 2.9 Edge Reverse Proxy]
    
    subgraph Host Isolation
        subgraph Public Ingress
            Redirect
            Caddy
        end
        
        subgraph Internal Docker Network [newslens_internal]
            Caddy -->|/api/*| FastAPI[FastAPI Backend :8000]
            Caddy -->|/*| SPA[Compiled React 19 SPA /srv]
        end
        
        subgraph Storage Layer
            FastAPI -->|WAL Mode Read/Write| DB[(newslens_data /app/data)]
            FastAPI -->|Seed Data| Seeds[fact_checks.json]
            FastAPI -->|Local ML Artifacts| Models[models/*.joblib]
        end
    end
    
    subgraph Outbound Ingestion
        FastAPI -->|HTTPS with SSRF Guard| Upstreams[GDELT, NewsData.io, RSS Feeds]
    end
```

---

## 3. Quick-Start Deployment (Mode A — Local Compose)

### Prerequisites
- Docker Engine 24.0+ and Docker Compose v2.20+
- 2 GB RAM, 2 vCPUs, 5 GB disk storage

### Steps
1. Clone the repository:
   ```bash
   git clone https://github.com/Sarvadnya07/NewsLens.git
   cd NewsLens
   ```
2. Prepare the environment file:
   ```bash
   cp .env.production.example .env
   ```
   *(Optional)* Edit `.env` to configure an `ADMIN_API_KEY` or third-party news credentials.
3. Build and launch services:
   ```bash
   docker compose up -d --build
   ```
4. Verify deployment health:
   ```bash
   python scripts/smoke_test.py --base-url http://localhost:80
   ```
5. Access NewsLens in your browser: `http://localhost`.

---

## 4. Controlled Production Setup (Mode B — HTTPS Domain)

### Prerequisites
- A registered domain name (e.g. `news.example.com`) pointing to host public IP via DNS A/AAAA records.
- Firewall opening inbound ports `80/tcp` and `443/tcp`.

### Steps
1. Configure `.env`:
   ```ini
   APP_ENV=production
   SERVER_NAME=news.example.com
   PORT=80
   SSL_PORT=443
   ADMIN_API_KEY=your_secure_random_hex_key_at_least_16_chars
   REQUIRE_ADMIN_AUTH_FOR_INGESTION=true
   ```
2. Start services:
   ```bash
   docker compose up -d --build
   ```
   Caddy will automatically provision TLS certificates via ACME and enforce HTTPS with HSTS.

---

## 5. Native Linux Systemd Deployment (Alternative to Docker)

For environments with existing systemd orchestration:
1. Create user and directories:
   ```bash
   sudo useradd -r -s /bin/false -d /var/lib/newslens newslens
   sudo mkdir -p /var/lib/newslens/data /var/lib/newslens/backups /etc/newslens
   sudo chown -R newslens:newslens /var/lib/newslens
   ```
2. Copy environment file to `/etc/newslens/newslens.env` with permissions `chmod 600`.
3. Copy systemd service file:
   ```bash
   sudo cp deploy/newslens.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now newslens
   ```
4. Check service status:
   ```bash
   sudo systemctl status newslens
   journalctl -u newslens -f
   ```
