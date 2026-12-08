"""Search Quality Evaluation Harness.

Computes information retrieval quality metrics comparing:
- Relational SQL LIKE wildcard matching
- SQLite FTS5 BM25 weighted ranking
- Fact-check evidence retrieval (dual FTS5 + BM25Plus)

Metrics evaluated:
- Precision@K (K=1, 3, 5)
- Recall@K
- Mean Reciprocal Rank (MRR)
- Normalized Discounted Cumulative Gain (nDCG@K)
- Success@K (hit rate)
- Zero-result rate
"""

import json
import math
import os
import sys
from typing import Any, Dict, List, Optional

# Ensure repository root on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.search.engine import ArticleSearchEngine
from src.search.fact_check_search import FactCheckSearchEngine
from src.storage.database import DatabaseManager


def compute_dcg(grades: List[int], k: int) -> float:
    """Computes Discounted Cumulative Gain at rank K."""
    dcg = 0.0
    for i, g in enumerate(grades[:k]):
        if g > 0:
            # Standard formulation: (2^rel - 1) / log2(rank + 1)
            dcg += (math.pow(2, g) - 1.0) / math.log2(i + 2)
    return dcg


def compute_ndcg(retrieved_ids: List[str], judgements: Dict[str, int], k: int = 5) -> float:
    """Computes Normalized Discounted Cumulative Gain at rank K."""
    actual_grades = [judgements.get(doc_id, 0) for doc_id in retrieved_ids[:k]]
    actual_dcg = compute_dcg(actual_grades, k)

    # Ideal DCG: sort all judged grades descending
    ideal_grades = sorted(judgements.values(), reverse=True)[:k]
    idcg = compute_dcg(ideal_grades, k)

    if idcg <= 0.0:
        return 0.0
    return round(actual_dcg / idcg, 4)


def evaluate_article_search(
    engine: ArticleSearchEngine, queries: List[Dict[str, Any]], search_mode: str
) -> Dict[str, float]:
    """Evaluates an article search strategy across test queries."""
    mrr_total = 0.0
    p1_total = 0.0
    p3_total = 0.0
    p5_total = 0.0
    r5_total = 0.0
    ndcg5_total = 0.0
    success1_total = 0.0
    zero_results = 0

    n = len(queries)
    if n == 0:
        return {}

    for q_entry in queries:
        query_text = q_entry["query"]
        judgements = {j["doc_id"]: j["grade"] for j in q_entry["judgements"]}
        relevant_ids = set(judgements.keys())

        # Execute search
        res = engine.search_articles(
            query=query_text,
            search_mode=search_mode,
            sort_order="Relevance" if search_mode == "fts" else "Recency",
            limit=10,
        )
        retrieved_ids = [item.id for item in res["items"]]

        if not retrieved_ids:
            zero_results += 1

        # Reciprocal Rank (MRR)
        first_rel_rank: Optional[int] = None
        for rank, doc_id in enumerate(retrieved_ids, start=1):
            if doc_id in relevant_ids:
                first_rel_rank = rank
                break
        if first_rel_rank is not None:
            mrr_total += 1.0 / first_rel_rank
            if first_rel_rank == 1:
                success1_total += 1.0

        # Precision@K
        p1_total += sum(1 for d in retrieved_ids[:1] if d in relevant_ids) / 1.0
        p3_total += sum(1 for d in retrieved_ids[:3] if d in relevant_ids) / 3.0
        p5_total += sum(1 for d in retrieved_ids[:5] if d in relevant_ids) / 5.0

        # Recall@5
        if relevant_ids:
            hits_at_5 = sum(1 for d in retrieved_ids[:5] if d in relevant_ids)
            r5_total += hits_at_5 / float(len(relevant_ids))

        # nDCG@5
        ndcg5_total += compute_ndcg(retrieved_ids, judgements, k=5)

    return {
        "queries_evaluated": n,
        "mrr": round(mrr_total / n, 4),
        "success_at_1": round(success1_total / n, 4),
        "precision_at_1": round(p1_total / n, 4),
        "precision_at_3": round(p3_total / n, 4),
        "precision_at_5": round(p5_total / n, 4),
        "recall_at_5": round(r5_total / n, 4),
        "ndcg_at_5": round(ndcg5_total / n, 4),
        "zero_result_rate": round(zero_results / n, 4),
    }


def evaluate_fact_check_retrieval(
    fc_engine: FactCheckSearchEngine, queries: List[Dict[str, Any]]
) -> Dict[str, float]:
    """Evaluates fact-check retrieval quality and coverage status accuracy."""
    mrr_total = 0.0
    exact_hit_total = 0.0
    no_match_correct = 0.0
    no_match_count = 0
    positive_queries = 0

    for q_entry in queries:
        query_text = q_entry["query"]
        target_id = q_entry.get("target_claim_id")
        expected_type = q_entry.get("expected_match_type")

        res = fc_engine.search_fact_checks(query=query_text, top_k=5)
        matches = res.get("matches", [])
        status = res.get("status")

        if expected_type == "none":
            no_match_count += 1
            if status == "NO_MATCH" and len(matches) == 0:
                no_match_correct += 1.0
            continue

        positive_queries += 1
        # Reciprocal Rank of target claim
        rank_found: Optional[int] = None
        for r_idx, m in enumerate(matches, start=1):
            if m.claim_id == target_id:
                rank_found = r_idx
                break

        if rank_found is not None:
            mrr_total += 1.0 / rank_found
            if rank_found == 1:
                exact_hit_total += 1.0

    return {
        "positive_queries": positive_queries,
        "fact_check_mrr": round(mrr_total / max(1, positive_queries), 4),
        "fact_check_top1_hit_rate": round(exact_hit_total / max(1, positive_queries), 4),
        "unrelated_no_match_accuracy": round(no_match_correct / max(1, no_match_count), 4),
    }


def main() -> int:
    eval_file = os.path.join("tests", "data", "search_eval_queries.json")
    if not os.path.exists(eval_file):
        print(f"ERROR: Evaluation set not found at {eval_file}", file=sys.stderr)
        return 1

    with open(eval_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    db = DatabaseManager(db_path="data/newslens.db")
    engine = ArticleSearchEngine(db)
    fc_engine = FactCheckSearchEngine(db)

    print("================ SEARCH QUALITY EVALUATION ================")
    print(f"Corpus: data/newslens.db (Articles: {db.get_article_count()})")
    print(f"Evaluation Dataset: {eval_file}\n")

    # 1. Evaluate SQL LIKE
    like_metrics = evaluate_article_search(engine, data["article_queries"], search_mode="like")
    print("--- 1. Relational SQL LIKE Wildcard ---")
    for k, v in like_metrics.items():
        print(f"  {k:20s}: {v}")

    # 2. Evaluate SQLite FTS5 BM25
    fts_metrics = evaluate_article_search(engine, data["article_queries"], search_mode="fts")
    print("\n--- 2. SQLite FTS5 BM25 Weighted Search ---")
    for k, v in fts_metrics.items():
        print(f"  {k:20s}: {v}")

    # 3. Evaluate Fact-Check Retrieval
    fc_metrics = evaluate_fact_check_retrieval(fc_engine, data["fact_check_queries"])
    print("\n--- 3. Fact-Check Evidence Retrieval (Dual FTS5 + BM25Plus) ---")
    for k, v in fc_metrics.items():
        print(f"  {k:20s}: {v}")

    print("\n================ EVALUATION SUMMARY ================")
    mrr_diff = fts_metrics["mrr"] - like_metrics["mrr"]
    ndcg_diff = fts_metrics["ndcg_at_5"] - like_metrics["ndcg_at_5"]
    print(
        f"MRR Gain (FTS5 vs LIKE):    {mrr_diff:+.4f} ({fts_metrics['mrr']} vs {like_metrics['mrr']})"
    )
    print(
        f"nDCG@5 Gain (FTS5 vs LIKE): {ndcg_diff:+.4f} ({fts_metrics['ndcg_at_5']} vs {like_metrics['ndcg_at_5']})"
    )
    print(
        f"P@1 (FTS5 vs LIKE):         {fts_metrics['precision_at_1']} vs {like_metrics['precision_at_1']}"
    )
    print(f"Fact-Check MRR:             {fc_metrics['fact_check_mrr']}")
    print(f"No-Match Accuracy:          {fc_metrics['unrelated_no_match_accuracy'] * 100:.1f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
