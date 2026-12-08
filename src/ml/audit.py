"""LIAR dataset quality, parsing, duplicate, and cross-partition leakage audit."""

from __future__ import annotations

import csv
import hashlib
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from src.ml.train import LIAR_COLUMNS, load_canonical_tsv, map_binary_label
from src.preprocessing.cleaner import clean_text

LIAR_SIX_CLASSES = (
    "pants-fire",
    "false",
    "barely-true",
    "half-true",
    "mostly-true",
    "true",
)


def file_sha256(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_default_csv_reader_count(tsv_path: Path) -> int:
    """Counts rows using Python's default quote-aware CSV reader for provenance comparison."""
    with tsv_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.reader(fh, delimiter="\t")
        return sum(1 for _ in reader)


def _split_quality_stats(df: pd.DataFrame, split_name: str) -> Dict[str, Any]:
    """Compute missingness, length, duplicate, and label stats within a single split."""
    raw_texts = df["statement"].fillna("").astype(str)
    clean_texts = raw_texts.map(clean_text)
    lower_texts = raw_texts.str.strip().str.lower()
    word_counts = clean_texts.map(lambda s: len(s.split()) if s else 0)

    null_counts = {
        col: int(df[col].isna().sum() + (df[col].fillna("").astype(str).str.strip() == "").sum())
        for col in df.columns
    }

    six_dist = {
        label: int((df["label"].fillna("").astype(str).str.strip().str.lower() == label).sum())
        for label in LIAR_SIX_CLASSES
    }
    unknown_labels = int(
        (~df["label"].fillna("").astype(str).str.strip().str.lower().isin(LIAR_SIX_CLASSES)).sum()
    )
    binary = df["label"].map(map_binary_label)
    bin_counts = Counter(int(v) for v in binary)
    n_rows = len(df)
    pos_count = bin_counts.get(1, 0)
    neg_count = bin_counts.get(0, 0)

    clean_nonempty = clean_texts[clean_texts != ""]
    dup_id_rows = int(df["id"].astype(str).duplicated(keep="first").sum())
    dup_raw_rows = int(lower_texts.duplicated(keep="first").sum())
    dup_clean_rows = int(clean_nonempty.duplicated(keep="first").sum())

    # Label conflict rate among exact normalized duplicates within the split
    tmp = pd.DataFrame({"clean": clean_texts, "binary": binary})
    grouped = tmp[tmp["clean"] != ""].groupby("clean")["binary"].nunique()
    conflicting_groups = int((grouped > 1).sum())

    return {
        "split": split_name,
        "rows_quote_none": n_rows,
        "empty_raw_statement": int((raw_texts.str.strip() == "").sum()),
        "empty_cleaned_statement": int((clean_texts == "").sum()),
        "lt_2_clean_tokens": int((word_counts < 2).sum()),
        "word_count_stats": {
            "min": int(word_counts.min()) if n_rows else 0,
            "p10": float(np.percentile(word_counts, 10)) if n_rows else 0.0,
            "median": float(np.median(word_counts)) if n_rows else 0.0,
            "mean": float(np.mean(word_counts)) if n_rows else 0.0,
            "p90": float(np.percentile(word_counts, 90)) if n_rows else 0.0,
            "max": int(word_counts.max()) if n_rows else 0,
        },
        "missing_or_blank_columns": null_counts,
        "duplicate_ids_within_split": dup_id_rows,
        "duplicate_lower_statements_within_split": dup_raw_rows,
        "duplicate_clean_statements_within_split": dup_clean_rows,
        "conflicting_label_groups_within_split": conflicting_groups,
        "six_class_distribution": six_dist,
        "unknown_label_rows": unknown_labels,
        "binary_distribution": {
            "lower_veracity_0": neg_count,
            "higher_veracity_1": pos_count,
            "positive_rate": float(pos_count / n_rows) if n_rows else 0.0,
            "imbalance_ratio_pos_to_neg": float(pos_count / neg_count) if neg_count else 0.0,
        },
        "unique_speakers": int(df["speaker"].fillna("").astype(str).str.strip().nunique()),
    }


def _cross_split_near_duplicates(
    source_texts: List[str],
    target_texts: List[str],
    threshold: float = 0.90,
) -> Dict[str, Any]:
    """Identify target rows whose max TF-IDF cosine similarity to source exceeds threshold."""
    valid_source = [t for t in source_texts if t]
    valid_target = [(i, t) for i, t in enumerate(target_texts) if t]
    if not valid_source or not valid_target:
        return {"threshold": threshold, "near_duplicate_target_rows": 0, "exact_clean_rows": 0}

    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
    src_mat = vec.fit_transform(valid_source)
    tgt_mat = vec.transform([t for _, t in valid_target])
    sims = linear_kernel(tgt_mat, src_mat)
    max_sims = np.asarray(sims.max(axis=1)).ravel()

    exact_set = set(valid_source)
    exact_hits = sum(1 for _, t in valid_target if t in exact_set)
    near_non_exact = sum(
        1 for (_, t), sim in zip(valid_target, max_sims) if sim >= threshold and t not in exact_set
    )
    near_total = int(np.sum(max_sims >= threshold))
    return {
        "threshold": threshold,
        "exact_clean_rows": int(exact_hits),
        "non_exact_near_duplicate_rows": int(near_non_exact),
        "total_ge_threshold_rows": near_total,
    }


def audit_liar_splits(
    data_dir: Path | str = Path("data/liar"),
    near_dup_threshold: float = 0.90,
) -> Dict[str, Any]:
    """Perform a full quality, parsing, duplicate, and leakage audit across LIAR TSV splits."""
    root = Path(data_dir)
    paths = {
        "train": root / "train.tsv",
        "valid": root / "valid.tsv",
        "test": root / "test.tsv",
    }

    frames: Dict[str, pd.DataFrame] = {}
    provenance: Dict[str, Any] = {}
    for split, path in paths.items():
        df = load_canonical_tsv(str(path))
        frames[split] = df
        raw_line_count = len(path.read_text(encoding="utf-8", errors="replace").splitlines())
        provenance[split] = {
            "path": str(path).replace("\\", "/"),
            "bytes": path.stat().st_size,
            "sha256": file_sha256(path),
            "raw_newline_count": raw_line_count,
            "quote_none_row_count": len(df),
            "default_quote_csv_row_count": _load_default_csv_reader_count(path),
        }

    split_reports = {split: _split_quality_stats(df, split) for split, df in frames.items()}

    clean_map = {
        split: df["statement"].fillna("").astype(str).map(clean_text).tolist()
        for split, df in frames.items()
    }
    lower_map = {
        split: df["statement"].fillna("").astype(str).str.strip().str.lower().tolist()
        for split, df in frames.items()
    }
    id_map = {split: set(df["id"].astype(str).tolist()) for split, df in frames.items()}
    speaker_map = {
        split: set(df["speaker"].fillna("").astype(str).str.strip().tolist()) - {""}
        for split, df in frames.items()
    }

    cross_overlap: Dict[str, Any] = {}
    pairs: Tuple[Tuple[str, str], ...] = (("train", "valid"), ("train", "test"), ("valid", "test"))
    for src, tgt in pairs:
        src_clean_set = set(clean_map[src]) - {""}
        src_lower_set = set(lower_map[src]) - {""}
        tgt_clean_hits = sum(1 for t in clean_map[tgt] if t and t in src_clean_set)
        tgt_lower_hits = sum(1 for t in lower_map[tgt] if t and t in src_lower_set)

        tgt_speakers = frames[tgt]["speaker"].fillna("").astype(str).str.strip()
        seen_speaker_rows = int(tgt_speakers.isin(speaker_map[src]).sum())
        shared_speakers = len(speaker_map[src] & speaker_map[tgt])

        cross_overlap[f"{src}_to_{tgt}"] = {
            "id_overlap": len(id_map[src] & id_map[tgt]),
            "target_rows_with_exact_lower_match_in_source": tgt_lower_hits,
            "target_rows_with_exact_clean_match_in_source": tgt_clean_hits,
            "near_duplicate_analysis": _cross_split_near_duplicates(
                clean_map[src], clean_map[tgt], threshold=near_dup_threshold
            ),
            "shared_unique_speakers": shared_speakers,
            "target_rows_from_source_speakers": seen_speaker_rows,
            "target_speaker_overlap_row_rate": float(seen_speaker_rows / len(frames[tgt]))
            if len(frames[tgt])
            else 0.0,
        }

    return {
        "schema_columns": list(LIAR_COLUMNS),
        "file_provenance": provenance,
        "split_reports": split_reports,
        "cross_split_overlap": cross_overlap,
    }


def prepare_leakage_audited_splits(
    data_dir: Path | str = Path("data/liar"),
    deduplicate_within_train: bool = True,
    deduplicate_across_eval_splits: bool = True,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """Load canonical LIAR splits and construct strictly clean zero-leakage partitions.

    Exclusions are recorded explicitly:
    1. Blank cleaned statements (after `clean_text`) are excluded if any.
    2. Optional within-train exact `clean_text` duplicates removed (keep first occurrence).
    3. Any valid/test rows whose `clean_text` collides with train are removed.
    4. Optional within-valid, within-test, and valid->test exact `clean_text` duplicates removed.
    """
    root = Path(data_dir)
    train_df = load_canonical_tsv(str(root / "train.tsv")).copy()
    valid_df = load_canonical_tsv(str(root / "valid.tsv")).copy()
    test_df = load_canonical_tsv(str(root / "test.tsv")).copy()

    for df in (train_df, valid_df, test_df):
        df["clean_text"] = df["statement"].fillna("").astype(str).map(clean_text)
        df["binary_label"] = df["label"].map(map_binary_label).astype(int)
        df["six_label"] = df["label"].fillna("").astype(str).str.strip().str.lower()

    audit_counts: Dict[str, Any] = {
        "raw_counts": {
            "train": len(train_df),
            "valid": len(valid_df),
            "test": len(test_df),
        }
    }

    # Drop empty cleaned text if any
    train_df = train_df[train_df["clean_text"] != ""].copy()
    valid_df = valid_df[valid_df["clean_text"] != ""].copy()
    test_df = test_df[test_df["clean_text"] != ""].copy()

    train_internal_removed = 0
    if deduplicate_within_train:
        before = len(train_df)
        train_df = train_df.drop_duplicates(subset=["clean_text"], keep="first").copy()
        train_internal_removed = before - len(train_df)

    train_texts = set(train_df["clean_text"])
    valid_train_overlap = int(valid_df["clean_text"].isin(train_texts).sum())
    test_train_overlap = int(test_df["clean_text"].isin(train_texts).sum())

    valid_df = valid_df[~valid_df["clean_text"].isin(train_texts)].copy()
    test_df = test_df[~test_df["clean_text"].isin(train_texts)].copy()

    valid_internal_removed = 0
    test_internal_removed = 0
    test_valid_overlap_removed = 0
    if deduplicate_across_eval_splits:
        v_before = len(valid_df)
        valid_df = valid_df.drop_duplicates(subset=["clean_text"], keep="first").copy()
        valid_internal_removed = v_before - len(valid_df)

        valid_texts = set(valid_df["clean_text"])
        test_valid_overlap_removed = int(test_df["clean_text"].isin(valid_texts).sum())
        test_df = test_df[~test_df["clean_text"].isin(valid_texts)].copy()

        t_before = len(test_df)
        test_df = test_df.drop_duplicates(subset=["clean_text"], keep="first").copy()
        test_internal_removed = t_before - len(test_df)

    audit_counts["exclusions"] = {
        "train_internal_duplicates": train_internal_removed,
        "valid_colliding_with_train": valid_train_overlap,
        "test_colliding_with_train": test_train_overlap,
        "valid_internal_duplicates": valid_internal_removed,
        "test_colliding_with_valid": test_valid_overlap_removed,
        "test_internal_duplicates": test_internal_removed,
    }
    audit_counts["clean_counts"] = {
        "train": len(train_df),
        "valid": len(valid_df),
        "test": len(test_df),
    }

    return (
        train_df.reset_index(drop=True),
        valid_df.reset_index(drop=True),
        test_df.reset_index(drop=True),
        audit_counts,
    )
