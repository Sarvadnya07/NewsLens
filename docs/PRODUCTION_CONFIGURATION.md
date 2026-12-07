# NewsLens Production Configuration & Secret Management

## 1. Configuration Resolution Principles

NewsLens resolves configuration using Pydantic Settings with defensive defaults:
1. Environment variables take precedence.
2. The `_FILE` convention (`ADMIN_API_KEY_FILE`, `NEWSDATA_API_KEY_FILE`) allows mounting Docker Secrets or Kubernetes Secret volumes without exposing credentials in environment strings.
3. Fallback to `.env` file in the working directory.
4. Hardcoded safe defaults (e.g. `APP_DEBUG=false`).

---

## 2. Configuration Settings Matrix

| Variable | Type | Default | Required in Production? | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `APP_ENV` | `string` | `development` | Recommended (`production`) | Triggers strict fail-closed security rules |
| `APP_DEBUG` | `bool` | `false` | **NO (must be false)** | Disables debug stack traces |
| `ADMIN_API_KEY` | `string` | `None` | **YES** ($\ge 16$ chars) | Required for `/test` & `/refresh` endpoints |
| `ADMIN_API_KEY_FILE` | `string` | `None` | Optional (replaces key) | Path to secret file containing admin key |
| `SERVER_NAME` | `string` | `:80` | Yes for HTTPS | Domain name for automatic Caddy ACME cert |
| `PORT` | `int` | `80` | Yes | External HTTP port |
| `SSL_PORT` | `int` | `443` | Yes | External HTTPS port |
| `NEWSLENS_DB_PATH` | `string` | `data/newslens.db` | Yes (`/app/data/newslens.db`) | Path to persistent SQLite database |
| `NEWSDATA_ENABLED` | `bool` | `true` | Optional | Toggles NewsData.io integration |
| `NEWSDATA_API_KEY` | `string` | `None` | Optional | NewsData.io API credential |
| `GDELT_ENABLED` | `bool` | `true` | Optional | Toggles GDELT 2.0 integration |
| `GDELT_MIN_INTERVAL_SECONDS`| `float` | `5.0` | Optional | Mandatory inter-request politeness pacing |
| `PIB_ENABLED` | `bool` | `true` | Optional | Official Press Information Bureau feed |
| `ABP_RSS_ENABLED` | `bool` | `true` | Optional | Regional ABP News RSS feed |
| `AMAR_UJALA_RSS_ENABLED` | `bool` | `true` | Optional | Regional Amar Ujala RSS feed |

---

## 3. Secret Injection Strategies

### Strategy A: Docker Compose Protected Environment
Store credentials in a restricted-permission `.env` file on the deployment host:
```bash
chmod 600 .env
```

### Strategy B: Docker Secrets with `_FILE` Loading
For hardened production deployments, mount read-only secret files into `/run/secrets/`:
```yaml
services:
  api:
    environment:
      - ADMIN_API_KEY_FILE=/run/secrets/admin_api_key
      - NEWSDATA_API_KEY_FILE=/run/secrets/newsdata_key
    secrets:
      - admin_api_key
      - newsdata_key

secrets:
  admin_api_key:
    file: ./secrets/admin_api_key.txt
  newsdata_key:
    file: ./secrets/newsdata_key.txt
```

---

## 4. Secret Rotation Runbook

To rotate `ADMIN_API_KEY`:
1. Generate a new cryptographically random secret ($\ge 16$ characters):
   ```bash
   python -c "import secrets; print(secrets.token_hex(24))"
   ```
2. Update the `.env` or secret file on the host.
3. Restart the API service gracefully:
   ```bash
   docker compose up -d api
   ```
4. Verify readiness:
   ```bash
   curl -f http://localhost/api/v1/health/ready
   ```
