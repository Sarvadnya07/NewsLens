# NewsLens India — Frontend Architecture & Component Specification

## 1. Overview & Architectural Principles

NewsLens India is an evidence-first, open-source investigative news observatory and misinformation screening workbench. The frontend is engineered to communicate analytical credibility, editorial independence, responsible uncertainty, and high information density.

### Core Stack
- **Framework:** React 19.3+ with TypeScript ~7.0 / 5.7+
- **Bundler:** Vite 8.3+ with code splitting (`React.lazy` and `Suspense`)
- **Routing:** React Router v7
- **Data Fetching & Cache:** TanStack React Query v5
- **Styling:** Tailwind CSS v4 with custom design tokens and semantic variables
- **Data Visualization:** Cytoscape.js (graph network visualization) & Recharts (empirical statistical evaluations)
- **Icons:** Lucide React (standardized SVG icon system)
- **Testing & Verification:** Vitest v5, React Testing Library, jsdom, Oxlint

---

## 2. Global Shell & Navigation Architecture

The application layout is structured around an investigative workbench paradigm:

```
+---------------------------------------------------------------------------------+
| NewsLens India | Global Search (⌘K) | Real Health Indicator | Theme Toggle      |
+---------------------------------------------------------------------------------+
| Sidebar Navigation        | Main Workspace Body                                 |
| - Overview                |                                                     |
| - News Monitor            | Page Header & Context                               |
| - Analyze Article         | Workspace Workbenches / Data Matrix                 |
| - Evidence & Coverage     | Interactive Graphs / Dossier Exporter               |
| - Integrations            |                                                     |
| - Methodology             |                                                     |
|                           |                                                     |
| Live Datastore Status     |                                                     |
+---------------------------------------------------------------------------------+
```

### Key Capabilities
1. **Responsive Dual Navigation:**
   - On wide desktop (`≥1024px`), a fixed `w-68` sidebar with deep-ink jewel styling and quick datastore sync.
   - On tablet & mobile (`<1024px`), an accessible slide-out drawer triggered via an accessible hamburger button.
2. **Global Search (`Cmd+K` / `Ctrl+K`):**
   - Centralized modal dialog (`GlobalSearchModal`) with debounced queries against `/articles?query=...`.
   - Full keyboard navigation (`ArrowUp`, `ArrowDown`, `Enter` to select, `Esc` to dismiss).
   - Fast direct navigation to article details or evidence trace.
3. **Real Backend-Derived Health:**
   - Active telemetry check querying `/health/ready` every 30 seconds.
   - Distinguishes live synchronized status from network disconnection or backend outage.
4. **Theme Architecture:**
   - System-aware dark/light theme switching with instant CSS variable re-binding and no layout shifts.

---

## 3. Workspace Responsibilities

| Workspace | Route | Responsibility | Key Backend Contracts |
|---|---|---|---|
| **Overview** | `/` | Operational and analytical dashboard. Displays finite top 10 briefings, key telemetry counters, emerging clusters, source health, and fast inference widget. | `GET /dashboard/summary`, `GET /ingestion/status`, `GET /coverage/clusters` |
| **News Monitor** | `/news` | Continuous news stream ledger with server-side keyword search, pipe/profile selection, recency/chronological sorting, active filter chips, and article inspection modal. | `GET /articles`, `POST /ingestion/refresh`, `GET /ingestion/status` |
| **Analyze Article** | `/analyze` | Diagnostic workbench for claim evaluation. Displays validation progress, ML linguistic classification, feature attribution weights, BM25Plus ClaimReview matches, and honest evidence conclusion. | `POST /analysis`, `GET /health/ready` |
| **Evidence & Coverage** | `/evidence` | Advanced OSINT coverage graph workbench. Cytoscape.js directed entity network, similarity threshold slider, node/edge inspection drawer, multi-publisher matrix, and JSON dossier export. | `GET /coverage/investigation`, `GET /coverage/clusters`, `GET /coverage/dossier` |
| **Integrations** | `/integrations` | Provider operations workspace. Manages registered APIs (GDELT, NewsData, RSS feeds, Fact-check providers), credential status, connection testing, safety budgets, and individual feed synchronization. | `GET /integrations`, `POST /integrations/{id}/test`, `POST /integrations/{id}/refresh` |
| **Methodology** | `/methodology` | Scientific transparency documentation. Interactive Recharts evaluation metrics, dataset corpus split, multi-stage pipeline specifications, and ethical limitation policies. | `GET /methodology` |

---

## 4. State Management & Data Flow

### 1. Server State (TanStack Query)
- Centralized queries with deterministic keys (`['dashboard']`, `['articles', filters]`, `['coverage', 'investigation', id]`, `['integrations-overview']`).
- Controlled stale-time (2 minutes) to prevent aggressive refetching while preserving fresh telemetry.
- Coordinated cache invalidation on sync mutations.

### 2. URL State (React Router Search Params)
- Preserves search keywords (`q`), source filter (`source`), sort order (`sort`), and active page (`page`) in URL search parameters.
- Deep-linking allows sharing specific filtered views or investigation targets (`/evidence?article_id=...`).

### 3. Local Ephemeral UI State
- Used strictly for modal/drawer visibility, active node selections, and debounced text inputs.
- Does not duplicate server state.

---

## 5. Performance & Code Splitting

With the migration to `React.lazy()` and `Suspense`, each page bundle is split into dynamic chunks:
- **Core Index Entrypoint:** Cut from **927.08 kB** to **385.27 kB** (~58% reduction).
- Heavy visualization libraries (**Cytoscape** and **Recharts**) are isolated to their respective lazy-loaded routes (`EvidenceCoveragePage` and `MethodologyPage`), ensuring sub-second first meaningful paint for everyday article browsing.
