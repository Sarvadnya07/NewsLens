# Project Overview — NewsLens India

**Tagline:** *See coverage. Examine evidence.*  
**Repository:** `https://github.com/Sarvadnya07/NewsLens`  
**Live Frontend:** `https://news-lens-opal.vercel.app`  
**Live Backend:** `https://newslens-api-w81u.onrender.com` *(configured in `frontend/vite.config.ts`; note `newslens-api-w81o.onrender.com` returned HTTP `404` `x-render-routing: no-server`)*

## What NewsLens India Is
NewsLens India is a full-stack media intelligence observatory designed to help readers, students, and researchers examine *how* a news story spreads across Indian publishers, inspect curated fact-check evidence, and view a conservative linguistic screening signal with explicit uncertainty boundaries.

## Six Operational Workspaces
1. **Overview Dashboard (`/`):** Finite, curated Top-10 feed with source-distribution telemetry, Quick Article Screening widget, Emerging Story Clusters (`limit >= 5`), and provider operational notices.
2. **News Monitor (`/monitor` + `Ctrl/Cmd+K` Global Search):** Multi-axis filtering (`source_type`, `publisher`, `language`, `since`, `discovery_profile`) powered by SQLite FTS5 BM25 weighted search with `<mark>` snippet highlighting and recency/relevance sorting.
3. **Analyze Article (`/analyze`):** Runs `liar-tfidf-logreg-v1.0` linguistic screening alongside BM25Plus + FTS5 fact-check retrieval, displaying decision-boundary uncertainty (`margin < 0.15`), `insufficient_signal` gating on out-of-vocabulary / non-ASCII text, and top positive/negative influential tokens.
4. **Evidence & Coverage (`/evidence`):** Interactive Cytoscape CoSE cluster topology graph, multi-publisher coverage matrix, Story Intelligence V2 (confirmed duplicates vs. probable syndication vs. independent reporting), Topic & Spike Intelligence, and 15-section Investigation Dossiers with JSON/CSV/PDF exports.
5. **Integrations (`/integrations`):** Registry of 23 providers (`15` RSS, `1` GDELT, `4` optional keyed APIs, `2` backlog, `1` retired) with 13-stage reachability diagnostics, request-budget governance, mutually exclusive summary counters, and ephemeral `X-Admin-Session` lock/unlock controls.
6. **Methodology (`/methodology`):** Model transparency blueprint detailing the canonical US LIAR benchmark splits, confusion matrix, evaluation limitations, and whitepaper export.
