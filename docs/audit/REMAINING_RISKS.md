# NewsLens 2.0 — Remaining Risks

| Risk | Impact | Owner | Mitigation |
| :--- | :--- | :--- | :--- |
| **Single-Writer SQLite Architecture** | Multi-replica horizontal scaling is unsupported with SQLite WAL. | Platform / SRE | Deploy as a single-instance container (`compose.yaml`) with persistent volume, or migrate to PostgreSQL before scaling horizontally. |
| **Process-Local Rate Limiting** | `SlidingWindowLimiter` does not share state across multiple Uvicorn workers. | Backend / SRE | Run single API worker (`Dockerfile` default) or back rate limiting with Redis if multi-worker deployment is introduced. |
| **ML Model Domain Shift & Pickle Skew** | LIAR-trained TF-IDF + LogisticRegression emits `InconsistentVersionWarning` under sklearn 1.7.2 vs 1.9.1 and is not an Indian-news truth classifier. | ML / Research | Prominent uncertainty advisories displayed in UI/API; pin `scikit-learn==1.9.1` or retrain on target version. |
| **Deferred Live Container & External API Tests** | Docker build/compose runtime and live `NEWSDATA_LIVE_TESTS`/`GDELT_LIVE_TESTS` were not executed in this offline Windows session. | Release Engineer | Run `docker compose up -d --build` and `python scripts/smoke_test.py` on target Linux/container host prior to public traffic. |
