# NewsLens 2.0 — Release Approval

**Release Candidate:** `NewsLens 2.0` (`release/newslens-2.0-remediation`)  
**Classification:** **B. CONDITIONALLY READY**

## Justification
All mandatory local engineering, security, database, API contract, backend (`415 passed, 4 skipped`), frontend (`28 passed` Vitest, `30 passed` Playwright), performance benchmark, and live clean-room deployment simulation gates passed after final code edits.

The release is classified **CONDITIONALLY READY** (rather than unconditional `PRODUCTION READY`) solely due to environment boundaries outside this local Windows CLI session:
1. Live `docker compose up -d --build` container runtime execution was not run in this session (though `Dockerfile` was audited and patched to include `models/manifest.json`).
2. Live external provider integration tests (`GDELT_LIVE_TESTS`, `NEWSDATA_LIVE_TESTS`) remain opt-in/skipped without live credentials.
3. Deployment is constrained to a single-instance persistent-volume topology (SQLite WAL + process-local rate limiter).

Once `docker compose up -d --build` and `python scripts/smoke_test.py` pass on the target production host with production `.env` secrets populated, the release candidate is cleared for controlled single-instance operation.
