# Production deployment guide

This is the supported self-hosted deployment for a persistent NewsLens instance.
It runs the FastAPI service and React SPA in separate containers, places Caddy at
the public edge, and keeps SQLite on a named persistent Docker volume.

## What the stack provides

- **API container:** Python 3.12, ML artifacts built from the tracked LIAR TSVs,
  non-root runtime user, read-only container root, and `/tmp` scratch space.
- **Web container:** Node 24 build, Caddy static hosting, SPA fallback, and
  same-origin reverse proxying of `/api/*` to the API container.
- **Persistent data:** `newslens_data` holds SQLite and its WAL files;
  `newslens_backups` holds local backup snapshots; `caddy_data` and
  `caddy_config` retain TLS certificates and Caddy state.
- **Network boundary:** only Caddy publishes host ports. The API port is
  reachable only on the private Compose network.

The API intentionally runs with one Uvicorn worker. Its refresh single-flight
guard, rate limiter, and short-lived admin-session registry are process-local;
adding workers or replicas requires moving those controls to a shared store.

## 1. Prepare the host

Install Docker Engine with the Docker Compose v2 plugin. Use a Linux server for
the recommended public deployment. Ensure the server has DNS and inbound TCP
ports 80 and 443 available when using Caddy-managed HTTPS.

From the repository root:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Generate a high-entropy admin credential:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Edit `.env` and set at least:

```dotenv
APP_ENV=production
ADMIN_API_KEY=<paste-the-generated-secret>
SITE_ADDRESS=newslens.example.com
```

Replace the example domain with a DNS name whose A/AAAA records point to this
server. Caddy will obtain and renew certificates automatically when the domain
is publicly reachable and the required ports are open. For a private LAN-only
deployment, set `SITE_ADDRESS=:80` and place it behind a trusted TLS terminator
before entering the admin credential. Do not send the key over plain public HTTP.

Add provider API keys only for integrations you intend to enable. Keep the
`.env` file outside source control; never place production secrets in
`VITE_*` variables, Docker build arguments, or frontend source code.

## 2. Validate, build, and start

```bash
docker compose config --quiet
docker compose build --pull
docker compose up -d
docker compose ps
```

The first API image build trains the TF-IDF/logistic-regression artifacts from
the tracked LIAR partitions. Subsequent builds can use Docker's layer cache
unless the runtime requirements, training source, dataset, or documentation
inputs change.

Inspect startup and readiness:

```bash
docker compose logs --tail=150 api
docker compose logs --tail=100 web
docker compose exec api python -c "from urllib.request import urlopen; print(urlopen('http://127.0.0.1:8000/api/v1/health/ready').read().decode())"
```

Open the domain configured in `SITE_ADDRESS`. The frontend and API share the
same origin; the browser calls `/api/v1` and Caddy proxies those requests
internally to the API container.

## 3. Administrative access

The API requires a server-side `ADMIN_API_KEY` in production. The Integrations
workspace exchanges that key once over HTTPS for a random **15-minute**
in-memory admin session token. The long-lived key is not stored in the browser
or sent with normal provider actions. The temporary token is used only for
privileged requests and is revoked when the operator selects **Lock**.

Sessions are stored in process memory and are invalidated on API container
restart. This is deliberate for the single-container deployment. Protect the
domain and operator browser with appropriate access controls; the session flow
is not a replacement for user accounts, SSO, or an identity-aware proxy.

## 4. Back up the database

Create a consistent SQLite snapshot using the SQLite backup API; this includes
committed WAL data and does not copy a live database file blindly:

```bash
docker compose exec api python scripts/database_maintenance.py backup --output /backups/newslens-manual.sqlite3
docker compose exec api python scripts/database_maintenance.py verify --input /backups/newslens-manual.sqlite3
```

Copy a backup out of the Docker volume and store it off-host:

```bash
mkdir -p backups
docker compose cp api:/backups/newslens-manual.sqlite3 ./backups/newslens-manual.sqlite3
```

A named Docker volume on the same server is not a disaster-recovery backup.
Keep encrypted copies in an independent storage account or backup system and
test restores regularly.

## 5. Restore a database backup

**Stop the API first.** Restoring while SQLite has an active writer can corrupt
the operational workflow or cause the old WAL to be replayed against the new
database.

```bash
docker compose stop api
docker compose cp ./backups/newslens-manual.sqlite3 api:/backups/newslens-manual.sqlite3
docker compose run --rm --no-deps api python scripts/database_maintenance.py restore --input /backups/newslens-manual.sqlite3 --target /var/lib/newslens/newslens.db --overwrite
docker compose up -d
docker compose ps
```

The restore command verifies the incoming backup, writes an atomic replacement,
and preserves a verified pre-restore safety copy inside the persistent database
volume. After startup, the API applies any pending versioned migrations.
Re-check `/api/v1/health/ready` and inspect logs before returning traffic.

## 6. Upgrade and rollback

For a normal release:

```bash
git fetch origin
git checkout <release-tag-or-approved-commit>
docker compose build --pull
docker compose up -d
docker compose ps
```

Take and verify a database backup before upgrades that change schemas or
persistence behavior. Database migrations are forward-only; do not assume an
older image can safely use a database after a newer migration. For rollback,
restore a pre-upgrade snapshot while the API is stopped, then start the
previously approved image.

## 7. Operations

Useful commands:

```bash
docker compose ps
docker compose logs -f api
docker compose logs -f web
docker compose restart api
docker compose down
```

`docker compose down` preserves named volumes. **Do not** use
`docker compose down --volumes` unless you intentionally want to delete the
SQLite database, local backups, and Caddy certificate state.

## Deployment limits

- The local SQLite design is intended for one API container with one worker.
  It is not a multi-replica database architecture.
- The admin session and rate limiter are in-memory and reset on restart.
- The shipped LIAR model is a research screening signal with US-domain shift;
  it is not an automated factual verdict.
- Provider API quotas, credentials, and terms remain external operational
  dependencies; a healthy container does not imply every optional provider is
  configured or live.
