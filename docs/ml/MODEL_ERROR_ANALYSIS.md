# NewsLens India — ML Model Error Analysis

**Milestone:** D — Model Optimization Experiments (`Section 2.8`)  
**Date:** 2026-12-09  
**Source Data:** [experiment_results.json](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/ml/experiment_results.json) (evaluated on clean official `test_clean`, `n = 1,278`)

---

## 1. Error Summary & Confusion Profile

On `test_clean` (`n = 1,278`, `554` Lower-veracity, `724` Higher-veracity), the baseline `liar-tfidf-logreg-v1.0` classifier commits **`473` errors (`37.01%`)**:

- **False Positives (`FP = 221`, FPR `39.89%`):** Lower-veracity statements (`pants-fire/false/barely-true`) predicted `P(Higher-veracity) >= 0.5`.
- **False Negatives (`FN = 252`, FNR `34.81%`):** Higher-veracity statements (`half-true/mostly-true/true`) predicted `P(Higher-veracity) < 0.5`.

---

## 2. Error Breakdown Along Original 6-Class LIAR Sub-Labels

| Original LIAR Label | Binary Group | Count | Accuracy | Mean Predicted `P(y=1)` | Diagnostic Interpretation |
|---|---|---:|---:|---:|---|
| `pants-fire` | `0` (Lower) | `92` | **`67.39%`** | `0.4272` | Extreme falsehoods carry stronger hyperbolic syntax signals |
| `false` | `0` (Lower) | `248` | `59.27%` | `0.4746` | Many plausible-sounding numerical falsehoods look syntactically factual |
| `barely-true` | `0` (Lower) | `214` | **`57.94%`** | `0.4752` | Weakest class: shares evidence-rich framing with `half-true` |
| `half-true` | `1` (Higher) | `265` | `60.75%` | `0.5417` | Boundary ambiguity directly adjacent to `barely-true` |
| `mostly-true` | `1` (Higher) | `249` | **`69.48%`** | `0.5727` | Statistical/comparative phrasing separates well from extreme falsehoods |
| `true` | `1` (Higher) | `210` | `65.71%` | `0.5625` | Clearer empirical framing, except terse short quotes |

**Finding #1 — Ordinal Boundary Ambiguity:** `52.9%` of test errors occur inside the two middle borderline labels (`barely-true` `57.94%` accuracy and `half-true` `60.75%` accuracy) plus plausible `false` claims (`59.27%`). Separating `barely-true` from `half-true` requires checking external factual numbers, not syntax.

---

## 3. Error Rates by Statement Length & Out-of-Vocabulary (OOV) Rate

| Slice Criterion | Count | Accuracy | Notes |
|---|---:|---:|---|
| **Short Statements (`<= 10` words)** | `173` | **`57.23%`** | Mean `P(y=1) = 0.4699`; sparse TF-IDF vectors underfit factual context (`6.4` pp below long claims) |
| **Medium Statements (`11..25` words)** | `878` | `63.78%` | Majority slice (`55.69%` positive base rate) |
| **Long Statements (`> 25` words)** | `227` | **`64.32%`** | Richer comparative/numeric markers correlate with higher veracity in LIAR |
| **Zero OOV Tokens (`0%` unseen)** | `828` | `63.41%` | Full unigram match against train vocabulary |
| **Low OOV (`0 < rate <= 15%`)** | `406` | `61.58%` | Mean OOV rate `7.27%` |
| **High OOV (`> 15%`)** | `44` | `68.18%` | Small slice (`n=44`, high binomial sampling noise `±14%`) |

---

## 4. Learned Feature Spurious Correlations (Why Errors Occur)

Inspecting the largest positive and negative logistic regression coefficients reveals two structural linguistic artifacts:

- **Top Positive Weights (`Higher-veracity` proxies):** `than (+2.35)`, `since (+2.25)`, `countries (+2.04)`, `percent (+2.00)`, `day (+1.90)`, `georgia (+1.85)`, `more (+1.70)`, `million (+1.65)`, `average (+1.65)`, `debt (+1.57)`.  
  *Mechanism:* Statements citing percentages, comparisons (`more than`), or macroeconomic aggregates correlate with PolitiFact ratings of `mostly-true`/`true` regardless of whether the specific statistic is accurate.
- **Top Negative Weights (`Lower-veracity` proxies):** `wisconsin (-1.73)`, `obama (-1.68)`, `rep (-1.66)`, `obamacare (-1.55)`, `government (-1.36)`, `obamas (-1.34)`, `illegals (-1.29)`, `this is (-1.24)`, `will (-1.22)`, `your (-1.20)`.  
  *Mechanism:* High-weight negative tokens are dominated by **US 2007–2016 partisan proper nouns and legislative battlegrounds** (`obama`, `obamacare`, `wisconsin`, `rep`), reflecting dataset collection era bias rather than general linguistic deception patterns.

---

## 5. Representative Misclassified Test Cases

### 5.1 High-Confidence False Positives (Actual `Lower-veracity`, High `P(y=1)`)

1. **`id=8151.json` (`false`, predicted `P(y=1) = 0.9026`, Rand Paul):**  
   *"Of the roughly 15 percent of Americans who dont have health insurance, half of them made more than $50,000 a year."*  
   **Failure Reason:** High-weight comparative/numeric cues (`percent`, `more than`) override fact-level inaccuracy because the model has no access to census income-vs-insurance statistics.
2. **`id=10111.json` (`false`, predicted `P(y=1) = 0.8888`, Rick Scott):**  
   *"While (Charlie Crist) was governor, utility costs went up 30 percent and went from below the national average to above the national average. Since I got elected, utility rates have come down 11 percent and now we are below the average."*  
   **Failure Reason:** Stacked comparative statistical tokens (`percent` x2, `average` x3, `since`) saturate positive weights.
3. **`id=6236.json` (`barely-true`, predicted `P(y=1) = 0.8459`, Eric Hovde):**  
   *"The United States can immediately tap a domestic energy resource of more than 1.5 trillion barrels of oil, six times more than Saudi Arabia."*  
   **Failure Reason:** Numeric scale (`more than`, `countries`/`Saudi`) mimics factual briefing style despite exaggerated recoverability claim.

### 5.2 High-Confidence False Negatives (Actual `Higher-veracity`, Low `P(y=1)`)

1. **`id=794.json` (`half-true`, predicted `P(y=1) = 0.1914`, Barack Obama):**  
   *"I wrote to Secretary Paulson, I wrote to Federal Reserve Chairman Bernanke [in March 2007], and told them this is something we have to deal with, and nobody did anything about it."*  
   **Failure Reason:** Strong negative weight on conversational cue `"this is"` plus colloquial phrasing triggers lower-veracity score despite documented letter record.
2. **`id=2547.json` (`true`, predicted `P(y=1) = 0.2193`, Lloyd Doggett, 8 words):**  
   *"I said no to these big bank bailouts."*  
   **Failure Reason:** Ultra-short 8-word declarative statement with negative weight words (`no`, `these`, `big`) and zero statistical framing.
3. **`id=6401.json` (`mostly-true`, predicted `P(y=1) = 0.2194`, American Bridge):**  
   *"Says U.S. Rep. Connie Mack IV passed only one bill in seven years."*  
   **Failure Reason:** Heavy negative topical prior on `"rep"` (`-1.66`) pulls an accurate legislative record claim below threshold.

---

## 6. Out-of-Domain Failures on Indian News Contexts

- **Geographic/Entity Shift:** US proper nouns (`obama`, `wisconsin`, `georgia`) carry top coefficient magnitude (`|w| > 1.5`) but have zero validity on Indian civic claims (`RBI`, `SEBI`, `Lok Sabha`, `PIB`), making confidence poorly grounded without external retrieval.
- **Non-English Regional Scripts:** On `373` Hindi/Marathi/Bengali articles in `data/newslens.db`, `52.01%` have `X.nnz == 0` under word TF-IDF (correctly triggering `insufficient_signal`), while the remaining `47.99%` are scored purely on incidental English loanwords or numbers (`76.41%` uncertain overall).
- **Mitigation in Product Architecture:** NewsLens pairs ML screening directly with `FactCheckRetriever` / `FactCheckSearchEngine` (`BM25Plus + FTS5`) and multi-publisher `CoverageCluster` provenance so linguistic scores are never presented as standalone verification verdicts.
