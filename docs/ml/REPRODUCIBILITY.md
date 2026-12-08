# NewsLens India — ML Evaluation & Experiment Reproducibility Guide

**Milestone:** D — Model Optimization Experiments  
**Date:** 2026-12-09

---

## 1. Environment & Dependency Pinning

Verified execution environment for all Milestone C & D scripts:

- **OS:** Windows 11 (`x86_64`)
- **Python:** `3.13.9` (`.venv\Scripts\python.exe`)
- **Core Libraries:** `scikit-learn==1.7.2`, `numpy==2.5.2`, `pandas==2.3.0`, `scipy==1.17.1`, `joblib==1.5.2`
- **Random Seed:** `42` across splits, classifiers, and stratified bootstrapping (`np.random.default_rng(42)`)

*Serialization Compatibility Note:* Shipped artifacts in `models/` were pickled under `scikit-learn 1.9.1`. When unpickled under runtime `1.7.2`, [predict.py](file:///C:/Users/ASUS/Desktop/02_SOFTWARE_PROJECTS/NewsLens-India/src/ml/predict.py) applies `classifier.multi_class = "auto"`. Deterministic refitting under `scikit-learn 1.7.2` reproduces identical test predictions (`max |ΔP| = 0.0`, agreement `1.0000`).

---

## 2. Input Data Checksums (`data/liar/`)

Verify raw LIAR partition integrity before running experiments:

- `data/liar/train.tsv`: `2,418,434` bytes, `10,269` rows (`QUOTE_NONE`), SHA-256 `a4256f0c6519a12a98a6cb3f242579851c9f3b8719f3f6c3ddcee1ef3aec1daa`
- `data/liar/valid.tsv`: `302,840` bytes, `1,284` rows (`QUOTE_NONE`), SHA-256 `6c06cd41e97f4ac8b179b458258dce53564f11498caded73844d052e78fd47fe`
- `data/liar/test.tsv`: `302,401` bytes, `1,283` rows (`QUOTE_NONE`), SHA-256 `2e627fd51adae210237bfa0f0b26e08cd1c3fdfb2c760a42e50a7c346860d0dc`

*(Always parse with `quoting=csv.QUOTE_NONE`; default CSV quote handling drops 29 train rows and 16 test rows due to unmatched quotes.)*

---

## 3. Exact Reproduction Commands

Run from repository root in PowerShell (using `.venv\Scripts\python.exe`):

1. **Verify Artifact Integrity & ML Unit Tests:**
   ```powershell
   .venv\Scripts\python.exe -m pytest tests/test_ml_evaluation.py tests/test_ml_phase4.py tests/test_model_integrity.py -q
   ```
2. **Reproduce Milestone C Baseline Audit & Leakage Snapshot (`docs/ml/baseline_snapshot.json`):**
   ```powershell
   .venv\Scripts\python.exe scripts/run_ml_baseline_audit.py
   ```
3. **Reproduce Milestone D 64-Candidate Benchmark, 6-Class Study & Error Slices (`docs/ml/experiment_results.json`):**
   ```powershell
   .venv\Scripts\python.exe scripts/run_ml_experiments.py
   ```
4. **Verify Production Artifact Manifest Checksums (`models/manifest.json`):**
   ```powershell
   .venv\Scripts\python.exe -c "from src.ml.predict import FakeNewsScreeningModel; m = FakeNewsScreeningModel(); assert m.integrity_verified and m.is_ready"
   ```

*(None of the evaluation or experiment scripts overwrite `models/classifier.joblib`, `models/tfidf_vectorizer.joblib`, or `models/manifest.json`.)*
