"""Regression tests for deterministic graph-based deduplication and syndication clustering."""

from __future__ import annotations

import itertools

from src.models import NormalizedArticle
from src.processing.deduplication import NewsDeduplicator


def _make_article(
    idx: int,
    title: str,
    publisher: str = "Publisher A",
    published_at: str = "2026-12-01T10:00:00Z",
) -> NormalizedArticle:
    return NormalizedArticle(
        id=f"art_{idx}",
        title=title,
        url=f"https://example.com/{idx}",
        publisher=publisher,
        published_at=published_at,
        ingested_at="2026-12-01T10:05:00Z",
        source_type="rss",
        summary="",
    )


def test_graph_clustering_is_permutation_invariant():
    """Cluster membership, primary selection, and cluster IDs must be identical across input permutations."""
    a1 = _make_article(
        1,
        "Reserve Bank keeps repo rate unchanged at 6.5 percent amid inflation watch",
        publisher="The Hindu",
        published_at="2026-12-01T08:00:00Z",
    )
    a2 = _make_article(
        2,
        "Reserve Bank keeps repo rate unchanged at 6.5 percent amid inflation watch",
        publisher="PTI Wire",
        published_at="2026-12-01T09:00:00Z",
    )
    a3 = _make_article(
        3,
        "RBI holds repo rate steady at 6.5 percent amid inflation monitoring",
        publisher="Indian Express",
        published_at="2026-12-01T10:00:00Z",
    )
    a4 = _make_article(
        4,
        "Monsoon rainfall surpasses seasonal average across Kerala coastal districts",
        publisher="Deccan Herald",
        published_at="2026-12-01T11:00:00Z",
    )

    dedup = NewsDeduplicator(exact_threshold=0.90, similar_threshold=0.45)
    baseline = dedup.find_related_and_duplicates([a1, a2, a3, a4])
    baseline_sig = [
        (c["cluster_id"], c["primary_article"].id, c["total_coverage_count"], c["publishers"])
        for c in baseline
    ]

    for perm in list(itertools.permutations([a1, a2, a3, a4]))[:8]:
        clusters = dedup.find_related_and_duplicates(list(perm))
        sig = [
            (c["cluster_id"], c["primary_article"].id, c["total_coverage_count"], c["publishers"])
            for c in clusters
        ]
        assert sig == baseline_sig


def test_exact_reprint_and_unrelated_separation():
    """Exact/wire reprints cluster together while distinct events remain separate."""
    wire_a = _make_article(
        1,
        "ISRO launches communication satellite GSAT-20 from Sriharikota",
        publisher="PIB",
    )
    wire_b = _make_article(
        2,
        "ISRO launches communication satellite GSAT-20 from Sriharikota",
        publisher="All India Radio",
    )
    distinct = _make_article(
        3,
        "Parliament passes banking amendment bill during winter session",
        publisher="Mint",
    )

    dedup = NewsDeduplicator()
    clusters = dedup.find_related_and_duplicates([wire_a, wire_b, distinct])
    assert len(clusters) == 2

    largest = clusters[0]
    assert largest["total_coverage_count"] == 2
    assert largest["related_articles"][0]["relationship"] == "exact_or_republished"
    assert "not independent factual confirmation" in largest["cluster_explanation"]


def test_transitive_similarity_forms_single_connected_component():
    """If A~B and B~C exceed threshold while A~C is lower, graph clustering groups {A, B, C}."""
    a = _make_article(1, "alpha beta gamma delta")
    b = _make_article(2, "gamma delta epsilon zeta")
    c = _make_article(3, "epsilon zeta eta theta")

    dedup = NewsDeduplicator(similar_threshold=0.25)
    clusters = dedup.find_related_and_duplicates([c, a, b])
    assert len(clusters) == 1
    assert clusters[0]["total_coverage_count"] == 3
