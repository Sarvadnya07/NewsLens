# NewsLens 2.0 — Environment Variables Reference

| Variable | Required in Production | Default | Description |
| :--- | :--- | :--- | :--- |
| `APP_ENV` | Yes | `development` | Must be `production` (valid: `development`, `test`, `staging`, `production`). |
| `APP_DEBUG` | Yes | `false` | Must be `false` in production (enforced at startup). |
| `ADMIN_API_KEY` | Yes (or `*_FILE`) | `None` | Minimum 16 chars; required for `/api/v1/integrations/*/test`, `refresh`, and `/api/v1/ingestion/refresh`. |
| `REQUIRE_ADMIN_AUTH_FOR_INGESTION` | Recommended `true` | `false` | Enforces `X-Admin-Key` on ingestion endpoints. |
| `REQUIRE_ADMIN_AUTH_IN_DEV` | Recommended `true` | `false` | Disables localhost bypass in non-production environments. |
| `ALLOW_UNAUTHENTICATED_ADMIN_IN_DEV` | Recommended `false` | `true` | Controls localhost dev bypass. |
| `CORS_ORIGINS` | Yes | localhost origins | Must not contain `*` in production. |
| `NEWSLENS_DB_PATH` | Yes | `data/newslens.db` | Path to persistent SQLite database file. |
| `NEWSLENS_FACT_CHECKS_PATH` | Yes | `data/fact_checks.json` | Path to fact-check claims JSON corpus. |
| `NEWSDATA_ENABLED` / `NEWSDATA_API_KEY` | Optional | `true` / `None` | NewsData.io provider toggle and credential. |
| `GDELT_ENABLED` | Optional | `true` | GDELT 2.0 DOC API toggle (no key required). |
| `PIB_ENABLED` / `ABP_RSS_ENABLED` / `AMAR_UJALA_RSS_ENABLED` | Optional | `true` | Official and regional RSS feeds. |
| `SERVER_NAME` | Docker/Caddy | `:80` | Domain name for automatic Caddy TLS or `:80`. |
