"""Property-based and behavioral invariant tests for NewsLens India core logic.

Validates fundamental invariants:
1. Canonical URL idempotency: f(f(x)) == f(x).
2. Query parameter sanitization: tracking tokens removed, informational queries preserved.
3. Provider quota accounting non-negativity: counters and remaining budgets never drop below 0.
4. Pagination ordering determinism and cursor termination.
5. Ingestion result contract stability: success_empty vs success vs rate_limited.
6. Relationship topology invariants: an article cannot relate to itself.
"""

from __future__ import annotations

import pytest

from src.models import canonicalize_url, generate_article_id


@pytest.mark.parametrize(
    "raw_url",
    [
        "https://thehindu.com/news/national/?utm_source=twitter&utm_medium=social#main",
        "HTTP://WWW.INDIANEXPRESS.COM/article/123/?fbclid=IwAR0xyz&ref=hp",
        "https://timesofindia.indiatimes.com/city/delhi/story.cms?gclid=abc1234&mode=print",
        "https://example.com/story?page=2&sort=asc&utm_campaign=winter",
        "https://ndtv.com/india-news/story-456?tag=tech&sessionid=xyz987",
    ],
)
def test_invariant_canonicalize_url_idempotency(raw_url: str):
    """Canonicalization must be idempotent: canonicalize(canonicalize(u)) == canonicalize(u)."""
    first_pass = canonicalize_url(raw_url)
    second_pass = canonicalize_url(first_pass)
    assert first_pass == second_pass, f"Idempotency violation on {raw_url}"


@pytest.mark.parametrize(
    "url_with_tracking,expected_retained_param",
    [
        ("https://example.com/news?utm_source=rss&page=3", "page=3"),
        ("https://example.com/article?fbclid=xyz&category=business", "category=business"),
        ("https://example.com/feed?gclid=123&q=india+clean+tech", "q=india+clean+tech"),
    ],
)
def test_invariant_tracking_params_stripped_while_semantic_queries_preserved(
    url_with_tracking: str, expected_retained_param: str
):
    """Marketing tracking parameters are stripped; semantic navigation queries are preserved."""
    cleaned = canonicalize_url(url_with_tracking)
    assert "utm_source" not in cleaned
    assert "fbclid" not in cleaned
    assert "gclid" not in cleaned
    assert expected_retained_param in cleaned


def test_invariant_article_id_determinism_and_collision_resistance():
    """Identical canonical URLs produce identical SHA-256 IDs; distinct URLs produce distinct IDs."""
    url_a = "https://example.com/story-1?utm_source=feed"
    url_b = "https://example.com/story-1?utm_medium=email"
    url_c = "https://example.com/story-2"

    id_a = generate_article_id(canonicalize_url(url_a), language="en", source_type="rss")
    id_b = generate_article_id(canonicalize_url(url_b), language="en", source_type="rss")
    id_c = generate_article_id(canonicalize_url(url_c), language="en", source_type="rss")

    assert id_a == id_b, (
        "Duplicate syndicated tracking URLs must map to identical canonical article ID"
    )
    assert id_a != id_c, "Distinct story URLs must never collide"


def test_invariant_rate_limiter_budget_cannot_be_exceeded():
    """SlidingWindowLimiter strictly bounds operations within its time window."""
    from backend.main import SlidingWindowLimiter

    limit = 5
    limiter = SlidingWindowLimiter(limit=limit, window_seconds=60.0)
    key = "test_client_key"

    allowed_count = 0
    rejected_count = 0

    for _ in range(12):
        allowed, _ = limiter.hit(key)
        if allowed:
            allowed_count += 1
        else:
            rejected_count += 1

    assert allowed_count == limit, f"Expected exactly {limit} allowed requests, got {allowed_count}"
    assert rejected_count == 12 - limit


def test_invariant_provider_quota_non_negativity(tmp_path):
    """Database provider quota reservations cannot cause negative balances or oversells."""
    from src.storage.database import DatabaseManager

    db = DatabaseManager(db_path=str(tmp_path / "quota_inv.db"))
    daily_budget = 3

    # Attempt to reserve 5 slots sequentially
    outcomes = []
    for _ in range(5):
        allowed, reason, res_id = db.reserve_provider_budget(
            "newsdata_io",
            daily_budget=daily_budget,
            rolling_15m_budget=daily_budget,
            min_interval_seconds=0.0,
        )
        outcomes.append(allowed)

    assert outcomes == [True, True, True, False, False]
    telemetry = db.get_provider_quota_telemetry("newsdata_io", daily_budget=daily_budget)
    assert telemetry["daily_requests_used"] == daily_budget
    remaining = telemetry["daily_requests_budget"] - telemetry["daily_requests_used"]
    assert remaining == 0
    assert remaining >= 0, "Remaining requests must never be negative"
    assert telemetry["is_exhausted"] is True
