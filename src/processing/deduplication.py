"""Duplicate and related-news detection for NewsLens India.

Identifies:
1. Exact or near-identical duplicate headlines across publishers.
2. Thematic / related coverage using character/word n-gram TF-IDF cosine similarity.
Classifies relationships as 'exact_duplicate', 'likely_duplicate', or 'similar_coverage'.
Preserves all original publisher attributions and source URLs.
"""

import hashlib
from collections import deque
from typing import Any, Dict, List, Tuple

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.models import NormalizedArticle
from src.preprocessing.cleaner import clean_text

# Minimum cosine similarity for a stored article to be reported as related to
# arbitrary user query text. Shared with the UI so the stated threshold and the
# applied threshold cannot drift apart.
QUERY_MIN_SIMILARITY = 0.15


def _canonical_article_key(article: NormalizedArticle) -> Tuple[str, str, str, str, str]:
    """Deterministic sort key independent of input list ordering."""
    return (
        str(article.published_at or "9999-12-31T23:59:59Z"),
        str(article.url or "").strip().lower(),
        str(article.title or "").strip().lower(),
        str(article.publisher or "").strip().lower(),
        str(article.id or ""),
    )


class NewsDeduplicator:
    """Deterministic graph-based clustering and relationship discovery engine for news articles."""

    def __init__(self, exact_threshold: float = 0.90, similar_threshold: float = 0.55):
        self.exact_threshold = exact_threshold
        self.similar_threshold = similar_threshold

    def classify_relationship(self, sim: float) -> str:
        if sim >= self.exact_threshold:
            return "exact_or_republished"
        elif sim >= 0.70:
            return "likely_syndicated"
        elif sim >= self.similar_threshold:
            return "similar_coverage"
        return "unrelated"

    def find_related_and_duplicates(
        self, articles: List[NormalizedArticle]
    ) -> List[Dict[str, Any]]:
        """Groups articles into deterministic connected-component clusters based on headline similarity.

        Clustering is invariant to input article ordering. Preserves all original
        publisher attributions, URLs, timestamps, and pairwise similarity scores,
        and never equates lexical similarity with independent editorial confirmation.
        """
        if not articles:
            return []

        ordered_articles = sorted(articles, key=_canonical_article_key)

        if len(ordered_articles) == 1:
            only = ordered_articles[0]
            cid = hashlib.sha256(_canonical_article_key(only)[1].encode("utf-8")).hexdigest()[:12]
            return [
                {
                    "cluster_id": f"clu_{cid}",
                    "primary_article": only,
                    "related_articles": [],
                    "publishers": [only.publisher],
                    "total_coverage_count": 1,
                    "cluster_explanation": "Single-article cluster with no lexical headline matches above threshold.",
                }
            ]

        cleaned_titles = [clean_text(a.title) for a in ordered_articles]

        try:
            vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
            tfidf_matrix = vectorizer.fit_transform(cleaned_titles)
            sim_matrix = cosine_similarity(tfidf_matrix)
        except Exception:
            sim_matrix = np.eye(len(ordered_articles))

        n = len(ordered_articles)
        adjacency: List[List[int]] = [[] for _ in range(n)]
        for i in range(n):
            for j in range(i + 1, n):
                if float(sim_matrix[i, j]) >= self.similar_threshold:
                    adjacency[i].append(j)
                    adjacency[j].append(i)

        visited = [False] * n
        clusters: List[Dict[str, Any]] = []

        for start in range(n):
            if visited[start]:
                continue
            component: List[int] = []
            queue: deque[int] = deque([start])
            visited[start] = True
            while queue:
                node = queue.popleft()
                component.append(node)
                for neighbor in adjacency[node]:
                    if not visited[neighbor]:
                        visited[neighbor] = True
                        queue.append(neighbor)

            # Select deterministic graph medoid: highest total similarity to component,
            # breaking ties by earliest/canonical article key.
            rep_idx = min(
                component,
                key=lambda idx: (
                    -round(sum(float(sim_matrix[idx, other]) for other in component), 6),
                    _canonical_article_key(ordered_articles[idx]),
                ),
            )
            primary = ordered_articles[rep_idx]

            related: List[Dict[str, Any]] = []
            publishers = {primary.publisher}
            member_keys = [_canonical_article_key(ordered_articles[idx])[1] for idx in component]

            for idx in component:
                if idx == rep_idx:
                    continue
                art = ordered_articles[idx]
                sim = float(sim_matrix[rep_idx, idx])
                rel_type = (
                    self.classify_relationship(sim)
                    if sim >= self.similar_threshold
                    else "transitive_related_coverage"
                )
                related.append(
                    {
                        "article": art,
                        "similarity": round(sim, 3),
                        "relationship": rel_type,
                    }
                )
                publishers.add(art.publisher)

            related.sort(
                key=lambda x: (
                    -(float(x["similarity"]) if isinstance(x["similarity"], (int, float)) else 0.0),
                    _canonical_article_key(x["article"]),
                )
            )

            cid_seed = "|".join(sorted(member_keys))
            cluster_id = f"clu_{hashlib.sha256(cid_seed.encode('utf-8')).hexdigest()[:12]}"
            explanation = (
                f"Graph connected component of {len(component)} article(s) linked by TF-IDF (1,2)-gram "
                f"headline cosine similarity >= {self.similar_threshold:.2f}. "
                "Lexical similarity indicates shared headline phrasing, not independent factual confirmation."
            )

            clusters.append(
                {
                    "cluster_id": cluster_id,
                    "primary_article": primary,
                    "related_articles": related,
                    "publishers": sorted(publishers),
                    "total_coverage_count": 1 + len(related),
                    "cluster_explanation": explanation,
                }
            )

        clusters.sort(
            key=lambda c: (
                -int(c["total_coverage_count"]),
                tuple(-ord(ch) for ch in str(c["primary_article"].published_at or "")),
                _canonical_article_key(c["primary_article"])[1:],
            )
        )
        return clusters

    def find_related_to_query(
        self,
        query_text: str,
        articles: List[NormalizedArticle],
        top_n: int = 5,
        min_sim: float = QUERY_MIN_SIMILARITY,
    ) -> List[Dict[str, Any]]:
        """Finds related articles from an article list against arbitrary user text."""
        if not query_text or not articles:
            return []

        cleaned_query = clean_text(query_text)
        cleaned_titles = [clean_text(a.title) for a in articles]

        try:
            vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
            all_texts = [cleaned_query] + cleaned_titles
            matrix = vectorizer.fit_transform(all_texts)
            query_vec = matrix[0:1]
            doc_vecs = matrix[1:]
            scores = cosine_similarity(query_vec, doc_vecs)[0]
        except Exception:
            return []

        results = []
        for i, score in enumerate(scores):
            if score >= min_sim:
                rel_type = self.classify_relationship(float(score))
                results.append(
                    {
                        "article": articles[i],
                        "similarity": round(float(score), 3),
                        "relationship": rel_type,
                    }
                )

        results.sort(
            key=lambda x: (
                float(x["similarity"]) if isinstance(x["similarity"], (int, float)) else 0.0
            ),
            reverse=True,
        )
        return results[:top_n]
