# NewsLens 2.0 — Production Deployment Guide

## 1. Prerequisites
- Python `3.12` (`.python-version`)
- Node.js `20` (`.nvmrc`) and `pnpm` (`corepack enable`)
- Docker Engine & Docker Compose v2 (for containerized production)

## 2. Clean Local Build & Verification
```bash
# Backend
python -m pip install -r requirements.txt
python scripts/migrate.py
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# Frontend
cd frontend
pnpm install --frozen-lockfile
pnpm run build
```

## 3. Containerized Production Deployment
1. Copy `.env.production.example` to `.env`:
   ```bash
   cp .env.production.example .env
   ```
2. Populate `ADMIN_API_KEY` (minimum 16 characters, high entropy), `SERVER_NAME` (your domain for TLS or `:80` for local), and optional provider keys (`NEWSDATA_API_KEY`, etc.).
3. Launch services:
   ```bash
   docker compose up -d --build
   ```
4. Verify readiness and smoke checks:
   ```bash
   python scripts/smoke_test.py --base-url http://localhost
   ```
