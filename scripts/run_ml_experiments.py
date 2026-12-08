"""Milestone D fair candidate benchmarking, 6-class LIAR experiment, error analysis, and domain-shift study."""

from __future__ import annotations

import json
import sqlite3
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold
from sklearn.naive_bayes import ComplementNB, MultinomialNB
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ml.audit import LIAR_SIX_CLASSES, prepare_leakage_audited_splits  # noqa: E402
from src.ml.evaluate import (  # noqa: E402
    bootstrap_binary_metrics,
    compute_abstention_curve,
    compute_binary_classification_metrics,
    compute_multiclass_metrics,
    mcnemar_test,
    paired_bootstrap_diff,
)
from src.preprocessing.cleaner import clean_text  # noqa: E402

RANDOM_SEED = 42


def _word_vec(
    max_features: int | None = 10000,
    min_df: int = 1,
    ngram_range: Tuple[int, int] = (1, 2),
) -> TfidfVectorizer:
    return TfidfVectorizer(
        max_features=max_features,
        min_df=min_df,
        ngram_range=ngram_range,
        sublinear_tf=True,
    )


def _char_vec(
    max_features: int | None = 30000,
    min_df: int = 3,
    ngram_range: Tuple[int, int] = (3, 5),
) -> TfidfVectorizer:
    return TfidfVectorizer(
        analyzer="char_wb",
        max_features=max_features,
        min_df=min_df,
        ngram_range=ngram_range,
        sublinear_tf=True,
    )


def _word_char_union(
    word_max: int = 25000,
    word_min_df: int = 2,
    char_max: int = 25000,
    char_min_df: int = 3,
) -> FeatureUnion:
    return FeatureUnion(
        [
            ("word", _word_vec(max_features=word_max, min_df=word_min_df, ngram_range=(1, 2))),
            ("char", _char_vec(max_features=char_max, min_df=char_min_df, ngram_range=(3, 5))),
        ]
    )


def _build_candidates() -> List[Tuple[str, str, Callable[[], Pipeline]]]:
    """Return deterministic (id, family, builder_fn) pairs for fair train->valid comparison."""
    candidates: List[Tuple[str, str, Callable[[], Pipeline]]] = []

    # 1. Shipped Baseline configuration (re-trained on clean train_clean)
    candidates.append(
        (
            "baseline_word_logreg_bal_c1.0",
            "LogisticRegression (Baseline)",
            lambda: Pipeline(
                [
                    ("vec", _word_vec(10000, 1, (1, 2))),
                    (
                        "clf",
                        LogisticRegression(
                            C=1.0, class_weight="balanced", random_state=42, max_iter=1000
                        ),
                    ),
                ]
            ),
        )
    )

    # 2. Logistic Regression tuning: C & class_weight on baseline vectorizer
    for cw in ("balanced", None):
        cw_tag = "bal" if cw == "balanced" else "unw"
        for c_val in (0.1, 0.25, 0.5, 1.0, 2.0):
            if cw == "balanced" and c_val == 1.0:
                continue
            candidates.append(
                (
                    f"word10k_logreg_{cw_tag}_c{c_val}",
                    f"LogisticRegression (word10k, {cw_tag})",
                    lambda cw=cw, c_val=c_val: Pipeline(
                        [
                            ("vec", _word_vec(10000, 1, (1, 2))),
                            (
                                "clf",
                                LogisticRegression(
                                    C=c_val, class_weight=cw, random_state=42, max_iter=1000
                                ),
                            ),
                        ]
                    ),
                )
            )

    # 3. Vectorizer & vocabulary sweeps with unweighted LR (C=0.5 and C=1.0)
    vec_specs = (
        ("word_1_1_10k_min1", lambda: _word_vec(10000, 1, (1, 1))),
        ("word_1_2_25k_min2", lambda: _word_vec(25000, 2, (1, 2))),
        ("word_1_2_50k_min2", lambda: _word_vec(50000, 2, (1, 2))),
        ("word_1_3_30k_min2", lambda: _word_vec(30000, 2, (1, 3))),
        ("char_wb_3_5_30k_min3", lambda: _char_vec(30000, 3, (3, 5))),
        ("word_char_union_25k_25k", lambda: _word_char_union(25000, 2, 25000, 3)),
    )
    for v_name, v_fn in vec_specs:
        for cw in (None, "balanced"):
            cw_tag = "unw" if cw is None else "bal"
            for c_val in (0.25, 0.5, 1.0):
                candidates.append(
                    (
                        f"{v_name}_logreg_{cw_tag}_c{c_val}",
                        f"LogReg + {v_name} ({cw_tag})",
                        lambda v_fn=v_fn, cw=cw, c_val=c_val: Pipeline(
                            [
                                ("vec", v_fn()),
                                (
                                    "clf",
                                    LogisticRegression(
                                        C=c_val, class_weight=cw, random_state=42, max_iter=1000
                                    ),
                                ),
                            ]
                        ),
                    )
                )

    # 4. Multinomial Naive Bayes & Complement Naive Bayes
    for alpha in (0.5, 1.0, 2.0):
        candidates.append(
            (
                f"word_1_2_25k_min2_mnb_a{alpha}",
                "MultinomialNB (word 25k)",
                lambda alpha=alpha: Pipeline(
                    [("vec", _word_vec(25000, 2, (1, 2))), ("clf", MultinomialNB(alpha=alpha))]
                ),
            )
        )
        candidates.append(
            (
                f"word_1_2_25k_min2_cnb_a{alpha}",
                "ComplementNB (word 25k)",
                lambda alpha=alpha: Pipeline(
                    [("vec", _word_vec(25000, 2, (1, 2))), ("clf", ComplementNB(alpha=alpha))]
                ),
            )
        )

    # 5. Calibrated LinearSVC (word & word+char, sigmoid & isotonic)
    for c_val in (0.1, 0.25, 0.5):
        for method in ("sigmoid", "isotonic"):
            candidates.append(
                (
                    f"word25k_min2_linsvc_c{c_val}_{method}",
                    f"Calibrated LinearSVC ({method})",
                    lambda c_val=c_val, method=method: Pipeline(
                        [
                            ("vec", _word_vec(25000, 2, (1, 2))),
                            (
                                "clf",
                                CalibratedClassifierCV(
                                    LinearSVC(C=c_val, random_state=42, max_iter=3000),
                                    method=method,
                                    cv=5,
                                ),
                            ),
                        ]
                    ),
                )
            )
            candidates.append(
                (
                    f"word_char_linsvc_c{c_val}_{method}",
                    f"Calibrated LinearSVC + Word/Char ({method})",
                    lambda c_val=c_val, method=method: Pipeline(
                        [
                            ("vec", _word_char_union(25000, 2, 25000, 3)),
                            (
                                "clf",
                                CalibratedClassifierCV(
                                    LinearSVC(C=c_val, random_state=42, max_iter=3000),
                                    method=method,
                                    cv=5,
                                ),
                            ),
                        ]
                    ),
                )
            )

    return candidates


def _validation_summary_row(name: str, family: str, m: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "name": name,
        "family": family,
        "accuracy": m["core"]["accuracy"],
        "balanced_accuracy": m["core"]["balanced_accuracy"],
        "macro_f1": m["core"]["macro_f1"],
        "mcc": m["error"]["mcc"],
        "roc_auc": m["ranking"]["roc_auc"],
        "pr_auc_pos": m["ranking"]["pr_auc_class_1"],
        "brier_score": m["calibration"]["brier_score"],
        "log_loss": m["calibration"]["log_loss"],
        "ece": m["calibration"]["ece"],
        "cal_slope": m["calibration"]["calibration_slope"],
        "cal_intercept": m["calibration"]["calibration_intercept"],
        "uncertain_rate_m015": m["confidence_distribution"]["margin_lt_threshold_rate"],
    }


def _cv_pipeline(
    builder_fn: Callable[[], Pipeline],
    texts: np.ndarray,
    labels: np.ndarray,
    groups: np.ndarray,
    seed: int = 42,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for cv_name, splitter, use_groups in (
        ("stratified_5fold", StratifiedKFold(n_splits=5, shuffle=True, random_state=seed), False),
        ("speaker_group_5fold", StratifiedGroupKFold(n_splits=5), True),
    ):
        accs, f1s, rocs, briers, eces = [], [], [], [], []
        iterator = (
            splitter.split(texts, labels, groups) if use_groups else splitter.split(texts, labels)
        )
        for tr_idx, va_idx in iterator:
            pipe = builder_fn()
            pipe.fit(texts[tr_idx], labels[tr_idx])
            probs = pipe.predict_proba(texts[va_idx])[:, 1]
            m = compute_binary_classification_metrics(labels[va_idx], probs)
            accs.append(m["core"]["accuracy"])
            f1s.append(m["core"]["macro_f1"])
            rocs.append(m["ranking"]["roc_auc"])
            briers.append(m["calibration"]["brier_score"])
            eces.append(m["calibration"]["ece"])
        out[cv_name] = {
            "accuracy_mean": float(np.mean(accs)),
            "accuracy_std": float(np.std(accs, ddof=1)),
            "macro_f1_mean": float(np.mean(f1s)),
            "macro_f1_std": float(np.std(f1s, ddof=1)),
            "roc_auc_mean": float(np.mean(rocs)),
            "roc_auc_std": float(np.std(rocs, ddof=1)),
            "brier_mean": float(np.mean(briers)),
            "brier_std": float(np.std(briers, ddof=1)),
            "ece_mean": float(np.mean(eces)),
        }
    return out


def _run_six_class_experiments(
    train_df: pd.DataFrame, valid_df: pd.DataFrame, test_df: pd.DataFrame
) -> Dict[str, Any]:
    label_list = list(LIAR_SIX_CLASSES)
    higher_indices = [label_list.index(lbl) for lbl in ("half-true", "mostly-true", "true")]

    specs: List[Tuple[str, Callable[[], Pipeline]]] = [
        (
            "six_word10k_logreg_bal_c1.0",
            lambda: Pipeline(
                [
                    ("vec", _word_vec(10000, 1, (1, 2))),
                    (
                        "clf",
                        LogisticRegression(
                            C=1.0, class_weight="balanced", random_state=42, max_iter=1000
                        ),
                    ),
                ]
            ),
        ),
        (
            "six_word25k_logreg_unw_c0.5",
            lambda: Pipeline(
                [
                    ("vec", _word_vec(25000, 2, (1, 2))),
                    (
                        "clf",
                        LogisticRegression(
                            C=0.5, class_weight=None, random_state=42, max_iter=1000
                        ),
                    ),
                ]
            ),
        ),
        (
            "six_word_char_logreg_unw_c0.5",
            lambda: Pipeline(
                [
                    ("vec", _word_char_union(25000, 2, 25000, 3)),
                    (
                        "clf",
                        LogisticRegression(
                            C=0.5, class_weight=None, random_state=42, max_iter=1000
                        ),
                    ),
                ]
            ),
        ),
        (
            "six_word25k_mnb_a1.0",
            lambda: Pipeline(
                [("vec", _word_vec(25000, 2, (1, 2))), ("clf", MultinomialNB(alpha=1.0))]
            ),
        ),
        (
            "six_word_char_linsvc_c0.25_sig",
            lambda: Pipeline(
                [
                    ("vec", _word_char_union(25000, 2, 25000, 3)),
                    (
                        "clf",
                        CalibratedClassifierCV(
                            LinearSVC(C=0.25, random_state=42, max_iter=3000),
                            method="sigmoid",
                            cv=5,
                        ),
                    ),
                ]
            ),
        ),
    ]

    results: Dict[str, Any] = {}
    best_valid_name = ""
    best_valid_f1 = -1.0

    for name, builder in specs:
        pipe = builder()
        pipe.fit(train_df["clean_text"], train_df["six_label"])
        clf_classes = list(pipe.named_steps["clf"].classes_)
        col_order = [clf_classes.index(lbl) for lbl in label_list]

        va_probs = pipe.predict_proba(valid_df["clean_text"])[:, col_order]
        va_mc = compute_multiclass_metrics(valid_df["six_label"].tolist(), va_probs, label_list)
        va_collapsed_prob = va_probs[:, higher_indices].sum(axis=1)
        va_bin = compute_binary_classification_metrics(
            valid_df["binary_label"].to_numpy(), va_collapsed_prob
        )

        te_probs = pipe.predict_proba(test_df["clean_text"])[:, col_order]
        te_mc = compute_multiclass_metrics(test_df["six_label"].tolist(), te_probs, label_list)
        te_collapsed_prob = te_probs[:, higher_indices].sum(axis=1)
        te_bin = compute_binary_classification_metrics(
            test_df["binary_label"].to_numpy(), te_collapsed_prob
        )

        if va_mc["macro_f1"] > best_valid_f1:
            best_valid_f1 = va_mc["macro_f1"]
            best_valid_name = name

        results[name] = {
            "valid_six_class": va_mc,
            "valid_collapsed_binary": {
                "accuracy": va_bin["core"]["accuracy"],
                "macro_f1": va_bin["core"]["macro_f1"],
                "roc_auc": va_bin["ranking"]["roc_auc"],
                "brier_score": va_bin["calibration"]["brier_score"],
                "ece": va_bin["calibration"]["ece"],
            },
            "test_six_class": te_mc,
            "test_collapsed_binary": {
                "accuracy": te_bin["core"]["accuracy"],
                "macro_f1": te_bin["core"]["macro_f1"],
                "roc_auc": te_bin["ranking"]["roc_auc"],
                "brier_score": te_bin["calibration"]["brier_score"],
                "ece": te_bin["calibration"]["ece"],
            },
        }

    return {"best_valid_six_class_model": best_valid_name, "models": results}


def _slice_error_analysis(
    df: pd.DataFrame,
    y_prob: np.ndarray,
    train_vocab: set[str],
    top_k: int = 8,
) -> Dict[str, Any]:
    yt = df["binary_label"].to_numpy()
    yp = (y_prob >= 0.5).astype(int)
    correct = yp == yt
    tokens_list = [t.split() for t in df["clean_text"].tolist()]
    lengths = np.asarray([len(toks) for toks in tokens_list])
    oov_rates = np.asarray(
        [sum(1 for w in toks if w not in train_vocab) / max(1, len(toks)) for toks in tokens_list]
    )

    length_slices = {}
    for bucket_name, mask in (
        ("short_le_10_words", lengths <= 10),
        ("medium_11_to_25_words", (lengths >= 11) & (lengths <= 25)),
        ("long_gt_25_words", lengths > 25),
    ):
        n = int(np.sum(mask))
        length_slices[bucket_name] = {
            "count": n,
            "accuracy": float(np.mean(correct[mask])) if n else 0.0,
            "positive_rate": float(np.mean(yt[mask])) if n else 0.0,
            "mean_prob_pos": float(np.mean(y_prob[mask])) if n else 0.0,
        }

    oov_slices = {}
    for bucket_name, mask in (
        ("oov_zero", oov_rates == 0.0),
        ("oov_0_to_15pct", (oov_rates > 0.0) & (oov_rates <= 0.15)),
        ("oov_gt_15pct", oov_rates > 0.15),
    ):
        n = int(np.sum(mask))
        oov_slices[bucket_name] = {
            "count": n,
            "accuracy": float(np.mean(correct[mask])) if n else 0.0,
            "mean_oov_rate": float(np.mean(oov_rates[mask])) if n else 0.0,
        }

    six_label_slices = {}
    for lbl in LIAR_SIX_CLASSES:
        mask = (df["six_label"] == lbl).to_numpy()
        n = int(np.sum(mask))
        six_label_slices[lbl] = {
            "count": n,
            "true_binary_group": 1 if lbl in ("half-true", "mostly-true", "true") else 0,
            "accuracy": float(np.mean(correct[mask])) if n else 0.0,
            "mean_prob_pos": float(np.mean(y_prob[mask])) if n else 0.0,
        }

    # High-confidence false positives (y=0, high prob_pos) and false negatives (y=1, low prob_pos)
    fp_idx = np.where((yt == 0) & (yp == 1))[0]
    fn_idx = np.where((yt == 1) & (yp == 0))[0]
    fp_sorted = sorted(fp_idx.tolist(), key=lambda i: -float(y_prob[i]))[:top_k]
    fn_sorted = sorted(fn_idx.tolist(), key=lambda i: float(y_prob[i]))[:top_k]

    def _row_dict(idx: int) -> Dict[str, Any]:
        row = df.iloc[idx]
        return {
            "id": str(row["id"]),
            "six_label": str(row["six_label"]),
            "true_binary": int(row["binary_label"]),
            "prob_pos": round(float(y_prob[idx]), 4),
            "speaker": str(row["speaker"]),
            "word_count": int(lengths[idx]),
            "oov_rate": round(float(oov_rates[idx]), 4),
            "statement": str(row["statement"])[:240],
        }

    return {
        "length_slices": length_slices,
        "oov_slices": oov_slices,
        "six_label_error_breakdown": six_label_slices,
        "high_confidence_false_positives": [_row_dict(i) for i in fp_sorted],
        "high_confidence_false_negatives": [_row_dict(i) for i in fn_sorted],
    }


def _top_linear_features(pipe: Pipeline, top_n: int = 15) -> Dict[str, Any]:
    vec = pipe.named_steps["vec"]
    clf = pipe.named_steps["clf"]
    if not hasattr(clf, "coef_"):
        return {}
    if isinstance(vec, FeatureUnion):
        names: List[str] = []
        for sub_name, sub_tf in vec.transformer_list:
            names.extend([f"{sub_name}:{feat}" for feat in sub_tf.get_feature_names_out()])
        feature_names = np.asarray(names)
    else:
        feature_names = vec.get_feature_names_out()

    coefs = clf.coef_[0]
    top_pos_idx = np.argsort(coefs)[-top_n:][::-1]
    top_neg_idx = np.argsort(coefs)[:top_n]
    return {
        "top_higher_veracity_features": [
            {"feature": str(feature_names[i]), "weight": round(float(coefs[i]), 4)}
            for i in top_pos_idx
        ],
        "top_lower_veracity_features": [
            {"feature": str(feature_names[i]), "weight": round(float(coefs[i]), 4)}
            for i in top_neg_idx
        ],
    }


def _domain_shift_india_check(
    baseline_pipe: Pipeline,
    candidate_pipe: Pipeline,
) -> Dict[str, Any]:
    """Evaluate OOV, insufficient_signal, and uncertainty behavior on local Indian datasets without fabricating accuracy."""
    # 1. Local Indian fact-check archive (data/fact_checks.json -> all 8 are debunked/false claims)
    fc_records = json.loads((ROOT / "data" / "fact_checks.json").read_text(encoding="utf-8"))
    fc_cleaned = [clean_text(r.get("claim", "")) for r in fc_records]

    # 2. Local SQLite corpus (data/newslens.db -> 2,959 articles)
    conn = sqlite3.connect(ROOT / "data" / "newslens.db")
    rows = conn.execute("SELECT title, summary, publisher FROM articles").fetchall()
    conn.close()

    corpus_items = []
    for title, summary, pub in rows:
        raw = f"{title or ''} {summary or ''}".strip()
        cleaned = clean_text(raw)
        has_non_ascii = any(ord(ch) > 127 for ch in raw)
        is_english_clean = len(cleaned.split()) >= 2 and all(ord(ch) < 128 for ch in cleaned)
        corpus_items.append(
            {
                "publisher": str(pub or ""),
                "cleaned": cleaned,
                "has_non_ascii": has_non_ascii,
                "is_english_clean": is_english_clean,
            }
        )
    df_india = pd.DataFrame(corpus_items)

    def _profile_pipe(pipe: Pipeline, texts: List[str]) -> Dict[str, Any]:
        vec = pipe.named_steps["vec"]
        X = vec.transform(texts)
        nnz_per_row = np.asarray((X > 0).sum(axis=1)).ravel()
        insufficient = nnz_per_row == 0
        probs = pipe.predict_proba(texts)[:, 1]
        margins = np.abs(2.0 * probs - 1.0)
        uncertain = insufficient | (margins < 0.15)
        return {
            "count": len(texts),
            "insufficient_signal_count": int(np.sum(insufficient)),
            "insufficient_signal_rate": float(np.mean(insufficient)) if texts else 0.0,
            "uncertain_total_rate": float(np.mean(uncertain)) if texts else 0.0,
            "mean_nnz_features": float(np.mean(nnz_per_row)) if texts else 0.0,
            "mean_prob_pos": float(np.mean(probs[~insufficient]))
            if np.any(~insufficient)
            else None,
            "pct_predicted_lower_veracity_when_sufficient": (
                float(np.mean(probs[~insufficient] < 0.5)) if np.any(~insufficient) else None
            ),
        }

    out = {
        "fact_check_archive_n8": {},
        "indian_corpus_total": {},
        "indian_corpus_english_only": {},
        "indian_corpus_non_ascii": {},
    }
    eng_texts = df_india[df_india["is_english_clean"]]["cleaned"].tolist()
    non_ascii_texts = df_india[~df_india["is_english_clean"]]["cleaned"].tolist()
    all_texts = df_india["cleaned"].tolist()

    for tag, pipe in (("baseline", baseline_pipe), ("selected_candidate", candidate_pipe)):
        out["fact_check_archive_n8"][tag] = _profile_pipe(pipe, fc_cleaned)
        out["indian_corpus_total"][tag] = _profile_pipe(pipe, all_texts)
        out["indian_corpus_english_only"][tag] = _profile_pipe(pipe, eng_texts)
        out["indian_corpus_non_ascii"][tag] = _profile_pipe(pipe, non_ascii_texts)

    return out


def main() -> None:
    warnings.filterwarnings("ignore", category=UserWarning)
    train_df, valid_df, test_df, dedup_info = prepare_leakage_audited_splits(
        ROOT / "data" / "liar",
        deduplicate_within_train=True,
        deduplicate_across_eval_splits=True,
    )

    x_tr = train_df["clean_text"].tolist()
    y_tr = train_df["binary_label"].to_numpy()
    x_va = valid_df["clean_text"].tolist()
    y_va = valid_df["binary_label"].to_numpy()
    x_te = test_df["clean_text"].tolist()
    y_te = test_df["binary_label"].to_numpy()

    candidates = _build_candidates()
    valid_leaderboard: List[Dict[str, Any]] = []
    fitted_pipes: Dict[str, Pipeline] = {}
    builder_map: Dict[str, Callable[[], Pipeline]] = {}

    for name, family, builder in candidates:
        builder_map[name] = builder
        pipe = builder()
        pipe.fit(x_tr, y_tr)
        va_prob = pipe.predict_proba(x_va)[:, 1]
        m = compute_binary_classification_metrics(y_va, va_prob)
        row = _validation_summary_row(name, family, m)
        valid_leaderboard.append(row)
        fitted_pipes[name] = pipe

    # Rank strictly on validation set (weighted composite of discrimination & calibration)
    # Specifically inspect top by Macro-F1, ROC-AUC, and Brier/LogLoss
    valid_leaderboard.sort(
        key=lambda r: (
            round(r["roc_auc"], 6),
            round(r["macro_f1"], 6),
            -round(r["brier_score"], 6),
        ),
        reverse=True,
    )

    # Also find lowest validation log_loss / brier and highest macro_f1
    best_by_roc = max(valid_leaderboard, key=lambda r: r["roc_auc"])["name"]
    best_by_f1 = max(valid_leaderboard, key=lambda r: r["macro_f1"])["name"]
    best_by_brier = min(valid_leaderboard, key=lambda r: r["brier_score"])["name"]

    # Pick balanced top candidate from validation: highest (roc_auc + macro_f1) subject to good calibration (ece < 0.035)
    calibrated_pool = [r for r in valid_leaderboard if r["ece"] <= 0.035] or valid_leaderboard
    selected_row = max(
        calibrated_pool,
        key=lambda r: r["roc_auc"] + r["macro_f1"] - r["brier_score"],
    )
    selected_name = str(selected_row["name"])

    baseline_name = "baseline_word_logreg_bal_c1.0"
    baseline_pipe = fitted_pipes[baseline_name]
    selected_pipe = fitted_pipes[selected_name]

    # 5-fold Stratified + Speaker-Group CV on clean train for Baseline, top candidates
    speaker_groups = (
        train_df["speaker"]
        .fillna("unknown")
        .astype(str)
        .str.strip()
        .replace("", "unknown")
        .to_numpy()
    )
    cv_names = sorted({baseline_name, selected_name, best_by_roc, best_by_f1, best_by_brier})
    cv_comparisons = {
        cname: _cv_pipeline(
            builder_map[cname],
            train_df["clean_text"].to_numpy(),
            y_tr,
            speaker_groups,
            seed=RANDOM_SEED,
        )
        for cname in cv_names
    }

    # Evaluate Baseline and Selected Candidate ONCE on untouched test_clean
    base_va_prob = baseline_pipe.predict_proba(x_va)[:, 1]
    sel_va_prob = selected_pipe.predict_proba(x_va)[:, 1]
    base_te_prob = baseline_pipe.predict_proba(x_te)[:, 1]
    sel_te_prob = selected_pipe.predict_proba(x_te)[:, 1]

    test_comparison = {
        "baseline": {
            "name": baseline_name,
            "valid_metrics": compute_binary_classification_metrics(y_va, base_va_prob),
            "test_metrics": compute_binary_classification_metrics(y_te, base_te_prob),
            "test_abstention_curve": compute_abstention_curve(y_te, base_te_prob),
            "test_bootstrap_ci95": bootstrap_binary_metrics(
                y_te, base_te_prob, n_bootstrap=2000, seed=42
            ),
        },
        "selected_candidate": {
            "name": selected_name,
            "valid_metrics": compute_binary_classification_metrics(y_va, sel_va_prob),
            "valid_abstention_curve": compute_abstention_curve(y_va, sel_va_prob),
            "test_metrics": compute_binary_classification_metrics(y_te, sel_te_prob),
            "test_abstention_curve": compute_abstention_curve(y_te, sel_te_prob),
            "test_bootstrap_ci95": bootstrap_binary_metrics(
                y_te, sel_te_prob, n_bootstrap=2000, seed=42
            ),
        },
        "statistical_significance_test_selected_vs_baseline": {
            "mcnemar": mcnemar_test(
                y_te, (base_te_prob >= 0.5).astype(int), (sel_te_prob >= 0.5).astype(int)
            ),
            "paired_bootstrap_ci95": paired_bootstrap_diff(
                y_te, base_te_prob, sel_te_prob, n_bootstrap=2000, seed=42
            ),
        },
    }

    # Separate 6-class experiment
    six_class_results = _run_six_class_experiments(train_df, valid_df, test_df)

    # Error analysis on test set + feature weights
    train_vocab = set(" ".join(x_tr).split())
    error_analysis = {
        "baseline_test": _slice_error_analysis(test_df, base_te_prob, train_vocab),
        "selected_candidate_test": _slice_error_analysis(test_df, sel_te_prob, train_vocab),
        "baseline_top_features": _top_linear_features(baseline_pipe, top_n=15),
        "selected_top_features": _top_linear_features(selected_pipe, top_n=15),
    }

    # Indian corpus domain-shift check (no fabricated labels)
    domain_shift = _domain_shift_india_check(baseline_pipe, selected_pipe)

    report_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "seed": RANDOM_SEED,
        "partitions": dedup_info,
        "validation_leaderboard_count": len(valid_leaderboard),
        "validation_leaderboard": valid_leaderboard,
        "selection_summary": {
            "best_by_roc_auc": best_by_roc,
            "best_by_macro_f1": best_by_f1,
            "best_by_brier_score": best_by_brier,
            "selected_candidate": selected_name,
            "selection_rule": "max(roc_auc + macro_f1 - brier_score) on valid_clean subject to ECE <= 0.035",
        },
        "cv_comparisons": cv_comparisons,
        "official_test_comparison": test_comparison,
        "six_class_experiment": six_class_results,
        "error_analysis": error_analysis,
        "indian_domain_shift_diagnostics": domain_shift,
    }

    out_path = ROOT / "docs" / "ml" / "experiment_results.json"
    out_path.write_text(json.dumps(report_payload, indent=2), encoding="utf-8")
    print(f"Wrote experiment results to {out_path} ({len(valid_leaderboard)} candidates)")


if __name__ == "__main__":
    main()
