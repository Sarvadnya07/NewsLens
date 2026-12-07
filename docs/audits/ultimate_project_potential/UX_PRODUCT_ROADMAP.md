# NewsLens: UX & Product Design Roadmap

**Audit Date:** November 15, 2026  
**Auditor:** Principal UX Architect & Product Design Lead  
**Design Philosophy:** Information-Dense, Epistemically Honest Investigative Workbench  

---

## 1. Page-by-Page Audit & Transformation Specifications

### 1.1 Overview / Situational Awareness Dashboard (`Dashboard.tsx`)
- **Current State:** Basic aggregate counters (total articles, high risk count, provider breakdowns) and simple charts.
- **Identified Limitations:** Static and passive. Fails to answer the analyst's immediate morning question: *"What anomalous claims or narrative coordinated spikes emerged overnight?"*
- **Target Experience:**
  - **Coordinated Narrative Velocity Radar:** Live alert feed highlighting topics where multiple outlets published identical wire stories within a 15-minute window.
  - **Source Divergence Matrix:** Visual heat map comparing how different national vs. regional outlets frame the same breaking event.
  - **Fact-Check Watchdog Activity Feed:** Direct ticker of the latest 5 debunks issued by PIB Fact Check, Alt News, and BOOM Live.
  - **Uncertainty & Abstention Gauge:** Explicit KPI displaying the percentage of stories flagged as `INSUFFICIENT_SIGNAL` versus high-confidence classifications.

### 1.2 News Monitor Feed (`NewsMonitor.tsx`)
- **Current State:** Chronological tabular list of ingested articles with source tags and search input.
- **Identified Limitations:** High visual noise. Clustered syndications (e.g., 25 outlets reposting the same PTI wire) clutter the feed and overwhelm analysts.
- **Target Experience:**
  - **Syndication Cluster Roll-Up:** Automatically group duplicate stories under a single primary card showing: *"PTI Wire Dispatch: Republished by 14 outlets (The Hindu, Indian Express, NDTV, +11 more)"*. Clicking expands the full syndication tree.
  - **Entity & Geographic Pills:** Quick filter chips for Indian states (e.g. `[Maharashtra]`, `[Bihar]`, `[Delhi]`) and key regulatory bodies (`[RBI]`, `[SEBI]`, `[ECI]`).
  - **Full-Text Keyword Search with FTS5:** Instantaneous full-text search with Boolean operator support (`"railway collision" AND NOT "derailment"`).

### 1.3 Analyze Article Forensic Workbench (`AnalyzeArticle.tsx`)
- **Current State:** Single text area / URL input returning veracity classification, probability bar, and linear feature contribution list.
- **Identified Limitations:** Whole-document score lacks granularity. Analysts cannot see which specific sentences triggered suspicion.
- **Target Experience:**
  - **Sentence-Level Lexical Heatmap:** Color-code article sentences based on emotional intensity, sensationalism markers, or unattributed assertions.
  - **Claim Extraction Drawer:** Automatically extract declarative factual claims from the text and present them as discrete checkable items.
  - **Interactive Fact-Check Matcher:** Side-by-side comparison pane showing the submitted article text aligned with matching accredited debunked claims retrieved via BM25+Dense search.
  - **Epistemic Abstention Banner:** Prominent neutral notification when signal is ambiguous, instructing the analyst on missing corroboration.

### 1.4 Evidence & Coverage Explorer (`EvidenceCoverage.tsx`)
- **Current State:** Cytoscape.js force-directed network showing articles connected to sources and clusters.
- **Identified Limitations:** Static view without temporal dimensions. Large clusters create node overlapping ("hairball" effect).
- **Target Experience:**
  - **Temporal Timeline Scrubber:** Playback slider allowing the analyst to scrub back in time and watch the propagation curve: see who published first (T+0), who picked it up at T+30m, and when debunkers responded at T+4h.
  - **Syndication Lineage Tree:** Hierarchical tree layout clearly distinguishing wire originators from derivative republishers.
  - **High-Resolution Vector Export:** One-click SVG and 300 DPI PNG export for publication in investigative journalism reports.

### 1.5 Integrations & Diagnostics Console (`Integrations.tsx`)
- **Current State:** Cards showing connection status for RSS, GDELT, and NewsData.io with a manual "Test" button.
- **Identified Limitations:** Minimal runtime telemetry. No historical latency or quota consumption graphs.
- **Target Experience:**
  - **Quota Burn-Down Visualizer:** Real-time visual progress bar tracking NewsData.io credit usage against monthly limits.
  - **Provider Latency Sparklines:** 24-hour latency and error rate micro-charts for GDELT and RSS feeds.
  - **Interactive Ingestion Runbook:** In-line diagnostic remediation steps when a provider enters `CIRCUIT_OPEN` state.

### 1.6 Methodology & Algorithmic Transparency (`Methodology.tsx`)
- **Current State:** Markdown text describing the TF-IDF pipeline and LIAR dataset.
- **Identified Limitations:** Static explanation; lacks interactive demonstration of mathematical principles.
- **Target Experience:**
  - **Interactive TF-IDF Formula Explorer:** Live sandbox where the analyst types custom sentences and inspects n-gram weights and logistic sigmoid curves in real time.
  - **Reproducibility Console:** One-click button to download the exact model evaluation metrics JSON and test execution logs.
  - **Ethical & Epistemological Charter:** Formal declaration of what NewsLens claims to do (stylistic and provenance screening) and what it refuses to do (automated truth adjudication).

---

## 2. New Dedicated Views to Implement

### 2.1 The Investigative Dossier Workspace (`/workspace/dossiers`)
- **Purpose:** Provide persistent investigative project management for long-running investigations.
- **Features:**
  - Create and name investigative folders (e.g., *"Investigation #104: Fake Subsidy Schemes via WhatsApp"*).
  - Bookmark articles, attach private timestamped analyst notes, and pin verified debunked claims.
  - Generate a cryptographic SHA-256 integrity hash for all evidence collected in the dossier.

### 2.2 The Intelligence Briefing & Export Builder (`/workspace/export`)
- **Purpose:** Turn digital findings into professional, verifiable publication deliverables.
- **Features:**
  - Select dossier items, evidence graphs, and fact-check citations.
  - Choose export format: Publication-grade PDF, structured JSON-LD for data journalism, or CSV for statistical analysis.
  - Automatic inclusion of methodology disclaimers and source URLs.
