# Problem Statement and Objectives — NewsLens India

## 1. Problem Statement
Rapid growth in digital news portals, regional syndication wires, and social-media forwards in India makes it difficult for everyday readers and researchers to assess claim credibility quickly. Two systemic flaws undermine existing misinformation tools:

1. **Single-Article Tunnel Vision:** Most consumer tools inspect isolated headlines without showing whether multiple independent outlets actually corroborated the event or whether ten portals republished identical wire copy (PTI/ANI syndication).
2. **Overconfident "Truth Oracle" ML Claims:** Academic and student fake-news detectors frequently report high accuracy on US political datasets (such as LIAR) and market binary outputs as objective truth verdicts on Indian journalism—ignoring domain shift, calibration drift, non-English scripts, and short-text ambiguity.

## 2. Project Objectives
1. **Multi-Source Indian News Aggregation:** Build a resilient, fault-isolated ingestion pipeline across 15 active Indian RSS feeds (English, Hindi, Marathi, Bengali) plus GDELT 2.0 and optional API-keyed aggregators, with SSRF protection, durable rate gates, and conditional ETag/304 caching.
2. **Fast Deterministic Search & Deduplication:** Implement URL canonicalization, content-addressed SHA-256 article identity, and SQLite FTS5 BM25 full-text search with safe query parsing and snippet highlighting.
3. **Explainable Coverage & Story Intelligence:** Cluster related articles into Story Clusters (`StoryIntelligenceEngine`), distinguish confirmed duplicates from probable wire syndication, detect emerging topic spikes (`TopicIntelligenceEngine`), and synthesize exportable 15-section Investigation Dossiers (JSON/CSV/PDF).
4. **Calibrated & Honest Linguistic Screening:** Deploy a lightweight, deterministic TF-IDF + Logistic Regression screening model (`liar-tfidf-logreg-v1.0`) with strict abstention (`short_input`, `insufficient_signal`, `boundary_margin < 0.15`), influential token explanations, and explicit US-to-India domain-shift disclosures.
5. **Evidence-Grounded Fact-Check Retrieval:** Pair linguistic screening with BM25Plus + FTS5 retrieval over curated Indian fact-checks so debunked viral hoaxes surface with verifiable watchdog sources (PIB Fact Check, BOOM Live, Alt News).
6. **Production-Hardened Architecture & Academic Rigor:** Enforce fail-closed `X-Admin-Session` authorization, RFC-7807 error contracts, zero-secret-leakage redaction, OpenAPI-to-TypeScript parity checks, automated unit/E2E tests, and reproducible ML & subsystem benchmarking.
