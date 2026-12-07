# NewsLens Release Management & CI/CD Pipeline

## 1. Release Lifecycle & Quality Gates

NewsLens adheres to semantic versioning (`vMAJOR.MINOR.PATCH`). Releases require passing through 7 sequential quality gates before deployment authorization:

```mermaid
flowchart LR
    G1[Gate 1: Code Lint & Security SAST] --> G2[Gate 2: Contract Parity]
    G2 --> G3[Gate 3: Pytest & Invariants]
    G3 --> G4[Gate 4: Vitest & Oxlint]
    G4 --> G5[Gate 5: Playwright E2E]
    G5 --> G6[Gate 6: Container Build & Trivy Scan]
    G6 --> G7[Gate 7: Automated Release Smoke Test]
```

### Gate Definitions
1. **Gate 1 (Lint & SAST):** `ruff check`, `bandit`, and `pip-audit` report zero critical vulnerabilities.
2. **Gate 2 (Contract Parity):** `export_openapi.py --check`, `check_frontend_contract.py`, and `check_doc_routes.py` pass cleanly.
3. **Gate 3 (Backend Invariants):** 345+ Pytest unit, invariant, and performance tests pass.
4. **Gate 4 (Frontend Quality):** 28 Vitest unit tests pass and `pnpm run build` bundles without error.
5. **Gate 5 (Browser E2E):** 15 Playwright browser tests pass across 8 user journeys and 7 responsive form factors.
6. **Gate 6 (Container Scan):** Docker images build cleanly as non-root; Trivy scans detect 0 unmitigated Critical CVEs.
7. **Gate 7 (Post-Deploy Smoke):** `scripts/smoke_test.py` validates all API probes and confirms 0 secret leaks.

---

## 2. Automated Release Workflow (`scripts/deploy.py`)

NewsLens provides a release orchestrator that automates the deployment:

```bash
python scripts/deploy.py --version-tag 1.0.0 --base-url http://localhost:80
```

### Steps Performed by `deploy.py`
1. Validates configuration.
2. Creates pre-release SQLite safety snapshot in `data/backups/`.
3. Runs standalone migration runner (`scripts/migrate.py`) to verify schema compatibility.
4. Builds production images via `docker compose build`.
5. Starts containers via `docker compose up -d`.
6. Waits for containers to become healthy.
7. Runs `scripts/smoke_test.py` against active deployment.
8. Records release status and timestamp in `data/releases.json`.
9. **Automatic Rollback:** If smoke tests fail, services are immediately stopped and the pre-release state is restored.

---

## 3. Rollback Procedure

If an operational regression is detected post-deployment:
1. Revert container image to previous tag or commit SHA:
   ```bash
   docker compose down
   git checkout <PREVIOUS_STABLE_COMMIT_OR_TAG>
   docker compose up -d --build
   ```
2. If schema changes occurred, restore the pre-release database snapshot:
   ```bash
   python scripts/restore_db.py data/backups/prerestore_safety_<TIMESTAMP>.db
   ```
3. Run post-rollback smoke tests:
   ```bash
   python scripts/smoke_test.py
   ```
