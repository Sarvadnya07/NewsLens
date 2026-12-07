# NewsLens 2.0 — Known Limitations

1. **Single-Instance Topology Constraint:** SQLite WAL supports one writer process, and `SlidingWindowLimiter` is process-local in-memory. Multi-replica horizontal scaling requires migrating to PostgreSQL and Redis.
2. **ML Domain Shift & Pickle Skew:** The TF-IDF + Logistic Regression classifier is trained on the US political LIAR dataset (not Indian news) and emits `InconsistentVersionWarning` when unpickled under `scikit-learn==1.7.2` vs `1.9.1`. It provides linguistic risk signals with mandatory uncertainty disclaimers, not factual truth verification.
3. **Indic Language Tokenization:** SQLite FTS5 (`unicode61 remove_diacritics 2`) does not perform Indic morphological stemming or cross-script transliteration (e.g., Devanagari vs. Romanized terms).
4. **Local Fact-Check Catalog Scope:** `data/fact_checks.json` contains 8 curated reference claims (BOOM Live and Alt News are IFCN signatories; PIB Fact Check is a government press bureau; The Hindu is a newspaper).
5. **Unverified Live Container & Public Host Execution:** `docker compose up -d --build`, live external provider APIs (`*_LIVE_TESTS=1`), and public HTTPS endpoints were not executed in this local Windows CLI session.
6. **Minor Documentation Drift (`README.md`):** Version badges in `README.md` reference `TypeScript-5.7+`, `Vite-6.0+`, and `Tailwind_CSS-3.4+` while `frontend/package.json` uses TypeScript `~7.0.2`, Vite `^8.3.5`, and Tailwind CSS `^4.3.3`.
