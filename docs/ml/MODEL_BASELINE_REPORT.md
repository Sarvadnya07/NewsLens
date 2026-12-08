# NewsLens India — ML Baseline Preservation & Evaluation Report

**Milestone:** C — ML Baseline and Evaluation Repair  
**Evaluation Date:** 2026-12-09  
**Base Branch:** `ml/milestone-c-baseline-evaluation` (branched from `fix/milestone-b-functional-completion` `7b4aabe`)  
**Machine-Readable Snapshot:** [baseline_snapshot.json](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/ml/baseline_snapshot.json)  
**Evaluation Modules:** [audit.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/src/ml/audit.py), [evaluate.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/src/ml/evaluate.py), [run_ml_baseline_audit.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/scripts/run_ml_baseline_audit.py)

---

## 1. Preserved Production Baseline Configuration (Untouched Artifacts)

Per Section 2.1, shipped artifacts in `models/` were **not overwritten** during baseline preservation. Exact runtime environment and artifact metadata:

| Parameter | Recorded Value |
|---|---|
| **Model Version (`models/manifest.json`)** | `liar-tfidf-logreg-v1.0` |
| **Schema Version** | `1.0` |
| **Classifier Artifact (`models/classifier.joblib`)** | `80,863` bytes, SHA-256 `a2eec8be61ea9ae092d9b8840e961bef4f3207799a72200a1df528e358e09fa1` |
| **Vectorizer Artifact (`models/tfidf_vectorizer.joblib`)** | `387,176` bytes, SHA-256 `666f43fe34eb5e01eb48879cec5ef019ade487a75759e61e33af9ddd40078143` |
| **Pickle Origin vs Runtime** | Pickled under `scikit-learn 1.9.1` (no `multi_class` attribute; triggers 3 `InconsistentVersionWarning` warnings per load); evaluated under runtime `.venv` (`Python 3.13.9`, `scikit-learn 1.7.2`, `numpy 2.5.2`, `pandas 2.3.0`, `scipy 1.17.1`, `joblib 1.5.2`) |
| **Inference Compatibility Shim (`src/ml/predict.py`)** | Sets `classifier.multi_class = "auto"` after unpickling so `sklearn 1.7.2` executes `predict_proba` cleanly |
| **Text Preprocessing (`clean_text`)** | NFKD Unicode normalization, HTML tag removal, URL stripping, lowercasing, non-word punctuation stripping, whitespace normalization (`remove_stopwords=False`) |
| **TF-IDF Configuration** | `analyzer="word"`, `ngram_range=(1, 2)`, `max_features=10000`, `min_df=1`, `max_df=1.0`, `sublinear_tf=True`, `norm="l2"`, `stop_words=None` (fitted vocabulary size = `10,000`) |
| **Logistic Regression Configuration** | `C=1.0`, `class_weight="balanced"`, `solver="lbfgs"`, `max_iter=1000`, `random_state=42`, `fit_intercept=True`, learned `intercept_=-0.198559`, converged in `17` iterations |
| **Binary Label Mapping** | **Positive Class (`1` = Higher-veracity group):** `{half-true, mostly-true, true}`<br>**Negative Class (`0` = Lower-veracity group):** `{pants-fire, false, barely-true}` |
| **Abstention / Uncertainty Rule** | Abstain (`is_uncertain=True`) when `|P(y=1) - P(y=0)| < 0.15` (equivalently `max(p, 1-p) < 0.575`), OR `len(tokens) < 2` (`short_input`), OR `X.nnz == 0` (`insufficient_signal`) |

### Deterministic Reproducibility Verification (`sklearn 1.9.1` vs `sklearn 1.7.2`)

Retraining the identical configuration from scratch under `scikit-learn 1.7.2` on the same legacy partitions (`10,269` train rows) produced:

- **Maximum absolute predicted-probability difference on official test (`n=1,278`):** `0.0` (`max |ΔP| = 0.0`)
- **Hard-label prediction agreement on official test (`n=1,278`):** `1.0000` (`100.0%`)

This proves exact numerical reproducibility between the shipped baseline pickle and local training code.

---

## 2. Dataset Provenance, Parsing & Leakage Audit (`data/liar/`)

### 2.1 File Provenance & Parser Discrepancy Resolution

| Partition | File Bytes | SHA-256 | Raw Lines | `QUOTE_NONE` Rows | Default `csv.reader` Rows |
|---|---:|---|---:|---:|---:|
| `train.tsv` | `2,418,434` | `a4256f0c6519a12a98a6cb3f242579851c9f3b8719f3f6c3ddcee1ef3aec1daa` | `10,269` | `10,269` | `10,240` |
| `valid.tsv` | `302,840` | `6c06cd41e97f4ac8b179b458258dce53564f11498caded73844d052e78fd47fe` | `1,284` | `1,284` | `1,284` |
| `test.tsv` | `302,401` | `2e627fd51adae210237bfa0f0b26e08cd1c3fdfb2c760a42e50a7c346860d0dc` | `1,283` | `1,283` | `1,267` |

**Audit Finding:** `data/liar/PROVENANCE.md` historically listed `10,240 / 1,284 / 1,267` rows. Using `audit.py`, we verified that `29` lines in `train.tsv` and `16` lines in `test.tsv` contain unmatched `"` characters that cause Python's quote-aware CSV parser to merge subsequent records. Canonical `csv.QUOTE_NONE` parsing preserves all `10,269 / 1,284 / 1,283` statements cleanly.

### 2.2 Split Quality, Missing Values, and Class Imbalance

| Metric | `train` (`10,269`) | `valid` (`1,284`) | `test` (`1,283`) |
|---|---:|---:|---:|
| Empty raw or cleaned statements | `0` | `0` | `0` |
| Statements with `< 2` clean tokens | `0` | `0` | `0` |
| Word count (`min / median / mean / p90 / max`) | `2 / 17.0 / 18.26 / 29.0 / 73` | `3 / 17.0 / 18.28 / 29.0 / 60` | `2 / 17.0 / 18.31 / 29.0 / 49` |
| Missing `job_title` / `state_info` / `context` | `5,804 / 4,422 / 200` | `690 / 558 / 24` | `658 / 528 / 34` |
| Missing core fields (`id, label, statement, speaker`) | `0` (all populated) | `0` (all populated) | `0` (all populated) |
| Within-split duplicate cleaned statements | `21` (`4` conflicting labels) | `1` (`0` conflicting) | `0` |
| Binary Class 0 (`pants-fire/false/barely-true`) | `4,497` (`43.79%`) | `616` (`47.98%`) | `556` (`43.34%`) |
| Binary Class 1 (`half-true/mostly-true/true`) | `5,772` (`56.21%`) | `668` (`52.02%`) | `727` (`56.66%`) |
| Imbalance Ratio (`Class 1 : Class 0`) | `1.284 : 1` | `1.084 : 1` | `1.308 : 1` |
| 6-Class Counts (`PF / F / BT / HT / MT / T`) | `842 / 1998 / 1657 / 2123 / 1966 / 1683` | `116 / 263 / 237 / 248 / 251 / 169` | `92 / 250 / 214 / 267 / 249 / 211` |
| Unique Speakers | `2,916` | `662` | `645` |

### 2.3 Cross-Partition Overlap & Leakage Summary

| Pair (`source -> target`) | Exact ID Overlap | Exact Clean Statement Overlap | Non-Exact Near-Duplicates (`cos >= 0.90`) | Shared Unique Speakers | Target Rows by Seen Source Speakers |
|---|---:|---:|---:|---:|---:|
| `train -> valid` | `0` | `7` | `2` | `446` | `1,063 / 1,284` (`82.79%`) |
| `train -> test` | `0` | `5` | `2` | `449` | `1,083 / 1,283` (`84.41%`) |
| `valid -> test` | `0` | `0` | `1` | `228` | `801 / 1,283` (`62.43%`) |

- **Current `src/ml/train.py` Deduplication Protocol (`10,269 / 1,277 / 1,278`):** Removes the `7` `valid` and `5` `test` rows whose cleaned statements appear in `train`, but retains `21` internal duplicate statements inside `train` (including `4` with conflicting binary labels).
- **Strict Zero-Leakage Protocol (`10,248 / 1,277 / 1,278`):** Additionally removes the `21` within-train duplicate cleaned statements before fitting so repeated training phrases do not up-weight duplicated claims. Removing within-train duplicates leaves validation/test counts untouched (`valid=1,277`, `test=1,278`) because `valid` and `test` have `0` overlap with each other after train purging (`1` within-valid dup occurred inside the `7` train-colliding rows and was already removed, leaving `0` remaining internal eval dupes).

---

## 3. Complete Baseline Classification Metrics (`liar-tfidf-logreg-v1.0`)

All metrics below are computed deterministically on the shipped baseline with **Positive Class = `1` (Higher-veracity group)** and **Negative Class = `0` (Lower-veracity group)** unless otherwise specified.

### 3.1 Core, Error, Ranking & Calibration Summary

| Metric (Definition) | Legacy Valid (`n=1,277`) | Legacy Official Test (`n=1,278`) | Strict Clean Refit Test (`n=1,278`) |
|---|---:|---:|---:|
| **Accuracy** | `0.6147` `[0.5881, 0.6406]` | `0.6307` `[0.6056, 0.6565]` | `0.6299` |
| **Balanced Accuracy** | `0.6141` `[0.5878, 0.6399]` | `0.6272` `[0.6013, 0.6530]` | `0.6265` |
| **Macro Precision / Recall / F1** | `0.6140 / 0.6141 / 0.6141` | `0.6259 / 0.6272 / 0.6262` | `0.6251 / 0.6265 / 0.6255` |
| **Weighted F1** | `0.6148` | `0.6316` | `0.6309` |
| **Class 0 (`Lower-veracity`) P / R / F1** | `0.5961 / 0.6000 / 0.5980` (`n=610`) | `0.5702 / 0.6011 / 0.5852` (`n=554`) | `0.5692 / 0.6011 / 0.5847` |
| **Class 1 (`Higher-veracity`) P / R / F1** | `0.6320 / 0.6282 / 0.6301` (`n=667`) | `0.6816 / 0.6533 / 0.6671` (`n=724`) | `0.6811 / 0.6519 / 0.6662` |
| **Confusion Matrix `[[TN, FP], [FN, TP]]`** | `[[366, 244], [248, 419]]` | `[[333, 221], [251, 473]]` | `[[333, 221], [252, 472]]` |
| **Error Rate / FPR / FNR** | `0.3853 / 0.4000 / 0.3718` | `0.3693 / 0.3989 / 0.3467` | `0.3701 / 0.3989 / 0.3481` |
| **Specificity (TNR) / Sensitivity (TPR)** | `0.6000 / 0.6282` | `0.6011 / 0.6533` | `0.6011 / 0.6519` |
| **Matthews Correlation Coefficient (MCC)** | `0.2281` `[0.1754, 0.2797]` | `0.2531` `[0.2020, 0.3047]` | `0.2517` |
| **Cohen's Kappa** | `0.2281` | `0.2528` | `0.2514` |
| **ROC-AUC** | `0.6658` `[0.6368, 0.6951]` | `0.6720` `[0.6425, 0.7015]` | `0.6727` |
| **PR-AUC (`Class 1` positive / `Class 0` positive)** | `0.6766 / 0.6402` | `0.7172 / 0.6051` | `0.7176 / 0.6070` |
| **Brier Score** | `0.2286` `[0.2206, 0.2367]` | `0.2260` `[0.2186, 0.2334]` | `0.2258` |
| **Log Loss** | `0.6481` `[0.6308, 0.6660]` | `0.6429` `[0.6268, 0.6590]` | `0.6424` |
| **Expected Calibration Error (ECE, 10 bins)** | `0.0310` (MCE `0.0653`) | `0.0511` (MCE `0.1651`) | `0.0506` (MCE `0.1659`) |
| **Calibration Slope / Intercept** | `0.8993 / +0.0736` | `0.9959 / +0.2138` | `1.0007 / +0.2117` |

*(Brackets denote 95% stratified bootstrap confidence intervals computed over `n_bootstrap=2000`, `seed=42`.)*

**Key Diagnostic Insight — Probability Calibration Mismatch:**  
Because `LogisticRegression` uses `class_weight="balanced"` even though the LIAR dataset has a `56.2% / 43.8%` positive base rate in training (`56.7%` in test), predicted `P(y=1)` is systematically compressed downward toward `0.50` (test mean `P(y=1) = 0.5183` vs empirical positive rate `0.5665`), producing a positive Cox calibration intercept (`+0.2138`) and an official test ECE of `0.0511`!

### 3.2 Official Test Reliability Diagram (10 Equal-Width Probability Bins)

| Bin Interval | Count | Mean Predicted `P(y=1)` | Empirical Positive Rate | Abs Calibration Gap |
|---|---:|---:|---:|---:|
| `[0.00, 0.10)` | `0` | `—` | `—` | `—` |
| `[0.10, 0.20)` | `13` | `0.1673` | `0.0769` | `0.0903` |
| `[0.20, 0.30)` | `89` | `0.2597` | `0.3146` | `0.0550` |
| `[0.30, 0.40)` | `193` | `0.3547` | `0.4301` | `0.0753` |
| `[0.40, 0.50)` | `289` | `0.4513` | `0.4810` | `0.0297` |
| `[0.50, 0.60)` | `311` | `0.5511` | `0.6109` | `0.0598` |
| `[0.60, 0.70)` | `220` | `0.6471` | `0.6955` | `0.0483` |
| `[0.70, 0.80)` | `132` | `0.7443` | `0.7803` | `0.0360` |
| `[0.80, 0.90)` | `27` | `0.8356` | `0.8889` | `0.0533` |
| `[0.90, 1.00]` | `4` | `0.9151` | `0.7500` | `0.1651` |

Notice how in every bin from `[0.20, 0.30)` through `[0.80, 0.90)`, empirical positive fraction exceeds mean predicted probability by `+3%` to `+7.5%` — directly confirming the `class_weight="balanced"` downward shift.

---

## 4. Confidence, Margin Distribution & Selective Prediction (Abstention)

Decision-boundary margin is defined as $\text{margin} = |P(y=1) - P(y=0)| = |2 P(y=1) - 1|$.

- **Official Test Probability Quantiles (`P(y=1)`):** `p10=0.3177`, `p25=0.4101`, `p50=0.5184`, `p75=0.6270`, `p90=0.7250` (`mean=0.5183, std=0.1509`)
- **Official Test Confidence (`max(p, 1-p)`):** `mean=0.6245`, `median=0.6093`, `p90=0.7486`
- **Fraction Currently Flagged Uncertain (`margin < 0.15`):** **`35.45%`** on official test (`453 / 1,278`), **`31.71%`** on validation (`405 / 1,277`)

### Coverage–Risk Trade-Off Across Margin Thresholds (Validation vs Official Test)

| Margin Threshold $\tau$ (`Confidence >=`) | Valid Coverage | Valid Abstain Rate | Valid Selective Acc | Valid Selective Risk | Test Coverage | Test Abstain Rate | Test Selective Acc | Test Selective Risk | Test Macro F1 (Retained) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `0.00` (`>= 0.500`) | `100.00%` | `0.00%` | `61.47%` | `38.53%` | `100.00%` | `0.00%` | `63.07%` | `36.93%` | `0.6262` |
| `0.05` (`>= 0.525`) | `88.88%` | `11.12%` | `63.17%` | `36.83%` | `88.11%` | `11.89%` | `64.12%` | `35.88%` | `0.6356` |
| `0.10` (`>= 0.550`) | `77.21%` | `22.79%` | `64.40%` | `35.60%` | `76.37%` | `23.63%` | `66.19%` | `33.81%` | `0.6556` |
| **`0.15` (`>= 0.575`)** *(current)* | **`68.29%`** | **`31.71%`** | **`65.94%`** | **`34.06%`** | **`64.55%`** | **`35.45%`** | **`67.03%`** | **`32.97%`** | **`0.6628`** |
| `0.20` (`>= 0.600`) | `57.40%` | `42.60%` | `67.39%` | `32.61%` | `53.05%` | `46.95%` | `68.73%` | `31.27%` | `0.6804` |
| `0.25` (`>= 0.625`) | `46.75%` | `53.25%` | `69.68%` | `30.32%` | `43.97%` | `56.03%` | `70.64%` | `29.36%` | `0.6985` |
| `0.30` (`>= 0.650`) | `38.06%` | `61.94%` | `72.22%` | `27.78%` | `34.90%` | `65.10%` | `72.87%` | `27.13%` | `0.7204` |
| `0.40` (`>= 0.700`) | `22.55%` | `77.45%` | `75.35%` | `24.65%` | `20.74%` | `79.26%` | `76.60%` | `23.40%` | `0.7547` |

Retained accuracy rises monotonically with margin (`63.07% -> 67.03% -> 72.87% -> 76.60%` on test), demonstrating that probability margins meaningfully order prediction reliability — even though absolute ceiling accuracy remains modest (~`63%` overall) on short political claims without world/factual grounding.

---

## 5. Cross-Validation & Speaker-Group Stability (`train_clean`, `n=10,248`)

| Cross-Validation Scheme | Accuracy (Mean ± Std) | Macro F1 (Mean ± Std) | ROC-AUC (Mean ± Std) | Brier Score (Mean ± Std) |
|---|---:|---:|---:|---:|
| **Stratified 5-Fold CV (`seed=42`)** | `0.6109 ± 0.0109` | `0.6070 ± 0.0104` | `0.6511 ± 0.0097` | `0.2316 ± 0.0027` |
| **Speaker-Grouped Stratified 5-Fold CV** | `0.6136 ± 0.0131` | `0.6097 ± 0.0134` | `0.6533 ± 0.0180` | `0.2313 ± 0.0049` |

Grouping folds strictly by speaker (`StratifiedGroupKFold`) does not degrade mean CV performance (`0.6136` vs `0.6109` accuracy), showing the text-only classifier does not rely trivially on speaker identity leakage, though speaker-grouped standard deviation across folds is slightly larger (`±0.0180` vs `±0.0097` ROC-AUC).

---

## 6. Key Baseline Limitations (Driving Milestone D)

1. **Modest Signal Ceiling & Calibration Shift:** Test accuracy is `63.07%` (`95% CI [60.56%, 65.65%]`), MCC `0.2531`, with `class_weight="balanced"` inducing a `+0.2138` calibration intercept shift and `0.0511` ECE.
2. **Domain & Task Mismatch:** LIAR consists of short (`~18` word) US PolitiFact political claims rated on a 6-point scale (`true..pants-fire`), not Indian news articles or headlines.
3. **Training-Set Internal Duplicates:** `src/ml/train.py` retains `21` duplicated cleaned statements inside `train.tsv` (including `4` label-conflicting groups).
4. **Legacy Experimental Code Defect:** `research/experimental/ml_evaluation.py` (unused by runtime) contains a duplicate/broken `abstention_analysis` override and is superseded by [src/ml/evaluate.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/src/ml/evaluate.py).
