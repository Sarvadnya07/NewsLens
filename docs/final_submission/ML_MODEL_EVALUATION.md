# ML Model Evaluation, Comparison & Error Analysis — NewsLens India

**Model Identifier:** `liar-tfidf-logreg-v1.0`  
**Important Semantic Warning:** This classifier provides a **statistical linguistic pattern screening score**, NOT factual truth verification. Do NOT interpret LIAR benchmark metrics as accuracy on Indian news.

---

## 1. Dataset, Parsing Audit & Binary Label Mapping

- **Canonical Dataset (`data/liar/`):** PolitiFact LIAR benchmark parsed with `csv.QUOTE_NONE` (`train=10,269`, `valid=1,284`, `test=1,283`). *(Default quote-aware CSV parsing drops `29` train and `16` test rows due to unmatched quotes.)*
- **Zero-Leakage Audit (`src/ml/audit.py`):** Removing `21` within-train duplicates (including `4` label-conflicting groups), `7` `valid->train` collisions, and `5` `test->train` collisions produces clean disjoint partitions (`train=10,248`, `valid=1,277`, `test=1,278`).
- **Binary Grouping Definition (Explicit Caveat):**
  - **`Class 1` (Higher-veracity linguistic pattern, `56.21%` of train):** `{half-true, mostly-true, true}`. Note that **`half-true` claims are partially inaccurate** yet grouped into Class `1` under standard binary LIAR convention—therefore Class `1` must NEVER be labeled "objectively true" or "verified".
  - **`Class 0` (Lower-veracity linguistic pattern, `43.79%` of train):** `{pants-fire, false, barely-true}`.

---

## 2. Shipped Baseline Reproduction & Complete Test Metrics (`n = 1,278`)

Retraining the exact baseline specification under runtime `scikit-learn 1.7.2` reproduces the shipped `1.9.1` production pickle with **`max |ΔP| = 0.0`** (`100.0%` prediction agreement).

| Metric | Legacy Official Test (`n = 1,278`) | `95%` Stratified Bootstrap CI |
|---|---:|---|
| **Accuracy** | `0.6307` (`63.07%`) | `[0.6056, 0.6565]` |
| **Balanced Accuracy** | `0.6272` (`62.72%`) | `[0.6013, 0.6530]` |
| **Macro Precision / Recall / F1** | `0.6259 / 0.6272 / 0.6262` | Macro F1 `[0.6006, 0.6520]` |
| **Class 0 (`Lower-veracity`) P / R / F1** | `0.5702 / 0.6011 / 0.5852` (`n=554`) | — |
| **Class 1 (`Higher-veracity`) P / R / F1** | `0.6816 / 0.6533 / 0.6671` (`n=724`) | — |
| **Confusion Matrix `[[TN, FP], [FN, TP]]`** | `[[333, 221], [251, 473]]` | — |
| **MCC / Cohen's Kappa** | `0.2531 / 0.2528` | MCC `[0.2020, 0.3047]` |
| **ROC-AUC / PR-AUC (`Class 1`)** | `0.6720 / 0.7172` | ROC `[0.6425, 0.7015]` |
| **Brier Score / Log Loss / ECE (10 bins)** | `0.2260 / 0.6429 / 0.0511` | `cal_slope=0.9959, intercept=+0.2138` |

---

## 3. Candidate Benchmarking & Why Baseline Was Retained

64 candidate models (Logistic Regression `C`/class-weight tuning, Word vs. `char_wb` vs. `FeatureUnion`, Multinomial/Complement Naive Bayes, Calibrated `LinearSVC`, and 6-class LIAR formulation) were trained on `train_clean` (`10,248`), tuned strictly on `valid_clean` (`1,277`), and cross-validated via 5-fold Stratified and Speaker-Group CV:

- **Validation Winner (`char_wb 3-5, LogReg C=1.0, balanced`):** Reached `63.51%` on `valid_clean` vs. `61.32%` baseline, **but failed to generalize on untouched `test_clean`** (`61.42%` accuracy vs. `62.99%` clean baseline; `ROC-AUC = 0.6574` vs. `0.6727`; exact McNemar `p = 0.2062`; 5-fold CV `0.6432` vs. `0.6511`).
- **Regional Indian Cross-Lingual Safety Regression (`n = 373` Hindi/Marathi/Bengali articles in `data/newslens.db`):** Word-only TF-IDF safely returned `insufficient_signal` (`X.nnz == 0`) on `52.01%` of regional articles (`76.41%` uncertain overall), whereas `char_wb` matched random punctuation/ASCII substrings (`34.85%` insufficient signal) and predicted `70.37%` as lower-veracity!
- **6-Class Experiment (`pants-fire..true`):** Best 6-class accuracy was `25.35%` (`Macro F1 = 0.2386`); summing upper-3 probabilities matched direct binary (`ROC-AUC = 0.6737`).
- **Promotion Decision:** **Retained `liar-tfidf-logreg-v1.0`**.

---

## 4. Selective Abstention & Error Analysis

- **Abstention Curve (`test_legacy`, `n=1,278`):** Current `boundary_margin < 0.15` (`confidence < 0.575`) flags `35.45%` uncertain (`453/1,278`) and raises retained selective accuracy from `63.07%` to `67.03%` (reaching `76.60%` at `margin >= 0.40`, `20.74%` coverage).
- **Spurious Statistical & Partisan Artifacts:** Top positive features (`than +2.35`, `since +2.25`, `percent +2.00`, `more +1.70`, `million +1.65`) cause high-confidence false positives on false numeric claims (`id=8151.json`, `P=0.9026`), while US 2007–2016 partisan terms (`wisconsin -1.73`, `obama -1.68`, `obamacare -1.55`) cause false negatives (`57.23%` accuracy on short `<=10`-word claims).
