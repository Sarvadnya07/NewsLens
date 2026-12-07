# NewsLens India — User Experience & Investigation Flows

## 1. Primary Investigation User Journeys

NewsLens India is structured around four primary investigative flows:

```
[Flow A: Routine Monitoring]
Overview Dashboard ➔ Emerging Story Cluster ➔ News Monitor Archive ➔ Article Detail Modal

[Flow B: Forensic Claim Screening]
Headline / Excerpt Input ➔ Diagnostic Workbench ➔ ML Heuristic Signal ➔ BM25Plus Fact-Check Match ➔ Evidence Conclusion

[Flow C: OSINT Multi-Publisher Investigation]
Article Ingestion ➔ Evidence & Coverage ➔ Cytoscape Directed Network ➔ Coverage Matrix ➔ JSON Dossier Export

[Flow D: Ingestion & Telemetry Governance]
Integrations Manager ➔ Credential Verification ➔ Safety Budget Inspection ➔ Targeted Profile Refresh
```

---

## 2. Detailed Step-by-Step Flow Specifications

### Flow A: Multi-Source News Discovery & Monitoring
1. **Entry:** User arrives at `/` (Overview) and inspects the 4 primary telemetry KPIs and curated Top 10 stories.
2. **Filtering:** User toggles between GDELT, RSS, and NewsData discovery sources.
3. **Deep Inspection:** User clicks an article card or "Quick Inspect" to open the `ArticleDetailModal`.
4. **Transition:** From the modal, the user can either jump to `/analyze` to screen linguistic markers or `/evidence` to trace publisher attribution and wire syndication.

### Flow B: Diagnostic Claim Screening & Evidence Verification
1. **Entry:** User navigates to `/analyze` or presses `⌘K` to search a claim.
2. **Input Validation:** User enters a claim or clicks "Load Example Claim". The UI provides real-time character count and honest state updates (`Awaiting input` ➔ `Input validated`).
3. **Screening Execution:** User clicks "Screen Article Content". The pipeline progress tracker visualizes stages:
   - Input Validation
   - Claim Normalization
   - Fact-Check Matching
   - ML Linguistic Screening
   - Related Coverage Retrieval
4. **Interpretation:**
   - Model outputs resemblance score and influential TF-IDF feature tokens.
   - Evidence Checklist notes available cross-references and primary document gaps.
   - Clear Evidence-First Directive prevents mistaking statistical signals for absolute truth.

### Flow C: OSINT Coverage Graph & Syndication Tracing
1. **Entry:** User opens `/evidence` (optionally seeded with `?article_id=...`).
2. **Investigation Selector:** User selects an active story cluster or specific article.
3. **Graph Exploration:**
   - Directed Cytoscape graph renders articles as rounded rectangles, publishers as ellipses, and wire agencies as diamonds.
   - Edge styles distinguish verified reprints (solid teal), probable syndication (amber dashed), and independent reporting (gray dotted).
   - Graph controls allow zooming, resetting view, filtering node types, and adjusting minimum similarity thresholds.
4. **Entity Inspection:** Clicking any node or edge opens the Detail Drawer with full metadata and similarity calculations.
5. **Dossier Export:** User clicks "Export Dossier (JSON)" to download the complete structured evidence dossier with provenance hashes.

### Flow D: Provider Operations & Credential Management
1. **Entry:** User accesses `/integrations` to monitor live provider status.
2. **Health Audit:** Review operational statuses (`operational`, `needs API key`, `rate limited`, `cooldown`).
3. **Connection Testing:** User clicks "Test" on any provider to run a non-destructive handshake without exposing API keys.
4. **Synchronized Ingestion:** User triggers a single-flight refresh for a specific feed or profile. Duplicate submissions are prevented while in flight.
