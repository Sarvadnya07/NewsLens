"""Comprehensive statistical, calibration, and selective-prediction evaluation utilities."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    cohen_kappa_score,
    confusion_matrix,
    f1_score,
    log_loss,
    matthews_corrcoef,
    precision_score,
    recall_score,
    roc_auc_score,
)


def _safe_div(num: float, den: float) -> float:
    return float(num / den) if den != 0 else 0.0


def _clip_probs(probs: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    return np.clip(np.asarray(probs, dtype=float), eps, 1.0 - eps)


def compute_calibration_curve_stats(
    y_true: Sequence[int] | np.ndarray,
    y_prob: Sequence[float] | np.ndarray,
    n_bins: int = 10,
) -> Dict[str, Any]:
    """Compute ECE, MCE, equal-width reliability diagram bins, and logistic calibration slope/intercept.

    Probabilities represent P(y = 1), where 1 is the Higher-veracity group.
    """
    yt = np.asarray(y_true, dtype=int)
    yp = _clip_probs(np.asarray(y_prob, dtype=float))
    n = len(yt)

    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    bins_out: List[Dict[str, Any]] = []
    ece = 0.0
    mce = 0.0

    for idx in range(n_bins):
        low = float(bin_edges[idx])
        high = float(bin_edges[idx + 1])
        if idx == n_bins - 1:
            mask = (yp >= low) & (yp <= high)
        else:
            mask = (yp >= low) & (yp < high)
        count = int(np.sum(mask))
        if count == 0:
            bins_out.append(
                {
                    "bin_index": idx,
                    "bin_lower": round(low, 2),
                    "bin_upper": round(high, 2),
                    "count": 0,
                    "mean_predicted_prob": None,
                    "empirical_positive_rate": None,
                    "abs_calibration_gap": None,
                }
            )
            continue

        mean_p = float(np.mean(yp[mask]))
        frac_pos = float(np.mean(yt[mask]))
        gap = abs(mean_p - frac_pos)
        ece += (count / n) * gap
        mce = max(mce, gap)
        bins_out.append(
            {
                "bin_index": idx,
                "bin_lower": round(low, 2),
                "bin_upper": round(high, 2),
                "count": count,
                "mean_predicted_prob": mean_p,
                "empirical_positive_rate": frac_pos,
                "abs_calibration_gap": gap,
            }
        )

    # Cox logistic calibration slope & intercept: logit(y=1) = a + b * logit(p)
    cal_slope: float | None = None
    cal_intercept: float | None = None
    if len(np.unique(yt)) == 2 and n >= 10:
        logits = np.log(yp / (1.0 - yp)).reshape(-1, 1)
        lr = LogisticRegression(C=1e6, solver="lbfgs", max_iter=500)
        lr.fit(logits, yt)
        cal_slope = float(lr.coef_[0][0])
        cal_intercept = float(lr.intercept_[0])

    return {
        "n_bins": n_bins,
        "ece": float(ece),
        "mce": float(mce),
        "brier_score": float(brier_score_loss(yt, yp)),
        "log_loss": float(log_loss(yt, yp, labels=[0, 1])),
        "calibration_slope": cal_slope,
        "calibration_intercept": cal_intercept,
        "reliability_bins": bins_out,
    }


def compute_binary_classification_metrics(
    y_true: Sequence[int] | np.ndarray,
    y_prob: Sequence[float] | np.ndarray,
    threshold: float = 0.5,
    margin_threshold: float = 0.15,
    class_names: Tuple[str, str] = ("Lower-veracity group (0)", "Higher-veracity group (1)"),
) -> Dict[str, Any]:
    """Compute complete core, error, ranking, calibration, and confidence metrics for binary predictions."""
    yt = np.asarray(y_true, dtype=int)
    yp = np.asarray(y_prob, dtype=float)
    y_pred = (yp >= threshold).astype(int)
    n = len(yt)

    cm = confusion_matrix(yt, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))

    sensitivity = _safe_div(tp, tp + fn)
    specificity = _safe_div(tn, tn + fp)
    fpr = _safe_div(fp, fp + tn)
    fnr = _safe_div(fn, fn + tp)
    acc = float(accuracy_score(yt, y_pred))

    p_per_class = precision_score(yt, y_pred, labels=[0, 1], average=None, zero_division=0)
    r_per_class = recall_score(yt, y_pred, labels=[0, 1], average=None, zero_division=0)
    f1_per_class = f1_score(yt, y_pred, labels=[0, 1], average=None, zero_division=0)

    has_both_classes = len(np.unique(yt)) == 2
    roc_auc = float(roc_auc_score(yt, yp)) if has_both_classes else None
    pr_auc_pos = float(average_precision_score(yt, yp)) if has_both_classes else None
    pr_auc_neg = float(average_precision_score(1 - yt, 1.0 - yp)) if has_both_classes else None

    confidence = np.maximum(yp, 1.0 - yp)
    margins = np.abs(2.0 * yp - 1.0)
    uncertain_mask = margins < margin_threshold

    calibration = compute_calibration_curve_stats(yt, yp, n_bins=10)

    return {
        "n_samples": n,
        "positive_class": 1,
        "positive_label_name": class_names[1],
        "negative_label_name": class_names[0],
        "decision_threshold": threshold,
        "uncertainty_margin_threshold": margin_threshold,
        "core": {
            "accuracy": acc,
            "balanced_accuracy": float(balanced_accuracy_score(yt, y_pred)),
            "macro_precision": float(precision_score(yt, y_pred, average="macro", zero_division=0)),
            "macro_recall": float(recall_score(yt, y_pred, average="macro", zero_division=0)),
            "macro_f1": float(f1_score(yt, y_pred, average="macro", zero_division=0)),
            "weighted_precision": float(
                precision_score(yt, y_pred, average="weighted", zero_division=0)
            ),
            "weighted_recall": float(recall_score(yt, y_pred, average="weighted", zero_division=0)),
            "weighted_f1": float(f1_score(yt, y_pred, average="weighted", zero_division=0)),
            "per_class": {
                "class_0": {
                    "label": class_names[0],
                    "precision": float(p_per_class[0]),
                    "recall": float(r_per_class[0]),
                    "f1": float(f1_per_class[0]),
                    "support": tn + fp,
                },
                "class_1": {
                    "label": class_names[1],
                    "precision": float(p_per_class[1]),
                    "recall": float(r_per_class[1]),
                    "f1": float(f1_per_class[1]),
                    "support": tp + fn,
                },
            },
        },
        "error": {
            "confusion_matrix": cm.tolist(),
            "tn": tn,
            "fp": fp,
            "fn": fn,
            "tp": tp,
            "error_rate": float(1.0 - acc),
            "false_positive_rate": fpr,
            "false_negative_rate": fnr,
            "specificity": specificity,
            "sensitivity": sensitivity,
            "mcc": float(matthews_corrcoef(yt, y_pred)) if has_both_classes else 0.0,
            "cohens_kappa": float(cohen_kappa_score(yt, y_pred)) if has_both_classes else 0.0,
        },
        "ranking": {
            "roc_auc": roc_auc,
            "pr_auc_class_1": pr_auc_pos,
            "pr_auc_class_0": pr_auc_neg,
        },
        "calibration": calibration,
        "confidence_distribution": {
            "prob_pos_mean": float(np.mean(yp)),
            "prob_pos_std": float(np.std(yp)),
            "prob_pos_quantiles": {
                "p10": float(np.percentile(yp, 10)),
                "p25": float(np.percentile(yp, 25)),
                "p50": float(np.percentile(yp, 50)),
                "p75": float(np.percentile(yp, 75)),
                "p90": float(np.percentile(yp, 90)),
            },
            "confidence_mean": float(np.mean(confidence)),
            "confidence_median": float(np.median(confidence)),
            "confidence_p90": float(np.percentile(confidence, 90)),
            "margin_mean": float(np.mean(margins)),
            "margin_median": float(np.median(margins)),
            "margin_lt_threshold_count": int(np.sum(uncertain_mask)),
            "margin_lt_threshold_rate": float(np.mean(uncertain_mask)),
        },
    }


def compute_abstention_curve(
    y_true: Sequence[int] | np.ndarray,
    y_prob: Sequence[float] | np.ndarray,
    margin_thresholds: Sequence[float] = (0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40),
) -> List[Dict[str, Any]]:
    """Evaluate selective accuracy, coverage, risk, and per-class retained F1 across margin thresholds."""
    yt = np.asarray(y_true, dtype=int)
    yp = np.asarray(y_prob, dtype=float)
    y_pred = (yp >= 0.5).astype(int)
    margins = np.abs(2.0 * yp - 1.0)
    n = len(yt)
    rows: List[Dict[str, Any]] = []

    for tau in margin_thresholds:
        retained = margins >= float(tau)
        n_ret = int(np.sum(retained))
        n_abs = n - n_ret
        coverage = float(n_ret / n) if n else 0.0
        abstention_rate = float(n_abs / n) if n else 0.0
        if n_ret == 0:
            rows.append(
                {
                    "margin_threshold": float(tau),
                    "confidence_threshold": float(0.5 + tau / 2.0),
                    "retained_count": 0,
                    "abstained_count": n_abs,
                    "coverage": 0.0,
                    "abstention_rate": 1.0,
                    "selective_accuracy": None,
                    "selective_risk": None,
                    "selective_macro_f1": None,
                    "class_0_retained_recall": None,
                    "class_1_retained_recall": None,
                }
            )
            continue

        yt_r = yt[retained]
        yp_r = y_pred[retained]
        sel_acc = float(accuracy_score(yt_r, yp_r))
        rec_per_class = recall_score(yt_r, yp_r, labels=[0, 1], average=None, zero_division=0)
        rows.append(
            {
                "margin_threshold": float(tau),
                "confidence_threshold": float(0.5 + tau / 2.0),
                "retained_count": n_ret,
                "abstained_count": n_abs,
                "coverage": coverage,
                "abstention_rate": abstention_rate,
                "selective_accuracy": sel_acc,
                "selective_risk": float(1.0 - sel_acc),
                "selective_macro_f1": float(
                    f1_score(yt_r, yp_r, labels=[0, 1], average="macro", zero_division=0)
                ),
                "class_0_retained_recall": float(rec_per_class[0]),
                "class_1_retained_recall": float(rec_per_class[1]),
            }
        )

    return rows


def bootstrap_binary_metrics(
    y_true: Sequence[int] | np.ndarray,
    y_prob: Sequence[float] | np.ndarray,
    n_bootstrap: int = 2000,
    seed: int = 42,
    threshold: float = 0.5,
) -> Dict[str, Dict[str, float]]:
    """Compute stratified bootstrap 95% confidence intervals (percentile method) for key metrics."""
    yt = np.asarray(y_true, dtype=int)
    yp = _clip_probs(np.asarray(y_prob, dtype=float))
    y_pred = (yp >= threshold).astype(int)

    idx_pos = np.where(yt == 1)[0]
    idx_neg = np.where(yt == 0)[0]
    if len(idx_pos) == 0 or len(idx_neg) == 0:
        raise ValueError("Stratified bootstrap requires samples from both classes 0 and 1.")

    rng = np.random.default_rng(seed)
    series: Dict[str, List[float]] = {
        "accuracy": [],
        "balanced_accuracy": [],
        "macro_f1": [],
        "mcc": [],
        "roc_auc": [],
        "pr_auc_class_1": [],
        "brier_score": [],
        "log_loss": [],
    }

    n0 = len(idx_neg)
    n1 = len(idx_pos)
    for _ in range(n_bootstrap):
        sample_neg = rng.choice(idx_neg, size=n0, replace=True)
        sample_pos = rng.choice(idx_pos, size=n1, replace=True)
        idx = np.concatenate([sample_neg, sample_pos])

        bt_true = yt[idx]
        bt_prob = yp[idx]
        bt_pred = y_pred[idx]

        series["accuracy"].append(float(accuracy_score(bt_true, bt_pred)))
        series["balanced_accuracy"].append(float(balanced_accuracy_score(bt_true, bt_pred)))
        series["macro_f1"].append(
            float(f1_score(bt_true, bt_pred, average="macro", zero_division=0))
        )
        series["mcc"].append(float(matthews_corrcoef(bt_true, bt_pred)))
        series["roc_auc"].append(float(roc_auc_score(bt_true, bt_prob)))
        series["pr_auc_class_1"].append(float(average_precision_score(bt_true, bt_prob)))
        series["brier_score"].append(float(brier_score_loss(bt_true, bt_prob)))
        series["log_loss"].append(float(log_loss(bt_true, bt_prob, labels=[0, 1])))

    point = {
        "accuracy": float(accuracy_score(yt, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(yt, y_pred)),
        "macro_f1": float(f1_score(yt, y_pred, average="macro", zero_division=0)),
        "mcc": float(matthews_corrcoef(yt, y_pred)),
        "roc_auc": float(roc_auc_score(yt, yp)),
        "pr_auc_class_1": float(average_precision_score(yt, yp)),
        "brier_score": float(brier_score_loss(yt, yp)),
        "log_loss": float(log_loss(yt, yp, labels=[0, 1])),
    }

    summary: Dict[str, Dict[str, float]] = {}
    for metric, vals in series.items():
        arr = np.asarray(vals, dtype=float)
        summary[metric] = {
            "point": point[metric],
            "mean": float(np.mean(arr)),
            "std": float(np.std(arr, ddof=1)),
            "ci95_low": float(np.percentile(arr, 2.5)),
            "ci95_high": float(np.percentile(arr, 97.5)),
        }
    return summary


def mcnemar_test(
    y_true: Sequence[int] | np.ndarray,
    pred_a: Sequence[int] | np.ndarray,
    pred_b: Sequence[int] | np.ndarray,
) -> Dict[str, Any]:
    """Perform exact binomial McNemar test comparing two classifiers on identical items."""
    yt = np.asarray(y_true, dtype=int)
    pa = np.asarray(pred_a, dtype=int)
    pb = np.asarray(pred_b, dtype=int)

    a_correct = pa == yt
    b_correct = pb == yt
    # n01: A wrong, B right; n10: A right, B wrong
    n01 = int(np.sum((~a_correct) & b_correct))
    n10 = int(np.sum(a_correct & (~b_correct)))
    discordant = n01 + n10
    if discordant == 0:
        return {"n01_b_better": 0, "n10_a_better": 0, "discordant": 0, "p_value": 1.0}

    # Exact two-sided binomial p-value for p=0.5
    k = min(n01, n10)
    tail = sum(math.comb(discordant, i) * (0.5**discordant) for i in range(0, k + 1))
    p_value = min(1.0, 2.0 * tail)
    return {
        "n01_b_better": n01,
        "n10_a_better": n10,
        "discordant": discordant,
        "p_value": float(p_value),
    }


def paired_bootstrap_diff(
    y_true: Sequence[int] | np.ndarray,
    prob_a: Sequence[float] | np.ndarray,
    prob_b: Sequence[float] | np.ndarray,
    n_bootstrap: int = 2000,
    seed: int = 42,
) -> Dict[str, Dict[str, float]]:
    """Compute paired stratified bootstrap 95% CI of (Model B - Model A) across key metrics."""
    yt = np.asarray(y_true, dtype=int)
    pa = _clip_probs(np.asarray(prob_a, dtype=float))
    pb = _clip_probs(np.asarray(prob_b, dtype=float))
    pred_a = (pa >= 0.5).astype(int)
    pred_b = (pb >= 0.5).astype(int)

    idx_pos = np.where(yt == 1)[0]
    idx_neg = np.where(yt == 0)[0]
    rng = np.random.default_rng(seed)

    diffs: Dict[str, List[float]] = {
        "delta_accuracy": [],
        "delta_macro_f1": [],
        "delta_roc_auc": [],
        "delta_brier_score": [],
        "delta_log_loss": [],
    }
    n0 = len(idx_neg)
    n1 = len(idx_pos)
    for _ in range(n_bootstrap):
        idx = np.concatenate(
            [
                rng.choice(idx_neg, size=n0, replace=True),
                rng.choice(idx_pos, size=n1, replace=True),
            ]
        )
        bt = yt[idx]
        diffs["delta_accuracy"].append(
            float(accuracy_score(bt, pred_b[idx]) - accuracy_score(bt, pred_a[idx]))
        )
        diffs["delta_macro_f1"].append(
            float(
                f1_score(bt, pred_b[idx], average="macro", zero_division=0)
                - f1_score(bt, pred_a[idx], average="macro", zero_division=0)
            )
        )
        diffs["delta_roc_auc"].append(
            float(roc_auc_score(bt, pb[idx]) - roc_auc_score(bt, pa[idx]))
        )
        diffs["delta_brier_score"].append(
            float(brier_score_loss(bt, pb[idx]) - brier_score_loss(bt, pa[idx]))
        )
        diffs["delta_log_loss"].append(
            float(log_loss(bt, pb[idx], labels=[0, 1]) - log_loss(bt, pa[idx], labels=[0, 1]))
        )

    out: Dict[str, Dict[str, float]] = {}
    for k, vals in diffs.items():
        arr = np.asarray(vals, dtype=float)
        out[k] = {
            "mean_diff": float(np.mean(arr)),
            "ci95_low": float(np.percentile(arr, 2.5)),
            "ci95_high": float(np.percentile(arr, 97.5)),
        }
    return out


def compute_multiclass_metrics(
    y_true_labels: Sequence[str],
    y_prob_matrix: np.ndarray,
    label_order: Sequence[str],
) -> Dict[str, Any]:
    """Compute multiclass classification metrics for the 6-class LIAR formulation."""
    label_to_idx = {lbl: i for i, lbl in enumerate(label_order)}
    yt = np.asarray([label_to_idx[lbl] for lbl in y_true_labels], dtype=int)
    probs = np.asarray(y_prob_matrix, dtype=float)
    y_pred = np.argmax(probs, axis=1)
    indices = list(range(len(label_order)))

    p_cls = precision_score(yt, y_pred, labels=indices, average=None, zero_division=0)
    r_cls = recall_score(yt, y_pred, labels=indices, average=None, zero_division=0)
    f1_cls = f1_score(yt, y_pred, labels=indices, average=None, zero_division=0)
    cm = confusion_matrix(yt, y_pred, labels=indices)

    per_class = {
        lbl: {
            "precision": float(p_cls[i]),
            "recall": float(r_cls[i]),
            "f1": float(f1_cls[i]),
            "support": int(np.sum(yt == i)),
        }
        for i, lbl in enumerate(label_order)
    }

    # Normalize probabilities safely before log_loss / ROC AUC
    row_sums = probs.sum(axis=1, keepdims=True)
    safe_probs = np.where(
        row_sums > 0, probs / np.where(row_sums > 0, row_sums, 1.0), 1.0 / len(label_order)
    )

    return {
        "n_samples": int(len(yt)),
        "label_order": list(label_order),
        "accuracy": float(accuracy_score(yt, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(yt, y_pred)),
        "macro_precision": float(precision_score(yt, y_pred, average="macro", zero_division=0)),
        "macro_recall": float(recall_score(yt, y_pred, average="macro", zero_division=0)),
        "macro_f1": float(f1_score(yt, y_pred, average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(yt, y_pred, average="weighted", zero_division=0)),
        "mcc": float(matthews_corrcoef(yt, y_pred)),
        "cohens_kappa": float(cohen_kappa_score(yt, y_pred)),
        "log_loss": float(log_loss(yt, safe_probs, labels=indices)),
        "ovr_roc_auc_macro": float(
            roc_auc_score(yt, safe_probs, multi_class="ovr", average="macro", labels=indices)
        ),
        "confusion_matrix": cm.tolist(),
        "per_class": per_class,
    }
