# NewsLens India — Model Card (`liar-tfidf-logreg-v1.0`)

**Model Identifier:** `liar-tfidf-logreg-v1.0`  
**Task Type:** Binary Linguistic Veracity Pattern Screening (Auxiliary Triage Signal — NOT Fact Verification)  
**Last Updated:** 2026-12-09

---

## 1. Model Details

- **Architecture:** `TfidfVectorizer(analyzer="word", ngram_range=(1, 2), max_features=10000, min_df=1, sublinear_tf=True)` + `LogisticRegression(C=1.0, class_weight="balanced", solver="lbfgs", max_iter=1000, random_state=42)`
- **Artifacts (`models/`):**
  - `classifier.joblib` (`80,863` bytes, SHA-256 `a2eec8be61ea9ae092d9b8840e961bef4f3207799a72200a1df528e358e09fa1`)
  - `tfidf_vectorizer.joblib` (`387,176` bytes, SHA-256 `666f43fe34eb5e01eb48879cec5ef019ade487a75759e61e33af9ddd40078143`)
  - `manifest.json` (`schema_version: "1.0"`) enforcing SHA-256 verification and class type verification at load time.
- **Inference Service:** `FakeNewsScreeningModel` in [predict.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/src/ml/predict.py)

---

## 2. Intended Use & Out-of-Scope Applications

- **Intended Use:** Provide a fast, deterministic (`< 2 ms`), CPU-only statistical linguistics screening indicator alongside multi-source publisher aggregation and fact-check evidence retrieval (`BM25Plus + FTS5`) inside NewsLens India.
- **Explicit Out-of-Scope Uses:**
  - Automated truth determination, defamation/editorial takedowns, or judicial/moderation decisions.
  - Evaluating non-English regional Indian languages (Hindi, Marathi, Bengali, Tamil, etc.) — word vocabulary is English US-political only.
  - Advertising benchmark metrics as measured accuracy on Indian journalism or WhatsApp/social-media forwards.

---

## 3. Training Data & Class Semantics

- **Dataset:** Canonical LIAR Benchmark (`Wang, 2017`), three official splits (`train=10,269`, `valid=1,284`, `test=1,283` raw `QUOTE_NONE`; deduplicated against train collisions to `10,269 / 1,277 / 1,278`).
- **Label Grouping (Important Caveat):**
  - `Class 1` (**Higher-veracity linguistic pattern**): LIAR `{half-true, mostly-true, true}` (`56.2%` of train). Note: `half-true` claims are partially inaccurate yet grouped positive under binary LIAR convention.
  - `Class 0` (**Lower-veracity linguistic pattern**): LIAR `{pants-fire, false, barely-true}` (`43.8%` of train).
- **Zero-Signal & Abstention Safeguards (`predict.py`):**
  1. Empty or `< 2` cleaned words -> `short_input` (`is_uncertain=True`).
  2. Zero overlapping TF-IDF vocabulary (`X.nnz == 0`) -> `insufficient_signal` (`prob=0.5`, `is_uncertain=True`).
  3. Boundary proximity (`|P(y=1) - P(y=0)| < 0.15`, confidence `< 0.575`) -> flagged `Uncertain / Insufficient Signal` (`35.45%` of LIAR test items, raising retained selective accuracy from `63.07%` to `67.03%`).

---

## 4. Quantitative Benchmark Summary (Official LIAR Test, `n = 1,278`)

| Metric | Value (`95% Stratified Bootstrap CI`) |
|---|---|
| **Accuracy** | `0.6307` `[0.6056, 0.6565]` |
| **Balanced Accuracy** | `0.6272` `[0.6013, 0.6530]` |
| **Macro F1** | `0.6262` `[0.6006, 0.6520]` |
| **MCC** | `0.2531` `[0.2020, 0.3047]` |
| **ROC-AUC** | `0.6720` `[0.6425, 0.7015]` |
| **PR-AUC (`Class 1`)** | `0.7172` `[0.6890, 0.7484]` |
| **Brier Score / Log Loss** | `0.2260` / `0.6429` |
| **ECE (10 bins)** | `0.0511` (`cal_intercept=+0.2138` due to `class_weight="balanced"`) |

---

## 5. Known Limitations & Ethical Safeguards

1. **Modest Linguistic Ceiling:** Accuracy on held-out LIAR text alone is ~`63%` — linguistic patterns cannot verify external facts or fabricated statistics (`percent`, `more than`).
2. **Temporal & Partisan Artifact Bias:** Top negative feature weights include 2007–2016 US political entities (`wisconsin`, `obama`, `obamacare`, `rep`).
3. **Geographic Domain Shift (US Politics -> India):** Indian entities, policy terminology, and regional scripts exhibit `52.01%` `insufficient_signal` rate on non-ASCII articles (`46.71%` boundary uncertainty even on English Indian feeds).
4. **UI/API Disclosure:** Both `POST /api/v1/analysis` (`uncertainty_note`) and `AnalyzeArticlePage.tsx` prominently surface these exact domain-shift and non-verdict disclaimers.
