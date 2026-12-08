"""Regression and mathematical invariant tests for src.ml.audit and src.ml.evaluate."""

from __future__ import annotations

import numpy as np

from src.ml.audit import LIAR_SIX_CLASSES, audit_liar_splits, prepare_leakage_audited_splits
from src.ml.evaluate import (
    bootstrap_binary_metrics,
    compute_abstention_curve,
    compute_binary_classification_metrics,
    compute_multiclass_metrics,
    mcnemar_test,
    paired_bootstrap_diff,
)


def test_liar_leakage_audit_and_strict_deduplication() -> None:
    audit = audit_liar_splits("data/liar")
    assert audit["file_provenance"]["train"]["quote_none_row_count"] == 10269
    assert audit["file_provenance"]["valid"]["quote_none_row_count"] == 1284
    assert audit["file_provenance"]["test"]["quote_none_row_count"] == 1283
    assert (
        audit["cross_split_overlap"]["train_to_valid"][
            "target_rows_with_exact_clean_match_in_source"
        ]
        == 7
    )
    assert (
        audit["cross_split_overlap"]["train_to_test"][
            "target_rows_with_exact_clean_match_in_source"
        ]
        == 5
    )

    tr, va, te, counts = prepare_leakage_audited_splits("data/liar")
    assert counts["exclusions"]["train_internal_duplicates"] == 21
    assert counts["exclusions"]["valid_colliding_with_train"] == 7
    assert counts["exclusions"]["test_colliding_with_train"] == 5
    assert len(tr) == 10248
    assert len(va) == 1277
    assert len(te) == 1278

    tr_set = set(tr["clean_text"])
    va_set = set(va["clean_text"])
    te_set = set(te["clean_text"])
    assert not (tr_set & va_set)
    assert not (tr_set & te_set)
    assert not (va_set & te_set)


def test_binary_evaluation_metrics_mathematical_identities() -> None:
    y_true = np.array([0, 0, 0, 0, 1, 1, 1, 1, 1, 1])
    y_prob = np.array([0.1, 0.2, 0.6, 0.3, 0.9, 0.8, 0.7, 0.4, 0.55, 0.85])
    # Predictions at 0.5: [0, 0, 1, 0, 1, 1, 1, 0, 1, 1] -> TN=3, FP=1, FN=1, TP=5
    res = compute_binary_classification_metrics(y_true, y_prob)
    assert res["error"]["confusion_matrix"] == [[3, 1], [1, 5]]
    assert abs(res["core"]["accuracy"] - 0.8) < 1e-12
    assert abs(res["error"]["false_positive_rate"] - 0.25) < 1e-12
    assert abs(res["error"]["specificity"] - 0.75) < 1e-12
    assert abs(res["error"]["sensitivity"] - (5.0 / 6.0)) < 1e-12
    assert abs(res["error"]["false_negative_rate"] - (1.0 / 6.0)) < 1e-12
    assert 0.0 <= res["calibration"]["ece"] <= 1.0
    assert 0.0 <= res["calibration"]["brier_score"] <= 1.0

    curve = compute_abstention_curve(y_true, y_prob, margin_thresholds=(0.0, 0.15, 0.30))
    assert len(curve) == 3
    for row in curve:
        assert abs(row["coverage"] + row["abstention_rate"] - 1.0) < 1e-12
        if row["selective_accuracy"] is not None:
            assert abs(row["selective_accuracy"] + row["selective_risk"] - 1.0) < 1e-12


def test_bootstrap_mcnemar_and_multiclass_evaluation() -> None:
    y_true = np.array([0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 1, 0])
    prob_a = np.array([0.2, 0.7, 0.4, 0.8, 0.3, 0.6, 0.7, 0.3, 0.1, 0.9, 0.8, 0.4])
    prob_b = np.array([0.1, 0.8, 0.3, 0.9, 0.2, 0.7, 0.3, 0.4, 0.2, 0.85, 0.9, 0.3])

    boot1 = bootstrap_binary_metrics(y_true, prob_a, n_bootstrap=100, seed=42)
    boot2 = bootstrap_binary_metrics(y_true, prob_a, n_bootstrap=100, seed=42)
    assert boot1 == boot2
    for metric_stats in boot1.values():
        assert metric_stats["ci95_low"] <= metric_stats["point"] <= metric_stats["ci95_high"]

    mc = mcnemar_test(y_true, (prob_a >= 0.5).astype(int), (prob_b >= 0.5).astype(int))
    assert mc["n01_b_better"] == 1
    assert mc["n10_a_better"] == 0
    assert abs(mc["p_value"] - 1.0) < 1e-12

    paired = paired_bootstrap_diff(y_true, prob_a, prob_b, n_bootstrap=50, seed=42)
    assert "delta_roc_auc" in paired

    # Multiclass helper smoke check
    y_labels = list(LIAR_SIX_CLASSES) * 2
    probs_6 = np.full((12, 6), 1.0 / 6.0)
    for i in range(12):
        probs_6[i, i % 6] = 0.5
        probs_6[i] /= probs_6[i].sum()
    mc_res = compute_multiclass_metrics(y_labels, probs_6, LIAR_SIX_CLASSES)
    assert mc_res["accuracy"] == 1.0
    assert mc_res["macro_f1"] == 1.0
