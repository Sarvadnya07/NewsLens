"""Hybrid Retrieval & Reciprocal Rank Fusion (RRF) Architecture Interface.

Provides a decoupled abstraction for combining lexical search (BM25, FTS5)
with optional future dense semantic vector search (e.g. BGE-small / fastembed).

Follows Cormack et al. (2009) Reciprocal Rank Fusion:
    RRF_Score(d) = sum_{m in M} (1 / (k + rank_m(d)))
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List


class BaseRetriever(ABC):
    """Abstract interface that any search retriever must satisfy."""

    @abstractmethod
    def retrieve(self, query: str, top_k: int = 10) -> List[Dict[str, Any]]:
        """Executes retrieval and returns list of dicts with 'id' and 'score' keys."""
        pass


def reciprocal_rank_fusion(
    ranked_lists: List[List[Dict[str, Any]]],
    k: int = 60,
    top_k: int = 10,
    id_key: str = "id",
) -> List[Dict[str, Any]]:
    """Combines multiple ranked candidate lists using Reciprocal Rank Fusion (RRF).

    Parameters:
    - ranked_lists: List of candidate result lists (each sorted in descending relevance order).
    - k: Smoothing constant (default: 60, standard in IR literature).
    - top_k: Maximum number of merged results to return.
    - id_key: Key in each result dictionary representing the unique document identifier.

    Returns:
    - Merged list of result dictionaries with an added 'rrf_score' key, sorted descending.
    """
    if k <= 0:
        raise ValueError(f"Smoothing constant k must be positive, got {k}")
    if top_k <= 0:
        return []

    scores: Dict[str, float] = {}
    doc_map: Dict[str, Dict[str, Any]] = {}

    for ranked_list in ranked_lists:
        for rank, item in enumerate(ranked_list, start=1):
            doc_id = str(item.get(id_key, "")).strip()
            if not doc_id:
                continue

            # Store the richest representation of the document
            if doc_id not in doc_map or len(item) > len(doc_map[doc_id]):
                doc_map[doc_id] = dict(item)

            rrf_contribution = 1.0 / (k + rank)
            scores[doc_id] = scores.get(doc_id, 0.0) + rrf_contribution

    # Deterministic tie-breaking: primary score descending, secondary doc_id ascending
    sorted_ids = sorted(scores.keys(), key=lambda doc_id: (-scores[doc_id], doc_id))

    results: List[Dict[str, Any]] = []
    for doc_id in sorted_ids[:top_k]:
        item = doc_map[doc_id]
        item["rrf_score"] = round(scores[doc_id], 6)
        results.append(item)

    return results
