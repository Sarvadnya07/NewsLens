# NewsLens India — Three-Feature Implementation Baseline

**Audit Date:** 2026-12-08  
**Branch:** `feat/three-feature-intelligence` (from `origin/main` at `657d284`)  
**Scope:** Story Intelligence Engine V2 · Topic & Narrative Intelligence · Advanced Investigation Dossiers

---

## 1. Existing Capabilities (Implemented / Partially Implemented)

1. **Coverage Clustering & Graph (`src/processing/deduplication.py`, `backend/api/routes/coverage.py`):**
   - **Implemented:** `NewsDeduplicator` computes headline-only TF-IDF `(1,2)`-gram cosine similarity, builds connected components, selects a deterministic medoid, and generates a hash-based `cluster_id`.
   - **Missing for V2:** Description/summary + keyword overlap similarity, exact vs near-duplicate vs syndicated vs independent vs uncertain classification with explainable evidence, persistent `story_clusters` / `story_cluster_articles` tables, story timelines (`first_observed`, `latest_observed`, arrival sequence), and source-independence analysis.
2. **Topic & Narrative Intelligence:**
   - **Implemented:** None. Articles have `query` / `title` / `summary` / `language` / `published_at` and FTS5 indexing (`migrations.py` 001–006).
   - **Missing:** Topic extraction (normalized keywords + lightweight entity extraction), topic profiles (`topics`, `topic_articles`, `topic_story_clusters`), daily/windowed topic activity timelines, explainable coverage spike detection accounting for syndication/duplicates, emerging topic candidates, and Topic API routes.
3. **Investigation Dossiers (`src/services/news_service.py:get_article_investigation`, `backend/api/routes/coverage.py`):**
   - **Implemented:** Article-centered investigation (`/api/v1/coverage/investigation?article_id=...`, `/api/v1/coverage/dossier`), Cytoscape graph, basic wire-agency regex extraction, BM25Plus fact-check retrieval, ML screening, and client-side JSON export in `EvidenceCoveragePage.tsx`.
   - **Missing:** Persistent/traceable investigations originating from articles, story clusters, OR topics; 8-section structured dossier (Executive Overview, Story Context, Chronological Timeline, Publisher Analysis, Evidence & Historical Fact-Checks, Source Provenance, Topic Context, Methodology & Limitations); server-side JSON, CSV (tabular multi-section), and PDF export endpoints; and frontend UI integration for Story Intelligence V2, Topic & Narrative Intelligence, and Dossier creation/exports.

---

## 2. Database & Dependency Constraints

- **SQLite (`data/newslens.db`, `deploy/demo_snapshot.db`):** Migrations `001`–`006` currently applied. Additive migration `007` will add normalized tables & indexes with foreign keys for story clusters, topics, and investigations, preserving WAL mode and Render Free ephemeral compatibility.
- **Dependencies (`requirements.txt`):** `fastapi`, `pydantic`, `scikit-learn`, `pandas`, `numpy`, `rank_bm25`, `requests`, `joblib`. No paid APIs or heavy LLMs; PDF export will be implemented cleanly in pure Python (valid PDF 1.4 generator with proper escaping and multi-page layout) or zero-bloat standard-library PDF generation so no external binary/paid service or heavy dependency is required.
