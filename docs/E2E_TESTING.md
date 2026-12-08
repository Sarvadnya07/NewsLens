# NewsLens End-to-End (E2E) Browser Testing Guide

## 1. Overview & Architecture

NewsLens employs Playwright for high-fidelity, deterministic End-to-End (E2E) browser verification of the React 19 frontend. The testing framework exercises complete user flows across simulated desktop, tablet, and mobile form factors while maintaining hermetic isolation from live external networks.

### Core Philosophy
1. **Zero External Flakiness:** All backend API endpoints are intercepted using a standardized, typed mock fixture layer (`frontend/e2e/fixtures.ts`). External RSS feeds, NewsData.io, GDELT, and Google Fact Check APIs are never invoked during E2E testing.
2. **State Machine Verification:** Tests assert against real DOM state transitions, loading skeletons, modal dialogs, error boundaries, and recovery behaviors.
3. **Responsive Correctness:** Every major page is verified against 7 standardized viewport resolutions to guarantee zero horizontal scroll overflow (`scrollWidth <= clientWidth`).

---

## 2. Framework Configuration

The test runner is configured in `frontend/playwright.config.ts`:

- **Test Directory:** `frontend/e2e`
- **Base URL:** `http://localhost:5173`
- **Web Server:** Automatically launches `pnpm run dev` with reuse in local development.
- **Workers:** Parallelized across CPU cores (single-worker in CI to ensure deterministic scheduling).
- **Traces & Retries:** Retries enabled on CI with trace collection on failure.
- **Projects:**
  - `chromium`: Desktop Chromium (1280x720 default).
  - `Mobile Chrome`: Pixel 5 emulation (393x851 viewport, touch-enabled).

---

## 3. Mock Data Fixture Layer (`frontend/e2e/fixtures.ts`)

The fixture layer intercepts all `/api/v1` routes:

| Route Pattern | Mocked Payload | Purpose |
| :--- | :--- | :--- |
| `**/api/v1/health*` | `status: "healthy"`, degraded: `false` | System liveness & readiness check |
| `**/api/v1/dashboard/summary` | Stats counters, discovery counts | Top-level executive metrics |
| `**/api/v1/coverage/clusters*` | 2 clustered news events with provenance | Story clustering cards |
| `**/api/v1/ingestion/status` | Ingestion scheduler state & active jobs | Provider synchronization status |
| `**/api/v1/integrations*` | Active providers, quotas, rate limits | Provider management & telemetry |
| `**/api/v1/articles*` | 3 enriched Indian news articles | News Monitor article feed |
| `**/api/v1/analysis*` | ML linguistic screening & uncertainty | Claim & article analysis workbench |
| `**/api/v1/coverage/graph*` | Cytoscape nodes and edges | Coverage network visualization |
| `**/api/v1/coverage/dossier*`| OSINT evidence dossier summary | Dossier export and evidence audit |
| `**/api/v1/methodology` | Model cards, dataset distribution | Methodology & transparency reporting |

---

## 4. Test Suites

### 4.1 Critical User Journeys (`frontend/e2e/journeys.spec.ts`)

The journey suite exercises 8 end-to-end user workflows:

1. **Journey 1: Primary Navigation & Shell Architecture:**
   - Navigates through Dashboard (`/`), News Monitor (`/news`), Analyze Workbench (`/analyze`), Evidence & Coverage (`/evidence`), Integrations (`/integrations`), and Methodology (`/methodology`).
   - Asserts page title headers, breadcrumbs, and active navigation links.
2. **Journey 2: Global Search Modal:**
   - Activates modal via `Control+k` / `Meta+k` shortcut.
   - Types search query (`election`).
   - Verifies debounced API call and keyboard navigation (`Enter` key navigation to target article).
3. **Journey 3: News Monitor Filtering & Discovery:**
   - Filters articles by keyword search input.
   - Submits query and verifies DOM rendering of matched article cards with publisher badges.
4. **Journey 4: Article & Claim Investigation Workbench:**
   - Navigates to `/analyze`.
   - Inputs claim text into the investigation console.
   - Submits claim and asserts linguistic screening scores, uncertainty bounds, and matched fact-checks.
5. **Journey 5: Evidence & Coverage Network Investigation:**
   - Loads `/evidence` with Cytoscape graph canvas.
   - Interacts with cluster nodes and triggers OSINT evidence dossier preview.
6. **Journey 6: Methodology & Dataset Transparency Audit:**
   - Verifies rendering of model cards, training distributions, and evaluation metrics.
7. **Journey 7: Provider Management & Telemetry Inspection:**
   - Navigates to `/integrations`.
   - Inspects provider operational status (RSS, GDELT, NewsData.io) and quota consumption bars.
8. **Journey 8: Error Boundary & Offline Resilience Recovery:**
   - Intercepts `/api/v1/dashboard/summary` to return HTTP 503 Service Unavailable.
   - Verifies inline error notification and retry call-to-action.
   - Unblocks endpoint to return HTTP 200 and clicks "Retry Connection".
   - Asserts graceful interface recovery without full page reload.

### 4.2 Responsive Layout & Overflow Audit (`frontend/e2e/responsive.spec.ts`)

The responsive suite tests 7 standard viewports:
- Desktop Large: `1920x1080`
- Desktop Standard: `1440x900`
- Laptop: `1280x800`
- Tablet Landscape: `1024x768`
- Tablet Portrait: `768x1024`
- Mobile Large: `390x844`
- Mobile Compact: `360x800`

For each viewport, the suite checks:
1. `document.documentElement.scrollWidth <= window.innerWidth` (strictly no horizontal overflow).
2. Navigation shell adaptability (collapsible mobile menu drawer vs desktop sidebar).
3. Metric card wrapping and table responsiveness.

---

## 5. Execution Commands

From the `frontend/` directory:

```bash
# Run all E2E journeys in headless Chromium
pnpm exec playwright test --project=chromium

# Run responsive layout tests specifically
pnpm exec playwright test e2e/responsive.spec.ts

# Run interactive UI mode for debugging
pnpm exec playwright test --ui

# View HTML test execution report
pnpm exec playwright show-report
```
