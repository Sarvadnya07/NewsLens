"""Reproducible Milestone C baseline preservation, dataset audit, and statistical evaluation script."""

from __future__ import annotations

import json
import platform
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ml.audit import (  # noqa: E402
    audit_liar_splits,
    file_sha256,
    prepare_leakage_audited_splits,
)
from src.ml.evaluate import (  # noqa: E402
    bootstrap_binary_metrics,
    compute_abstention_curve,
    compute_binary_classification_metrics,
)
from src.ml.train import load_and_prepare_dataset  # noqa: E402


def _evaluate_split(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    n_bootstrap: int = 2000,
    seed: int = 42,
) -> Dict[str, Any]:
    return {
        "metrics": compute_binary_classification_metrics(y_true, y_prob),
        "abstention_curve": compute_abstention_curve(y_true, y_prob),
        "bootstrap_ci95": bootstrap_binary_metrics(
            y_true, y_prob, n_bootstrap=n_bootstrap, seed=seed
        ),
    }


def _cv_baseline_stability(
    texts: np.ndarray,
    labels: np.ndarray,
    groups: np.ndarray,
    seed: int = 42,
) -> Dict[str, Any]:
    """Run StratifiedKFold and speaker-grouped StratifiedGroupKFold on clean train set."""
    results: Dict[str, Any] = {}
    for cv_name, splitter, use_groups in (
        ("stratified_5fold", StratifiedKFold(n_splits=5, shuffle=True, random_state=seed), False),
        ("speaker_group_5fold", StratifiedGroupKFold(n_splits=5), True),
    ):
        fold_accs = []
        fold_f1s = []
        fold_rocs = []
        fold_briers = []
        iterator = (
            splitter.split(texts, labels, groups) if use_groups else splitter.split(texts, labels)
        )
        for train_idx, val_idx in iterator:
            vec = TfidfVectorizer(max_features=10000, ngram_range=(1, 2), sublinear_tf=True)
            x_tr = vec.fit_transform(texts[train_idx])
            x_va = vec.transform(texts[val_idx])
            clf = LogisticRegression(
                C=1.0, class_weight="balanced", random_state=seed, max_iter=1000
            )
            clf.fit(x_tr, labels[train_idx])
            probs = clf.predict_proba(x_va)[:, 1]
            m = compute_binary_classification_metrics(labels[val_idx], probs)
            fold_accs.append(m["core"]["accuracy"])
            fold_f1s.append(m["core"]["macro_f1"])
            fold_rocs.append(m["ranking"]["roc_auc"])
            fold_briers.append(m["calibration"]["brier_score"])
        results[cv_name] = {
            "accuracy_mean": float(np.mean(fold_accs)),
            "accuracy_std": float(np.std(fold_accs, ddof=1)),
            "macro_f1_mean": float(np.mean(fold_f1s)),
            "macro_f1_std": float(np.std(fold_f1s, ddof=1)),
            "roc_auc_mean": float(np.mean(fold_rocs)),
            "roc_auc_std": float(np.std(fold_rocs, ddof=1)),
            "brier_mean": float(np.mean(fold_briers)),
            "brier_std": float(np.std(fold_briers, ddof=1)),
            "folds": {
                "accuracy": fold_accs,
                "macro_f1": fold_f1s,
                "roc_auc": fold_rocs,
                "brier_score": fold_briers,
            },
        }
    return results


def main() -> None:
    models_dir = ROOT / "models"
    manifest = json.loads((models_dir / "manifest.json").read_text(encoding="utf-8"))
    existing_eval = json.loads((models_dir / "evaluation_metrics.json").read_text(encoding="utf-8"))

    # Load shipped baseline artifacts without modifying them on disk
    with warnings.catch_warnings(record=True) as captured_warnings:
        warnings.simplefilter("always")
        shipped_vec = joblib.load(models_dir / "tfidf_vectorizer.joblib")
        shipped_clf = joblib.load(models_dir / "classifier.joblib")
    if not hasattr(shipped_clf, "multi_class"):
        shipped_clf.multi_class = "auto"
    warning_messages = sorted(
        {f"{type(w.message).__name__}: {w.message}" for w in captured_warnings}
    )

    # 1. Dataset audit
    dataset_audit = audit_liar_splits(ROOT / "data" / "liar", near_dup_threshold=0.90)

    # 2. Load current train.py canonical splits (raw valid/test with train collisions removed)
    train_legacy, valid_legacy, test_legacy, legacy_dedup = load_and_prepare_dataset()

    # Load strict zero-leakage partitions
    train_clean, valid_clean, test_clean, clean_dedup = prepare_leakage_audited_splits(
        ROOT / "data" / "liar",
        deduplicate_within_train=True,
        deduplicate_across_eval_splits=True,
    )

    # Raw untouched valid and test
    from src.ml.train import load_canonical_tsv, map_binary_label
    from src.preprocessing.cleaner import clean_text

    valid_raw = load_canonical_tsv(str(ROOT / "data" / "liar" / "valid.tsv")).copy()
    test_raw = load_canonical_tsv(str(ROOT / "data" / "liar" / "test.tsv")).copy()
    for frame in (valid_raw, test_raw):
        frame["clean_text"] = frame["statement"].fillna("").astype(str).map(clean_text)
        frame["binary_label"] = frame["label"].map(map_binary_label).astype(int)

    # Score shipped model across legacy, raw, and strict-clean partitions
    pos_idx = int(list(shipped_clf.classes_).index(1))
    shipped_valid_legacy_prob = shipped_clf.predict_proba(
        shipped_vec.transform(valid_legacy["cleaned"])
    )[:, pos_idx]
    shipped_test_legacy_prob = shipped_clf.predict_proba(
        shipped_vec.transform(test_legacy["cleaned"])
    )[:, pos_idx]
    shipped_test_raw_prob = shipped_clf.predict_proba(
        shipped_vec.transform(test_raw["clean_text"])
    )[:, pos_idx]
    shipped_valid_clean_prob = shipped_clf.predict_proba(
        shipped_vec.transform(valid_clean["clean_text"])
    )[:, pos_idx]
    shipped_test_clean_prob = shipped_clf.predict_proba(
        shipped_vec.transform(test_clean["clean_text"])
    )[:, pos_idx]

    # 3. Deterministic sklearn 1.7.2 baseline refit on identical legacy partitions (memory only)
    refit_vec_legacy = TfidfVectorizer(max_features=10000, ngram_range=(1, 2), sublinear_tf=True)
    x_tr_leg = refit_vec_legacy.fit_transform(train_legacy["cleaned"])
    refit_clf_legacy = LogisticRegression(
        C=1.0, class_weight="balanced", random_state=42, max_iter=1000
    )
    refit_clf_legacy.fit(x_tr_leg, train_legacy["target"])
    refit_test_legacy_prob = refit_clf_legacy.predict_proba(
        refit_vec_legacy.transform(test_legacy["cleaned"])
    )[:, 1]
    refit_valid_legacy_prob = refit_clf_legacy.predict_proba(
        refit_vec_legacy.transform(valid_legacy["cleaned"])
    )[:, 1]
    max_prob_delta_test = float(np.max(np.abs(shipped_test_legacy_prob - refit_test_legacy_prob)))
    pred_agreement_test = float(
        np.mean((shipped_test_legacy_prob >= 0.5) == (refit_test_legacy_prob >= 0.5))
    )

    # 4. Deterministic baseline refit on strict zero-leakage partitions
    refit_vec_clean = TfidfVectorizer(max_features=10000, ngram_range=(1, 2), sublinear_tf=True)
    x_tr_clean = refit_vec_clean.fit_transform(train_clean["clean_text"])
    refit_clf_clean = LogisticRegression(
        C=1.0, class_weight="balanced", random_state=42, max_iter=1000
    )
    refit_clf_clean.fit(x_tr_clean, train_clean["binary_label"])
    refit_valid_clean_prob = refit_clf_clean.predict_proba(
        refit_vec_clean.transform(valid_clean["clean_text"])
    )[:, 1]
    refit_test_clean_prob = refit_clf_clean.predict_proba(
        refit_vec_clean.transform(test_clean["clean_text"])
    )[:, 1]

    # 5. Cross-validation & speaker-group stability on clean train set
    speaker_groups = (
        train_clean["speaker"].fillna("unknown").astype(str).str.strip().replace("", "unknown")
    )
    cv_stability = _cv_baseline_stability(
        train_clean["clean_text"].to_numpy(),
        train_clean["binary_label"].to_numpy(),
        speaker_groups.to_numpy(),
        seed=42,
    )

    snapshot: Dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scipy": scipy.__version__,
            "joblib": joblib.__version__,
        },
        "baseline_manifest": manifest,
        "artifact_metadata": {
            "classifier_path": "models/classifier.joblib",
            "classifier_sha256": file_sha256(models_dir / "classifier.joblib"),
            "classifier_bytes": (models_dir / "classifier.joblib").stat().st_size,
            "vectorizer_path": "models/tfidf_vectorizer.joblib",
            "vectorizer_sha256": file_sha256(models_dir / "tfidf_vectorizer.joblib"),
            "vectorizer_bytes": (models_dir / "tfidf_vectorizer.joblib").stat().st_size,
            "unpickle_warnings_under_runtime_sklearn": warning_messages,
            "vectorizer_params": {
                k: str(v) if isinstance(v, type) else v for k, v in shipped_vec.get_params().items()
            },
            "vectorizer_vocab_size": len(shipped_vec.vocabulary_),
            "classifier_runtime_state": {
                "C": float(shipped_clf.__dict__.get("C", 1.0)),
                "class_weight": shipped_clf.__dict__.get("class_weight"),
                "random_state": shipped_clf.__dict__.get("random_state"),
                "solver": shipped_clf.__dict__.get("solver"),
                "max_iter": shipped_clf.__dict__.get("max_iter"),
                "n_iter": shipped_clf.__dict__.get("n_iter_").tolist()
                if hasattr(shipped_clf, "n_iter_")
                else None,
                "n_features_in": int(getattr(shipped_clf, "n_features_in_", 0)),
                "intercept": float(shipped_clf.intercept_[0]),
                "classes": shipped_clf.classes_.tolist(),
            },
        },
        "legacy_recorded_evaluation_metrics": existing_eval,
        "dataset_audit": dataset_audit,
        "partition_protocols": {
            "legacy_protocol": {
                "train_count": len(train_legacy),
                "valid_count": len(valid_legacy),
                "test_count": len(test_legacy),
                "deduplication": legacy_dedup,
            },
            "strict_zero_leakage_protocol": clean_dedup,
        },
        "reproducibility_check_shipped_1_9_1_vs_refit_1_7_2": {
            "legacy_test_max_abs_prob_diff": max_prob_delta_test,
            "legacy_test_prediction_agreement": pred_agreement_test,
        },
        "evaluations": {
            "shipped_baseline_legacy_valid": _evaluate_split(
                valid_legacy["target"].to_numpy(), shipped_valid_legacy_prob
            ),
            "shipped_baseline_legacy_test": _evaluate_split(
                test_legacy["target"].to_numpy(), shipped_test_legacy_prob
            ),
            "shipped_baseline_raw_test": _evaluate_split(
                test_raw["binary_label"].to_numpy(), shipped_test_raw_prob
            ),
            "shipped_baseline_strict_clean_valid": _evaluate_split(
                valid_clean["binary_label"].to_numpy(), shipped_valid_clean_prob
            ),
            "shipped_baseline_strict_clean_test": _evaluate_split(
                test_clean["binary_label"].to_numpy(), shipped_test_clean_prob
            ),
            "refit_1_7_2_legacy_valid": _evaluate_split(
                valid_legacy["target"].to_numpy(), refit_valid_legacy_prob
            ),
            "refit_1_7_2_legacy_test": _evaluate_split(
                test_legacy["target"].to_numpy(), refit_test_legacy_prob
            ),
            "refit_1_7_2_strict_clean_valid": _evaluate_split(
                valid_clean["binary_label"].to_numpy(), refit_valid_clean_prob
            ),
            "refit_1_7_2_strict_clean_test": _evaluate_split(
                test_clean["binary_label"].to_numpy(), refit_test_clean_prob
            ),
        },
        "train_cv_stability_clean": cv_stability,
    }

    out_path = ROOT / "docs" / "ml" / "baseline_snapshot.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    print(f"Wrote baseline snapshot to {out_path}")


if __name__ == "__main__":
    main()
