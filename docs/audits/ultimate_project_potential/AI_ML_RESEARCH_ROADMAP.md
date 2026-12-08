# NewsLens: AI & Machine Learning Research Roadmap

**Audit Date:** November 15, 2026  
**Auditor:** AI/ML Research Engineering & NLP Specialist Group  
**Guiding Principle:** Epistemic Transparency, Grounded Calibration, and Deterministic Explainability  

---

## 1. Deep Scientific Critique of the Current ML Baseline

### 1.1 The LIAR Dataset Domain & Geographical Mismatch
The current NewsLens classification model (`models/classifier.joblib`) was trained on the canonical LIAR benchmark dataset (`train.tsv`, `valid.tsv`, `test.tsv`). While methodologically rigorous in its execution (verified in `models/evaluation_metrics.json` with 63.07% accuracy and 62.62% macro F1), there is a severe fundamental domain mismatch:

```
[LIAR Benchmark Dataset]
• Source: PolitiFact (US Politics, 2007–2016)
• Genre: Short spoken or debated political statements (average 17.9 words)
• Topics: US Medicare, Obamacare, Federal taxes, US 2nd Amendment, Obama/Trump quotes
• Vocabulary: "taxpayer", "senator", "obamacare", "deficit", "gop", "democrat"
        │
        ▼  DOMAIN SHIFT GAP (Zero Geographic / Topical Overlap)
        │
[NewsLens Production Environment]
• Source: Indian National & Regional News Wires (2026)
• Genre: Full journalistic news dispatches and wire syndications (200–800 words)
• Topics: Aadhaar, UPI, MSP, Lok Sabha, State Assemblies, PIB Fact-Checks, Rail accidents
• Vocabulary: "crore", "lakh", "aadhaar", "lok sabha", "panchayat", "pib", "rupay"
```

Because the underlying vocabulary distributions share almost no overlap in domain-specific named entities and policy terms, the logistic regression weights trained on LIAR produce essentially random or noisy contributions when evaluating authentic Indian news dispatches.

### 1.2 Strengths & Limitations of TF-IDF + Logistic Regression

#### Strengths to Preserve:
1. **Ultra-Low Latency:** Inference completes in <1.2 milliseconds on standard CPU cores.
2. **Deterministic & Non-Hallucinatory:** Mathematically impossible for the model to hallucinate citations, invent claims, or drift over time.
3. **Linear Feature Explainability:** Every prediction is directly decomposable into an exact sum of feature weights ($w_i \cdot x_i$), enabling full transparency in the frontend workbench.
4. **Zero GPU Dependency:** Runs seamlessly within small containers or low-cost virtual private servers.

#### Critical Scientific Limitations:
1. **Bag-of-Words Polysemy Blindness:** Cannot understand negation or context (e.g., "The claim that the bridge collapsed is false" shares identical n-grams with "The bridge collapsed").
2. **Length Sensitivity:** Longer articles accumulate more arbitrary positive/negative n-gram hits, skewing the uncalibrated sigmoid score toward extreme values.
3. **Uncalibrated Confidence:** As demonstrated in statistical literature, raw logistic regression scores on shifted distributions are not true probabilities. A score of 0.82 does not mean an 82% chance of misinformation.

---

## 2. Calibrated, 5-Phase Evolution Roadmap

```mermaid
flowchart TD
    subgraph Phase 1: Statistical Calibration
        A1[Raw Logistic Outputs] --> B1[Platt Scaling / CalibratedClassifierCV]
        B1 --> C1[Abstain / Insufficient Signal Band 0.40 - 0.60]
    end

    subgraph Phase 2: Domain-Adapted Indian Corpus
        A2[PIB Debunks + Indian Wires] --> B2[Curated Indian News Dataset 5k+ Records]
        B2 --> C2[Retrained Domain-Specific Classifier]
    end

    subgraph Phase 3: Sentence-Level Feature Extraction
        A3[Article Text] --> B3[Sentence Segmentation & Stance Detection]
        B3 --> C3[Stylistic & Sensationalism Metrics]
    end

    subgraph Phase 4: Hybrid Semantic Retrieval
        A4[BM25Plus Lexical Engine] --> B4[Reciprocal Rank Fusion RRF]
        A5[BGE-Small-EN Dense Vector] --> B4
        B4 --> C4[Accurate Fact-Check Grounding]
    end

    subgraph Phase 5: Cross-Lingual Indic Alignment
        A6[Hindi / Tamil / Bengali News] --> B6[IndicBERT / FastText LID]
        B6 --> C6[Unified Cross-Lingual Representation]
    end

    C1 --> C2 --> C3 --> C4 --> C6
```

---

### Phase 1: Grounded Probability Calibration & Epistemic Abstention (Immediate P0)
- **Probability Calibration:** Apply Platt scaling via Scikit-Learn’s `CalibratedClassifierCV(estimator=clf, method='sigmoid', cv='prefit')`. Ensure model probabilities reflect empirical frequentist distributions.
- **Three-Tier Classification Band:**
  - $P(\text{Misinformation}) \ge 0.65$: Flagged for Review (Elevated Stylistic Risk).
  - $0.35 < P(\text{Misinformation}) < 0.65$: **`INSUFFICIENT_SIGNAL` / `AMBIGUOUS`**. The system explicitly abstains from an opinion and tells the analyst: *"Linguistic signals are balanced or neutral; consult primary source corroboration."*
  - $P(\text{Misinformation}) \le 0.35$: Conventional Journalistic Framing.
- **Out-of-Vocabulary (OOV) Gate:** If more than 40% of non-stopword tokens in the input text are absent from the model's vocabulary, automatically force the verdict to `INSUFFICIENT_EVIDENCE` regardless of the classifier output.

### Phase 2: Domain-Adapted Indian News Corpus (Short-Term P1)
- Construct an open, reproducible dataset of 5,000+ Indian journalistic statements and accredited fact-checks:
  - **Positive Class (High Veracity / Accredited Reporting):** Verified wire copy from PTI, The Hindu, Indian Express, Press Information Bureau.
  - **Negative Class (Debunked Misinformation):** Verified debunked claims and false forwards documented by PIB Fact Check, Alt News, BOOM Live, and Quint WebQoof.
- Re-fit the TF-IDF vectorizer and calibrated classifier on this corpus.
- Target Metric: >78% Accuracy and >76% Macro F1 on held-out Indian news validation partitions.

### Phase 3: Sentence-Level Stance & Sensationalism Forensics (Medium-Term P2)
- Move beyond whole-document bag-of-words scoring to sentence-level decomposition:
  1. **Headline vs. Body Stance:** Detect "clickbait divergence" where the headline makes an alarming assertion that the article body walks back or fails to support.
  2. **Sensationalism Index:** Measure emotional valence, hyperbolic adjectives, urgent calls-to-action ("Viral video reveals...", "Share urgently!"), and excessive capitalization.
  3. **Attribution Ratio:** Calculate the density of sourced quotes ("According to the Ministry...", "Officials confirmed that...") versus unattributed assertions.

### Phase 4: Hybrid Dense-Lexical Fact-Check Retrieval (Medium-Term P2)
- Upgrade `FactCheckRetriever` in `src/retrieval/fact_check.py`:
  - **Lexical Channel:** BM25Plus for strict matching of proper names, Indian place names, legal statutes, and scheme acronyms (e.g., "PM-KISAN", "NEET-UG").
  - **Dense Semantic Channel:** 384-dimensional dense vectors generated locally on CPU via `fastembed` with `bge-small-en-v1.5` (<70MB, Apache 2.0).
  - **Reciprocal Rank Fusion (RRF):** Combine rankings using:
    $$RRF(d) = \frac{1}{60 + r_{\text{BM25}}(d)} + \frac{1}{60 + r_{\text{Dense}}(d)}$$
  - Enables finding fact-checks even when the viral claim rephrases the watchdog's headline.

### Phase 5: Cross-Lingual Indic Representation (Long-Term P3)
- Bridge the gap between English-language watchdogs and regional Indic-language viral news:
  - Integrate `fastText` LID to route incoming articles by language.
  - Deploy quantized `IndicBERT` (AI4Bharat) to project Hindi, Bengali, Marathi, and Tamil news sentences into a shared semantic space with English fact-check debunks.
  - Enable an analyst to paste a Hindi WhatsApp forward and immediately surface the English PIB Fact Check that debunked it.

---

## 3. Strict Architectural Boundary: Avoid Generative LLM Hallucinations

**Decision:** NewsLens explicitly rejects using generative Large Language Models (e.g., GPT-4, Claude, Gemini, or local Llama) in the critical automated classification path.

**Scientific Justification:**
1. **Hallucination Risk:** Generative LLMs frequently fabricate plausible-sounding sources, misremember Indian court case citations, or generate confident justifications for incorrect assertions.
2. **Unacceptable Latency:** LLM API roundtrips take 1.5 to 5.0 seconds per article, rendering real-time ingestion monitoring impossible.
3. **Prohibitive Operating Cost:** Monitoring 2,000 articles daily with external LLM APIs incurs recurring monthly API bills, destroying NewsLens's zero-cost self-hosted value proposition.
4. **Reproducibility Failure:** Non-deterministic sampling temperature and upstream model version deprecations violate academic research reproducibility standards.
