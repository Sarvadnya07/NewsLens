# NewsLens 2.0 — Production Architecture

## 1. Recommended Topology (Single-Instance Containerized Deployment)

NewsLens uses SQLite in WAL mode as its primary datastore. Because SQLite supports only one writer at a time on local durable storage (not ephemeral serverless filesystems), the supported production topology is a single-instance containerized deployment:

- **`web` (`frontend/Dockerfile`, Caddy 2.9 Alpine):** Serves the compiled React 19 + TypeScript static SPA (`dist/`) and reverse-proxies `/api/*` to the internal `api` service with automatic TLS when `SERVER_NAME` is set to a public domain.
- **`api` (`Dockerfile`, Python 3.12 Slim, non-root `appuser` UID 10001):** Runs `uvicorn backend.main:app` on port `8000` inside the isolated `newslens_internal` bridge network (never exposed directly to host ports).
- **Persistent Storage (`newslens_data` volume -> `/app/data`):** Holds `newslens.db`, `-wal`, `-shm`, `fact_checks.json`, and online backups (`/app/data/backups`).
- **ML Artifacts (`/app/models`):** Read-only packaged artifacts (`classifier.joblib`, `tfidf_vectorizer.joblib`, `evaluation_metrics.json`, `manifest.json`) verified by SHA-256 at startup.

## 2. Hosting Compatibility Notes

- **Docker Compose / VM / Single-Node Container Host:** Fully supported (`compose.yaml`).
- **Serverless / Multi-Replica Auto-Scaling (e.g., Vercel Functions without external DB):** **Not recommended for stateful ingestion/SQLite writes** because serverless filesystems are ephemeral and SQLite WAL cannot coordinate across independent container filesystems. `vercel.json` exists for static/API routing experiments, not persistent SQLite production workloads.
