# NewsLens 2.0 — Production Readiness Scorecard

| Domain | Status | Evidence |
| :--- | :--- | :--- |
| **Build & Reproducibility** | **PASS** | `.python-version`, `.nvmrc`, `requirements-lock.txt`, `pnpm-lock.yaml`, `tsc -b && vite build` clean. |
| **Security & Auth** | **PASS** | Fail-closed prod config, `X-Admin-Key` HMAC auth, SSRF pinned transport, SHA-256 ML manifest, 0 Bandit Medium/High, 0 `pip-audit` CVEs. |
| **Database & Persistence** | **PASS** | SQLite WAL, 6 migrations, FTS5 sync triggers, online backup & restore verified in clean-room simulation. |
| **Intelligence & ML** | **PASS** | Honest LIAR domain-shift disclaimers, deterministic graph deduplication, BM25Plus + FTS5 evidence retrieval. |
| **Frontend & E2E** | **PASS** | `oxlint` 0 warnings/errors, `vitest` 28/28, `playwright` 30/30 across desktop & mobile viewports. |
| **Container & Live Hosting** | **CONDITIONAL** | `Dockerfile` manifest fix applied and local production `uvicorn` simulation passed; live Docker Compose build & external provider keys not executed locally. |
