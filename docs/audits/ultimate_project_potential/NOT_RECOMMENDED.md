# NewsLens: Deliberately Rejected Proposals & Anti-Patterns (NOT RECOMMENDED)

**Audit Date:** November 15, 2026  
**Auditor:** Technical Steering Committee & Ethical AI Review Board  
**Philosophy:** Rigorous Engineering Quality Over Superficial Trends  

---

## 1. Automated "Truth" or "Binary Lie Detection" for Arbitrary Claims

- **Proposal:** Build an automated system that reads an arbitrary claim and assigns it a definitive percentage score of "Truth" or "Lie" without human review.
- **Why Rejected:**
  1. **Epistemological Impossibility:** Truth is not a static lexical property of text. A factual assertion requires empirical verification against verified primary records, not statistical word frequency analysis.
  2. **Severe Liability & Harm:** If software incorrectly labels authentic breaking news as "Fake" during a crisis or disaster, it inflicts immediate real-world harm and destroys product credibility.
  3. **NewsLens Core Principle:** NewsLens is an **evidence retrieval and provenance tracking workbench**. It assists human analysts by surfacing matching fact-checks, linguistic patterns, and syndication trees; it **never** claims to be an automated oracle of truth.

---

## 2. Subjective Political Bias or Ideological Lean Ratings

- **Proposal:** Assign categorical political bias labels (e.g., "Left-Wing", "Right-Wing", "Centrist") to Indian journalists and news outlets.
- **Why Rejected:**
  1. **Subjective & Non-Reproducible:** Political lean classifications are inherently subjective, culturally contested, and shift rapidly depending on the issue (e.g., economic policy vs. social welfare).
  2. **Erosion of Academic Credibility:** Labeling outlets with partisan tags immediately subjects the platform to allegations of ideological bias, destroying its utility as an objective academic and investigative tool.
  3. **Better Technical Alternative:** Track **factual divergence** and **syndication fidelity** (how accurately an outlet preserves wire sources) rather than political labels.

---

## 3. Direct Generative LLMs in the Critical Automated Classification Path

- **Proposal:** Pipe every incoming news article through commercial LLM APIs (e.g., GPT-4, Claude, Gemini) to generate automated veracity summaries.
- **Why Rejected:**
  1. **Hallucination Risk:** Generative LLMs routinely fabricate plausible citations, misattribute quotes, and invent non-existent government press releases.
  2. **Destruction of Zero-Cost Proposition:** Processing 2,000 articles daily at ~800 tokens per article would generate ~1.6M tokens per day, creating an unsustainable recurring SaaS bill.
  3. **High Latency Bottleneck:** LLM API roundtrips take 2–5 seconds per article, paralyzing high-volume streaming ingestion.
  4. **Non-Determinism:** Upstream temperature sampling and opaque model deprecations violate scientific reproducibility.

---

## 4. Premature Microservices & Distributed Message Brokers (Kafka / RabbitMQ / Kubernetes)

- **Proposal:** Decompose the monolithic FastAPI backend into 8 distributed microservices communicating via Apache Kafka and orchestrated with Kubernetes.
- **Why Rejected:**
  1. **Massive Operational Overhead:** Requires running ZooKeeper/KRaft, distributed brokers, schema registries, and ingress controllers, requiring >4GB of baseline RAM before processing a single article.
  2. **Over-Engineering for Scale:** NewsLens handles 1,000 to 10,000 articles per day. Modern Python `asyncio` paired with SQLite WAL handles this throughput on a single CPU core with sub-30ms latency.
  3. **Deployment Barrier:** Destroys NewsLens's primary strength: the ability to run anywhere on a developer laptop or low-cost VPS with a single `docker compose up`.

---

## 5. Aggressive Headless Browser Scraping of Paywalled / Gated Outlets

- **Proposal:** Deploy a fleet of headless Chrome/Playwright instances to bypass paywalls, solve CAPTCHAs, and scrape full text from gated premium media sites.
- **Why Rejected:**
  1. **Legal & Ethical Violations:** Violates publisher terms of service, robots.txt, and copyright protections.
  2. **Technical Fragility:** News site anti-bot protections (Cloudflare, Akamai, Datadome) change constantly, creating endless maintenance overhead and fragile scrapers.
  3. **Resource Exhaustion:** Headless Chrome consumes 300–500 MB of RAM per active browser tab, crashing lightweight servers.
  4. **Correct Alternative:** Restrict automated ingestion to open RSS feeds, public APIs, and accredited government wires (PIB). Allow analysts to manually paste or upload specific text for local offline analysis.

---

## 6. Uncalibrated Sentiment Analysis as a Misinformation Proxy

- **Proposal:** Use generic sentiment polarity (positive/negative sentiment) to flag suspicious news articles.
- **Why Rejected:**
  1. **Zero Correlation with Truth:** Legitimate news reporting on natural disasters, train accidents, wars, and disease outbreaks is inherently negative in sentiment. Conversely, fraudulent financial scams and phishing schemes are uniformly positive and encouraging.
  2. **High False Positive Rate:** Conflating emotional tone with factual inaccuracy severely degrades analytical value.
