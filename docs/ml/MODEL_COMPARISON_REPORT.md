# NewsLens India — Model Comparison, Ablation & Promotion Report

**Milestone:** D — Model Optimization Experiments  
**Date:** 2026-12-09  
**Branch:** `ml/milestone-d-optimization-experiments`  
**Experiment Artifact:** [experiment_results.json](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/docs/ml/experiment_results.json)  
**Benchmark Script:** [run_ml_experiments.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/scripts/run_ml_experiments.py)

---

## 1. Experimental Protocol (Strict Zero-Leakage & No Test Leakage)

All 64 binary candidate pipelines were trained under identical preprocessing (`clean_text`) and fixed seed (`42`) on the **strict zero-leakage LIAR training partition** (`train_clean = 10,248` rows after deduplicating `21` internal duplicates). Hyperparameter & architecture selection used **only `valid_clean` (`n = 1,277`)** and **5-fold cross-validation (`StratifiedKFold` & speaker-grouped `StratifiedGroupKFold`) on `train_clean`**. The official test partition (`test_clean = 1,278`) was locked during selection and evaluated **once** at the end for final comparison and statistical testing.

---

## 2. Validation Leaderboard by Model Family (`valid_clean`, `n = 1,277`)

Best representative configuration from each evaluated model / feature family (sorted by validation `ROC-AUC`):

| Rank / Model ID | Family & Configuration | Valid Acc | Valid Bal Acc | Valid Macro F1 | Valid ROC-AUC | Valid Brier | Valid LogLoss | Valid ECE | Cal Intercept |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **1. `char_wb_3_5_30k_min3_logreg_unw_c0.25`** | `char_wb (3,5)`, 30k, min_df=3 + LogReg (`unw, C=0.25`) | `0.6194` | `0.6103` | `0.5977` | **`0.6871`** | `0.2274` | `0.6460` | `0.0548` | `-0.298` |
| **3. `word_char_union_25k_25k_logreg_bal_c0.25`** | `FeatureUnion(word(1,2)+char_wb(3,5))` + LogReg (`bal, C=0.25`) | `0.6343` | `0.6344` | `0.6340` | `0.6859` | `0.2244` | `0.6395` | `0.0391` | `+0.077` |
| **6. `char_wb_3_5_30k_min3_logreg_bal_c0.5`** | `char_wb (3,5)`, 30k + LogReg (`bal, C=0.5`) | **`0.6406`** | **`0.6411`** | **`0.6405`** | `0.6844` | `0.2243` | `0.6389` | `0.0358` | `+0.089` |
| **7. `word_char_union_25k_25k_logreg_bal_c0.5`** | `FeatureUnion(word+char)` + LogReg (`bal, C=0.5`) | `0.6304` | `0.6298` | `0.6297` | `0.6811` | **`0.2243`** | **`0.6385`** | `0.0346` | `+0.072` |
| **9. `word_char_linsvc_c0.1_isotonic`** | `FeatureUnion` + `Calibrated LinearSVC (C=0.1, isotonic)` | `0.6273` | `0.6206` | `0.6153` | `0.6798` | `0.2256` | `0.6413` | `0.0415` | `-0.196` |
| **12. `char_wb_3_5_30k_min3_logreg_bal_c1.0`** *(valid-selected)* | `char_wb (3,5)`, 30k + LogReg (`bal, C=1.0`) | `0.6351` | `0.6351` | `0.6348` | `0.6780` | `0.2249` | `0.6395` | `0.0330` | `+0.086` |
| **13. `word_1_2_25k_min2_logreg_bal_c0.25`** | `word (1,2)`, 25k, min_df=2 + LogReg (`bal, C=0.25`) | `0.6273` | `0.6273` | `0.6270` | `0.6778` | `0.2298` | `0.6517` | `0.0546` | `+0.070` |
| **`word25k_min2_linsvc_c0.1_sigmoid`** | `word (1,2)`, 25k + `Calibrated LinearSVC (C=0.1, sigmoid)` | `0.6273` | `0.6153` | `0.6153` | `0.6757` | `0.2269` | `0.6439` | `0.0392` | `—` |
| **`word10k_logreg_unw_c0.25`** | `word (1,2)`, 10k + LogReg (`unw, C=0.25`) | `0.6233` | `—` | `0.5981` | `0.6747` | `0.2306` | `—` | `0.0526` | `—` |
| **`word_1_2_25k_min2_cnb_a2.0`** | `word (1,2)`, 25k + `ComplementNB(alpha=2.0)` | `0.6233` | `—` | `0.6040` | `0.6681` | `0.2312` | `—` | `0.0540` | `—` |
| **`word_1_2_25k_min2_mnb_a2.0`** | `word (1,2)`, 25k + `MultinomialNB(alpha=2.0)` | `0.5795` | `—` | `0.5116` | `0.6681` | `0.2404` | `—` | `0.1084` | `—` |
| **`baseline_word_logreg_bal_c1.0`** *(Current Production)* | `word (1,2)`, 10k, min_df=1 + LogReg (`bal, C=1.0`) | `0.6132` | `0.6125` | `0.6125` | `0.6662` | `0.2285` | `0.6480` | **`0.0260`** | `+0.073` |

*Key Validation Observation:* Notice that `unweighted` LogisticRegression (`class_weight=None`) suffers severe threshold-0.5 majority bias on validation (`negative` calibration intercept `-0.298` to `-0.370`, lowering Macro-F1 to `0.588–0.598`) because LIAR validation is `52.0%` positive whereas train is `56.2%` positive! Meanwhile, `class_weight="balanced"` keeps Macro-F1 and Balanced Accuracy tightly aligned and achieves the lowest validation ECE (`0.0260` on the baseline!).

---

## 3. Cross-Validation Stability & Untouched Official Test Comparison

To prevent overfitting selection decisions to a single validation split (`n = 1,277`), we compare 5-fold cross-validation (`train_clean`, `n = 10,248`) and then perform the single untouched `test_clean` (`n = 1,278`) evaluation:

### 3.1 Training 5-Fold Cross-Validation (`n = 10,248`)

| Candidate | Stratified 5-Fold Acc | Stratified 5-Fold Macro F1 | Stratified 5-Fold ROC-AUC | Speaker-Group 5-Fold ROC-AUC | Stratified Brier |
|---|---:|---:|---:|---:|---:|
| **`baseline_word_logreg_bal_c1.0`** | **`0.6109 ± 0.0109`** | **`0.6070 ± 0.0104`** | `0.6511 ± 0.0097` | `0.6533 ± 0.0180` | `0.2316 ± 0.0027` |
| `word_char_union_25k_25k_logreg_bal_c0.5` | `0.6085 ± 0.0103` | `0.6050 ± 0.0102` | **`0.6528 ± 0.0105`** | **`0.6545 ± 0.0173`** | **`0.2312 ± 0.0027`** |
| `char_wb_3_5_30k_min3_logreg_bal_c0.5` | `0.6035 ± 0.0125` | `0.6013 ± 0.0122` | `0.6482 ± 0.0113` | `0.6493 ± 0.0168` | `0.2327 ± 0.0023` |
| `char_wb_3_5_30k_min3_logreg_bal_c1.0` | `0.6021 ± 0.0102` | `0.5993 ± 0.0102` | `0.6432 ± 0.0113` | `0.6442 ± 0.0146` | `0.2343 ± 0.0029` |

### 3.2 Untouched Official Test Comparison (`test_clean`, `n = 1,278`)

| Metric | Production Baseline (`baseline_word_logreg_bal_c1.0`) | Valid-Selected Candidate (`char_wb_3_5_30k_min3_logreg_bal_c1.0`) | Difference (`Candidate - Baseline`) |
|---|---:|---:|---:|
| **Accuracy** `[95% CI]` | **`0.6299`** `[0.6049, 0.6557]` | `0.6142` `[0.5869, 0.6401]` | `-0.0157` (`CI [-0.0383, +0.0071]`) |
| **Balanced Accuracy** | **`0.6265`** | `0.6108` | `-0.0157` |
| **Macro F1** `[95% CI]` | **`0.6255`** `[0.6001, 0.6512]` | `0.6098` `[0.5824, 0.6363]` | `-0.0157` (`CI [-0.0384, +0.0078]`) |
| **MCC** | **`0.2517`** | `0.2203` | `-0.0314` |
| **ROC-AUC** `[95% CI]` | **`0.6727`** `[0.6427, 0.7017]` | `0.6574` `[0.6267, 0.6872]` | `-0.0153` (`CI [-0.0317, +0.0010]`) |
| **PR-AUC (`Class 1`)** | **`0.7176`** | `0.6992` | `-0.0184` |
| **Brier Score** *(lower better)* | **`0.2258`** | `0.2299` | `+0.0041` (`CI [-0.0000, +0.0082]`) |
| **Log Loss** *(lower better)* | **`0.6424`** | `0.6514` | `+0.0090` (`CI [+0.0002, +0.0180]`) |
| **ECE (10 bins)** | `0.0506` | `0.0499` | `-0.0007` |
| **Confusion Matrix** | `[[333, 221], [252, 472]]` | `[[324, 230], [263, 461]]` | — |

**Exact Two-Sided McNemar Test (`test_clean`, `n = 1,278`):** `n01 (candidate right, baseline wrong) = 103`, `n10 (baseline right, candidate wrong) = 123`, `p = 0.2062`.

**Critical Scientific Finding:** Even though `char_wb` scored +1.18 pp ROC-AUC / +2.23 pp Macro-F1 higher on the single validation split (`n=1,277`), **5-fold cross-validation (`0.6432` vs `0.6511`) and the untouched official test set (`0.6574` vs `0.6727`) both showed the baseline generalization is equal or stronger**, confirming validation variance alone cannot justify promoting `char_wb`.

---

## 4. Separate 6-Class LIAR Experiment (`pants-fire..true`)

| Model (`6-Class Training`) | Valid 6-Cls Acc | Valid 6-Cls Macro-F1 | Valid Collapsed Binary F1 / AUC | Test 6-Cls Acc | Test 6-Cls Macro-F1 | Test 6-Cls OVR AUC | Test Collapsed Binary F1 / AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`six_word10k_logreg_bal_c1.0`** | `0.2482` | **`0.2494`** | `0.6272 / 0.6699` | `0.2402` | **`0.2386`** | `0.6073` | `0.6214 / 0.6737` |
| `six_word25k_logreg_unw_c0.5` | `0.2529` | `0.2152` | `0.5994 / 0.6743` | `0.2527` | `0.2129` | **`0.6119`** | `0.5780 / 0.6722` |
| `six_word_char_logreg_unw_c0.5` | `0.2475` | `0.2329` | `0.6285 / 0.6815` | `0.2488` | `0.2200` | `0.6098` | `0.5982 / 0.6684` |
| `six_word25k_mnb_a1.0` | `0.2381` | `0.1790` | `0.5050 / 0.6664` | `0.2457` | `0.1816` | `0.6092` | `0.5067 / 0.6690` |
| `six_word_char_linsvc_c0.25_sig` | `0.2514` | `0.2241` | `0.5455 / 0.6768` | **`0.2535`** | `0.2161` | `0.5948` | `0.5330 / 0.6649` |

- Random guessing among 6 classes is `16.67%`; short text-only linear classifiers reach only `24.0–25.4%` exact 6-way accuracy (`~0.24` Macro-F1).
- Collapsing 6-class predicted probabilities `P(half-true) + P(mostly-true) + P(true)` yields Test Binary ROC-AUC `0.6737` and Macro-F1 `0.6214`, virtually indistinguishable from direct binary LogisticRegression (`0.6727` AUC / `0.6255` Macro-F1). Thus preserving binary screening without claiming 6-level truth precision is justified.

---

## 5. Indian-News Domain Dataset Audit & Cross-Lingual Safety Check (Section 2.7)

### 5.1 Audited Candidate Indian Misinformation Benchmarks

| Dataset | Origin & Citation | Size & Span | Label Methodology | Access / License / Limitations for NewsLens |
|---|---|---|---|---|
| **IFND (Indian Fake News Dataset)** | Sharma & Garg (2021), *Complex & Intelligent Systems* | ~56,713 multimodal items (2013–2021) | Scraped from Indian fact-checkers/news outlets + **algorithmic synthetic augmentation** of fake items | **Academic/research-only** via Kaggle/GitHub researcher repos; synthetic fake augmentation introduces artificial phrasing artifacts; image+text scope differs from live RSS headlines |
| **Constraint@AAAI-2021 COVID-19** | Patwa et al. (2021), CONSTRAINT / AAAI | 10,700 English social/news posts (52.3% real / 47.7% fake) | Human-annotated COVID-19 social posts & articles | Publicly open for research; **narrow single-topic/era shift** (2020–2021 COVID-19 pandemic only — high score ~93–95% reflects pandemic vocabulary separation, not general Indian politics/economy news) |
| **FactDrill** | AAAI ICWSM (IIIT-H) | 22,435 social media samples (2013–2020), 13 languages | Aggregated from 11 IFCN Indian fact-checking outlets | Request/restricted academic availability for media artifacts; predominantly social media claims & multilingual scripts |
| **FakeNewsIndia** | *Computer Communications* | 4,803 incidents (2016–2019) from 6 fact-checkers | Scraped debunked/real incidents + social metadata | Research sharing; no negative-class parity guarantee across contemporary general news |

**Honest Domain Evaluation Statement:** Because no open, permissively licensed, contemporary (2025–2026) multi-annotator verified general Indian news test set is bundled in this repository — and fabricating labels or conflating synthetic/pandemic benchmarks with general Indian reporting accuracy violates academic integrity — **NewsLens India explicitly does NOT claim any Indian-news accuracy percentage** and discloses US LIAR domain shift on every UI prediction card.

### 5.2 Empirical Out-of-Domain Stress Check (`data/fact_checks.json` & `data/newslens.db`)

Running both the Word baseline and `char_wb` candidate on local corpora measures abstention safety (without fabricating accuracy labels):

| Local Indian Subset (`n`) | Baseline Word `insufficient_signal` | Baseline Total Uncertain (`margin<0.15` or OOV) | `char_wb` Candidate `insufficient_signal` | `char_wb` Regional Lower-Veracity Bias |
|---|---:|---:|---:|---:|
| **Curated Indian Debunked Claims (`fact_checks.json`, `n=8`)** | `0 / 8` (`0.0%`) | `5 / 8` (`62.5%`) *(5/8 `< 0.5`)* | `0 / 8` (`0.0%`) | `4 / 8` (`50.0% < 0.5`) |
| **All Local News Corpus (`data/newslens.db`, `n=2,959`)** | `195 / 2,959` (`6.59%`) | `50.46%` | `130 / 2,959` (`4.39%`) | `58.43%` |
| **English Indian Articles (`n=2,586`)** | `1 / 2,586` (`0.04%`) | `46.71%` | `0 / 2,586` (`0.0%`) | `57.31%` |
| **Regional / Non-ASCII Indian Articles (`Hindi/Marathi/Bengali`, `n=373`)** | **`194 / 373` (`52.01%`)** | **`76.41%`** | **`130 / 373` (`34.85%`)** | **`70.37%` classified suspect** |

Notice how `word`-level TF-IDF triggers `insufficient_signal` (`X.nnz == 0`) on `52.01%` of Hindi/Marathi/Bengali articles (flagging `76.41%` uncertain overall), whereas `char_wb` matches punctuation/numerals/ASCII fragments (`mean_nnz = 21.1` vs `1.14`), eroding cross-lingual abstention protection and scoring `70.37%` of non-ASCII regional articles as lower-veracity!

---

## 6. Model Promotion Decision (Section 2.9 Verdict: **KEEP CURRENT BASELINE**)

**Decision:** **Do NOT replace `liar-tfidf-logreg-v1.0` (`models/classifier.joblib` & `models/tfidf_vectorizer.joblib`).**

Justification per Section 2.9 checklist:
1. **Test Evidence:** Validation improvements did not hold on untouched `test_clean` (`char_wb` dropped `-1.57` pp Accuracy, `-1.53` pp ROC-AUC; McNemar `p = 0.2062`; paired bootstrap `ΔMacro-F1 CI [-0.0384, +0.0078]`).
2. **Cross-Validation:** No candidate exceeded the baseline meaningfully across 5-fold Stratified & Speaker-Group CV (`word+char` `ROC-AUC = 0.6528 ± 0.0105` vs `0.6511 ± 0.0097` baseline — inside 0.2 SD noise).
3. **Domain & Runtime Compatibility:** Word-only TF-IDF preserves superior cross-lingual `insufficient_signal` gating on non-ASCII regional Indian articles (`52.01%` vs `34.85%`), avoids breaking `FakeNewsScreeningModel.get_influential_tokens()` word token attribution, and passes all 442+ unit/contract tests (`max |Δprob| = 0.0` vs deterministic sklearn `1.7.2` refit).
