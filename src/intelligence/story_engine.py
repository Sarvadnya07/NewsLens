"""Story Intelligence Engine V2 for NewsLens India.

Provides:
1. Explainable multi-signal article similarity (title TF-IDF, summary TF-IDF,
   keyword overlap, and exact URL/title checks).
2. Deterministic story clustering with stable IDs and canonical headline selection.
3. Syndication and source-independence analysis distinguishing deterministic
   duplicates from inferred syndication or potentially independent coverage.
4. Chronological story timelines without fabricating missing publication timestamps.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit, urlunsplit

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.models import NormalizedArticle, normalize_published_at
from src.preprocessing.cleaner import clean_text

RELATIONSHIP_CONFIRMED_DUPLICATE = "confirmed_duplicate"
RELATIONSHIP_PROBABLE_SYNDICATION = "probable_syndication"
RELATIONSHIP_SIMILAR_COVERAGE = "similar_coverage"
RELATIONSHIP_POTENTIALLY_INDEPENDENT = "potentially_independent"
RELATIONSHIP_UNKNOWN = "unknown_relationship"

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "that",
        "this",
        "into",
        "over",
        "after",
        "under",
        "about",
        "above",
        "below",
        "amid",
        "says",
        "said",
        "india",
        "indian",
        "news",
        "report",
        "reports",
        "live",
        "updates",
        "update",
        "today",
        "new",
        "has",
        "have",
        "had",
        "are",
        "was",
        "were",
        "will",
        "been",
        "being",
        "more",
        "than",
        "its",
        "their",
        "they",
        "who",
        "what",
        "when",
        "where",
        "why",
        "how",
        "not",
        "but",
        "out",
        "off",
        "all",
        "can",
        "may",
    }
)

_WIRE_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("Press Trust of India (PTI)", re.compile(r"\b(PTI|Press Trust of India)\b", re.IGNORECASE)),
    (
        "Asian News International (ANI)",
        re.compile(r"\b(ANI|Asian News International)\b", re.IGNORECASE),
    ),
    ("Reuters", re.compile(r"\bReuters\b", re.IGNORECASE)),
    ("Associated Press (AP)", re.compile(r"\b(Associated Press|AP Wire)\b", re.IGNORECASE)),
    ("Agence France-Presse (AFP)", re.compile(r"\b(AFP|Agence France-Presse)\b", re.IGNORECASE)),
    ("United News of India (UNI)", re.compile(r"\b(UNI|United News of India)\b", re.IGNORECASE)),
)


@dataclass(frozen=True)
class StorySimilarityConfig:
    """Configurable similarity thresholds for Story Intelligence V2."""

    exact_threshold: float = 0.92
    syndication_threshold: float = 0.72
    similar_threshold: float = 0.52
    independent_floor: float = 0.35


def normalize_article_text(text: Optional[str]) -> str:
    """Normalizes article text for deterministic lexical comparison."""
    cleaned = clean_text(text or "")
    cleaned = re.sub(r"[^\w\s]", " ", cleaned.lower(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_canonical_url(url: Optional[str]) -> str:
    """Normalizes URLs by removing query tracking parameters and fragments."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
        path = parts.path.rstrip("/")
        return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, "", ""))
    except Exception:
        return raw.lower().rstrip("/")


def extract_content_keywords(text: Optional[str], min_len: int = 3) -> List[str]:
    """Extracts sorted unique normalized content keywords excluding stopwords."""
    norm = normalize_article_text(text)
    if not norm:
        return []
    tokens = {
        tok
        for tok in norm.split()
        if len(tok) >= min_len and tok not in _STOPWORDS and not tok.isdigit()
    }
    return sorted(tokens)


def extract_wire_agency(article: NormalizedArticle) -> Optional[str]:
    """Extracts explicit wire agency attribution from article title or summary."""
    combined = f"{article.title or ''} {article.summary or ''}"
    for label, pattern in _WIRE_PATTERNS:
        if pattern.search(combined):
            return label
    return None


_TOKEN_PATTERN_RE = re.compile(r"(?u)\b\w\w+\b")


def _ngram_l2_vector(text: str) -> tuple[dict[str, int], float]:
    """Builds unigram+bigram counts and L2 norm matching TfidfVectorizer(ngram_range=(1,2), use_idf=False)."""
    if not text:
        return {}, 0.0
    tokens = _TOKEN_PATTERN_RE.findall(text.lower())
    if not tokens:
        return {}, 0.0
    counts: dict[str, int] = {}
    for tok in tokens:
        counts[tok] = counts.get(tok, 0) + 1
    for i in range(len(tokens) - 1):
        bg = f"{tokens[i]} {tokens[i + 1]}"
        counts[bg] = counts.get(bg, 0) + 1
    norm_sq = sum(v * v for v in counts.values())
    return counts, (norm_sq**0.5) if norm_sq > 0 else 0.0


def _cosine_from_vectors(
    vec_a: tuple[dict[str, int], float],
    vec_b: tuple[dict[str, int], float],
) -> float:
    counts_a, norm_a = vec_a
    counts_b, norm_b = vec_b
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    if len(counts_a) > len(counts_b):
        counts_a, counts_b = counts_b, counts_a
    dot = sum(v * counts_b[k] for k, v in counts_a.items() if k in counts_b)
    if dot <= 0:
        return 0.0
    return max(0.0, min(1.0, float(dot / (norm_a * norm_b))))


def _pairwise_tfidf_cosine(text_a: str, text_b: str) -> float:
    if not text_a or not text_b:
        return 0.0
    if text_a == text_b:
        return 1.0
    return _cosine_from_vectors(_ngram_l2_vector(text_a), _ngram_l2_vector(text_b))


@dataclass(frozen=True)
class _PreparedArticle:
    norm_title: str
    norm_desc: str
    norm_url: str
    title_vec: tuple[dict[str, int], float]
    desc_vec: tuple[dict[str, int], float]
    keywords: set[str]
    wire_agency: Optional[str]
    pub_lower: str
    missing_pub: bool


def _prepare_article_features(article: NormalizedArticle) -> _PreparedArticle:
    norm_title = normalize_article_text(article.title)
    norm_desc = normalize_article_text(article.summary)
    norm_url = normalize_canonical_url(article.url)
    combined_norm = f"{norm_title} {norm_desc}".strip()
    keywords = {
        tok
        for tok in combined_norm.split()
        if len(tok) >= 3 and tok not in _STOPWORDS and not tok.isdigit()
    }
    pub = str(article.publisher or "").strip()
    pub_lower = pub.lower()
    missing_pub = not pub or pub_lower == "unknown"
    return _PreparedArticle(
        norm_title=norm_title,
        norm_desc=norm_desc,
        norm_url=norm_url,
        title_vec=_ngram_l2_vector(norm_title),
        desc_vec=_ngram_l2_vector(norm_desc) if norm_desc else ({}, 0.0),
        keywords=keywords,
        wire_agency=extract_wire_agency(article),
        pub_lower=pub_lower,
        missing_pub=missing_pub,
    )


def _compute_prepared_similarity(
    pa: _PreparedArticle,
    pb: _PreparedArticle,
    config: Optional[StorySimilarityConfig] = None,
) -> Dict[str, Any]:
    cfg = config or StorySimilarityConfig()
    exact_title_match = bool(pa.norm_title and pa.norm_title == pb.norm_title)
    exact_url_match = bool(pa.norm_url and pa.norm_url == pb.norm_url)

    title_sim = (
        1.0
        if exact_title_match
        else (
            _cosine_from_vectors(pa.title_vec, pb.title_vec)
            if pa.norm_title and pb.norm_title
            else 0.0
        )
    )
    has_both_descriptions = bool(pa.norm_desc and pb.norm_desc)
    desc_sim = (
        (1.0 if pa.norm_desc == pb.norm_desc else _cosine_from_vectors(pa.desc_vec, pb.desc_vec))
        if has_both_descriptions
        else 0.0
    )

    union_kw = pa.keywords | pb.keywords
    shared_kw = sorted(pa.keywords & pb.keywords)
    kw_overlap = (len(shared_kw) / len(union_kw)) if union_kw else 0.0

    if exact_title_match or exact_url_match:
        combined = 1.0
    elif has_both_descriptions:
        combined = 0.60 * title_sim + 0.25 * desc_sim + 0.15 * kw_overlap
    else:
        combined = 0.75 * title_sim + 0.25 * kw_overlap
    combined = round(max(0.0, min(1.0, combined)), 4)

    evidence: List[str] = []
    if exact_url_match:
        evidence.append("Exact canonical URL match")
    if exact_title_match:
        evidence.append("Exact normalized headline match")
    evidence.append(f"Title TF-IDF similarity={round(title_sim, 3)}")
    if has_both_descriptions:
        evidence.append(f"Summary TF-IDF similarity={round(desc_sim, 3)}")
    else:
        evidence.append("Summary comparison unavailable for one or both articles")
    evidence.append(f"Keyword overlap={round(kw_overlap, 3)} ({len(shared_kw)} shared terms)")

    shared_wire = pa.wire_agency if (pa.wire_agency and pa.wire_agency == pb.wire_agency) else None
    any_wire = pa.wire_agency or pb.wire_agency
    if shared_wire:
        evidence.append(f"Both articles cite wire service: {shared_wire}")
    elif any_wire:
        evidence.append(f"Wire service attribution present: {any_wire}")

    missing_pub = pa.missing_pub or pb.missing_pub
    rel_type, confidence, is_fact = _classify_pair(
        combined=combined,
        kw_overlap=kw_overlap,
        exact_title_match=exact_title_match,
        exact_url_match=exact_url_match,
        same_publisher=(pa.pub_lower == pb.pub_lower and not missing_pub),
        missing_publisher=missing_pub,
        shared_wire=shared_wire,
        any_wire=any_wire,
        cfg=cfg,
    )

    return {
        "combined_score": combined,
        "title_similarity": round(title_sim, 4),
        "description_similarity": round(desc_sim, 4) if has_both_descriptions else None,
        "keyword_overlap": round(kw_overlap, 4),
        "shared_keywords": shared_kw[:12],
        "exact_title_match": exact_title_match,
        "exact_url_match": exact_url_match,
        "shared_wire": shared_wire,
        "relationship_type": rel_type,
        "relationship_confidence": confidence,
        "is_deterministic_fact": is_fact,
        "evidence": evidence,
    }


def compute_article_similarity(
    article_a: NormalizedArticle,
    article_b: NormalizedArticle,
    config: Optional[StorySimilarityConfig] = None,
) -> Dict[str, Any]:
    """Computes explainable multi-signal similarity between two articles."""
    return _compute_prepared_similarity(
        _prepare_article_features(article_a),
        _prepare_article_features(article_b),
        config,
    )


def _classify_pair(
    *,
    combined: float,
    kw_overlap: float,
    exact_title_match: bool,
    exact_url_match: bool,
    same_publisher: bool,
    missing_publisher: bool,
    shared_wire: Optional[str],
    any_wire: Optional[str],
    cfg: StorySimilarityConfig,
) -> Tuple[str, float, bool]:
    if (
        exact_url_match
        or exact_title_match
        or (combined >= cfg.exact_threshold and kw_overlap >= 0.80)
    ):
        is_fact = exact_url_match or exact_title_match
        conf = 1.0 if is_fact else round(min(0.98, combined), 3)
        return RELATIONSHIP_CONFIRMED_DUPLICATE, conf, is_fact

    if shared_wire and combined >= cfg.independent_floor:
        return RELATIONSHIP_PROBABLE_SYNDICATION, round(min(0.92, max(0.75, combined)), 3), False

    if any_wire and combined >= 0.30 and not missing_publisher:
        return RELATIONSHIP_PROBABLE_SYNDICATION, round(min(0.85, max(0.65, combined)), 3), False

    if combined >= cfg.syndication_threshold:
        if same_publisher:
            return RELATIONSHIP_CONFIRMED_DUPLICATE, round(combined, 3), False
        return RELATIONSHIP_PROBABLE_SYNDICATION, round(combined, 3), False

    if combined >= cfg.similar_threshold:
        return RELATIONSHIP_SIMILAR_COVERAGE, round(combined, 3), False

    if missing_publisher:
        return RELATIONSHIP_UNKNOWN, round(max(0.1, combined), 3), False

    if combined >= cfg.independent_floor:
        return RELATIONSHIP_POTENTIALLY_INDEPENDENT, round(combined, 3), False

    return RELATIONSHIP_UNKNOWN, round(combined, 3), False


def _canonical_article_key(article: NormalizedArticle) -> Tuple[str, str, str, str, str]:
    pub_iso = normalize_published_at(article.published_at) or "9999-12-31T23:59:59Z"
    return (
        pub_iso,
        normalize_canonical_url(article.url),
        normalize_article_text(article.title),
        str(article.publisher or "").strip().lower(),
        str(article.id or ""),
    )


def _article_sort_ts(article: NormalizedArticle) -> Tuple[str, str, str]:
    """Returns (sort_timestamp, timestamp_source, raw_published_at) without fabricating dates."""
    pub = normalize_published_at(article.published_at)
    if pub:
        return pub, "published_at", pub
    ing = normalize_published_at(article.ingested_at)
    if ing:
        return ing, "ingested_at", ""
    return "9999-12-31T23:59:59Z", "unavailable", ""


class StoryIntelligenceEngine:
    """Builds story clusters, syndication/independence metrics, and chronological timelines."""

    def __init__(self, config: Optional[StorySimilarityConfig] = None):
        self.config = config or StorySimilarityConfig()

    def build_story_clusters(self, articles: Sequence[NormalizedArticle]) -> List[Dict[str, Any]]:
        if not articles:
            return []

        ordered = sorted(articles, key=_canonical_article_key)
        n = len(ordered)

        prepared = [_prepare_article_features(a) for a in ordered]

        # Fast vectorized matrix for candidate pruning, followed by multi-signal refinement
        texts = [f"{p.norm_title} {p.norm_desc}".strip() for p in prepared]
        try:
            vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
            tfidf = vec.fit_transform(texts)
            coarse_sim = cosine_similarity(tfidf)
        except Exception:
            coarse_sim = np.eye(n)

        adjacency: List[List[int]] = [[] for _ in range(n)]
        pair_details: Dict[Tuple[int, int], Dict[str, Any]] = {}
        coarse_floor = max(0.20, self.config.similar_threshold - 0.25)

        for i in range(n):
            pi = prepared[i]
            for j in range(i + 1, n):
                pj = prepared[j]
                if float(coarse_sim[i, j]) < coarse_floor:
                    # Also check exact URL/title match in case text vectors differed
                    if not (
                        (pi.norm_title and pi.norm_title == pj.norm_title)
                        or (pi.norm_url and pi.norm_url == pj.norm_url)
                    ):
                        continue
                detail = _compute_prepared_similarity(pi, pj, self.config)
                if detail["combined_score"] >= self.config.similar_threshold or (
                    detail["shared_wire"] is not None
                    and detail["combined_score"] >= self.config.independent_floor
                ):
                    adjacency[i].append(j)
                    adjacency[j].append(i)
                    pair_details[(i, j)] = detail
                    pair_details[(j, i)] = detail

        visited = [False] * n
        clusters: List[Dict[str, Any]] = []

        for start in range(n):
            if visited[start]:
                continue
            comp: List[int] = []
            queue: deque[int] = deque([start])
            visited[start] = True
            while queue:
                node = queue.popleft()
                comp.append(node)
                for nbr in adjacency[node]:
                    if not visited[nbr]:
                        visited[nbr] = True
                        queue.append(nbr)

            clusters.append(self._summarize_cluster(ordered, comp, pair_details))

        clusters.sort(
            key=lambda c: (
                -c["total_article_count"],
                -(len(c["publishers"])),
                c["canonical_title"].lower(),
                c["cluster_id"],
            )
        )
        return clusters

    def _summarize_cluster(
        self,
        ordered: Sequence[NormalizedArticle],
        component: List[int],
        pair_details: Dict[Tuple[int, int], Dict[str, Any]],
    ) -> Dict[str, Any]:
        # Choose medoid maximizing total similarity, breaking ties deterministically
        rep_idx = min(
            component,
            key=lambda idx: (
                -round(
                    sum(
                        pair_details.get((idx, other), {}).get("combined_score", 0.0)
                        for other in component
                        if other != idx
                    ),
                    6,
                ),
                _canonical_article_key(ordered[idx]),
            ),
        )
        primary = ordered[rep_idx]

        # Stable cluster ID from sorted member article IDs/keys
        member_anchors = sorted(
            str(ordered[idx].id or normalize_canonical_url(ordered[idx].url)) for idx in component
        )
        cluster_id = (
            f"story_{hashlib.sha256('|'.join(member_anchors).encode('utf-8')).hexdigest()[:16]}"
        )

        # Best summary across component
        summaries = [
            str(ordered[idx].summary or "").strip()
            for idx in component
            if str(ordered[idx].summary or "").strip()
        ]
        cluster_summary = max(summaries, key=len) if summaries else ""

        members: List[Dict[str, Any]] = []
        publishers_set: set[str] = set()
        unknown_publisher_count = 0
        syndicated_groups: Dict[str, List[str]] = defaultdict(list)
        origin_buckets: set[str] = set()

        for idx in component:
            art = ordered[idx]
            pub_clean = str(art.publisher or "").strip()
            if not pub_clean or pub_clean.lower() == "unknown":
                unknown_publisher_count += 1
            else:
                publishers_set.add(pub_clean)

            wire = extract_wire_agency(art)
            sim_info: Dict[str, Any]
            if idx == rep_idx:
                sim_info = {
                    "combined_score": 1.0,
                    "title_similarity": 1.0,
                    "description_similarity": 1.0 if (art.summary or "").strip() else None,
                    "keyword_overlap": 1.0,
                    "relationship_type": RELATIONSHIP_CONFIRMED_DUPLICATE,
                    "relationship_confidence": 1.0,
                    "is_deterministic_fact": True,
                    "evidence": ["Canonical representative article for this story cluster"],
                    "shared_wire": wire,
                }
            else:
                sim_info = pair_details.get((rep_idx, idx)) or compute_article_similarity(
                    primary, art, self.config
                )

            rel_type = sim_info["relationship_type"]
            if wire:
                syndicated_groups[f"wire:{wire}"].append(art.id)
                origin_buckets.add(f"wire:{wire}")
            elif rel_type in (RELATIONSHIP_CONFIRMED_DUPLICATE, RELATIONSHIP_PROBABLE_SYNDICATION):
                syndicated_groups["high_similarity_cluster"].append(art.id)
                origin_buckets.add("primary_syndicated_origin")
            elif pub_clean and pub_clean.lower() != "unknown":
                origin_buckets.add(f"pub:{pub_clean.lower()}")
            else:
                origin_buckets.add(f"unknown:{art.id}")

            members.append(
                {
                    "article": art,
                    "is_primary": idx == rep_idx,
                    "similarity": round(float(sim_info["combined_score"]), 3),
                    "title_similarity": round(float(sim_info["title_similarity"]), 3),
                    "description_similarity": sim_info["description_similarity"],
                    "keyword_overlap": round(float(sim_info["keyword_overlap"]), 3),
                    "relationship": rel_type,
                    "relationship_confidence": sim_info["relationship_confidence"],
                    "is_deterministic_fact": sim_info["is_deterministic_fact"],
                    "evidence": sim_info["evidence"],
                    "wire_agency": wire,
                }
            )

        members.sort(
            key=lambda m: (
                0 if m["is_primary"] else 1,
                -float(m["similarity"]),
                _canonical_article_key(m["article"]),
            )
        )

        # Chronological timeline (no fabricated timestamps)
        timeline, first_obs, latest_obs, pub_participation = self._build_timeline(members)

        suspected_groups = [
            {"group_key": key, "article_ids": ids, "article_count": len(ids)}
            for key, ids in sorted(syndicated_groups.items())
            if len(ids) > 1 or key.startswith("wire:")
        ]

        distinct_pubs = sorted(publishers_set)
        identifiable_origins = len(origin_buckets)

        explanation = (
            f"Grouped {len(component)} article(s) across {len(distinct_pubs)} named publisher(s); "
            f"estimated {identifiable_origins} distinct origin(s) after accounting for exact/probable syndication."
        )
        if unknown_publisher_count:
            explanation += (
                f" ({unknown_publisher_count} article(s) had missing/unknown publisher metadata.)"
            )

        return {
            "cluster_id": cluster_id,
            "canonical_title": primary.title,
            "summary": cluster_summary,
            "primary_article": primary,
            "members": members,
            "related_articles": [m for m in members if not m["is_primary"]],
            "publishers": distinct_pubs,
            "total_article_count": len(component),
            "total_coverage_count": len(component),
            "distinct_publisher_count": len(distinct_pubs),
            "identifiable_origin_count": identifiable_origins,
            "unknown_publisher_count": unknown_publisher_count,
            "suspected_syndicated_groups": suspected_groups,
            "first_observed_at": first_obs,
            "latest_observed_at": latest_obs,
            "timeline": timeline,
            "publisher_participation": pub_participation,
            "explanation": explanation,
        }

    def _build_timeline(
        self, members: Iterable[Dict[str, Any]]
    ) -> Tuple[List[Dict[str, Any]], Optional[str], Optional[str], List[Dict[str, Any]]]:
        sortable: List[Tuple[str, str, str, Dict[str, Any]]] = []
        for m in members:
            art = m["article"]
            sort_ts, ts_source, pub_ts = _article_sort_ts(art)
            sortable.append((sort_ts, ts_source, pub_ts, m))

        sortable.sort(key=lambda item: (item[0], _canonical_article_key(item[3]["article"])))

        real_timestamps = [
            sort_ts for sort_ts, ts_source, _, _ in sortable if ts_source != "unavailable"
        ]
        first_obs = real_timestamps[0] if real_timestamps else None
        latest_obs = real_timestamps[-1] if real_timestamps else None

        timeline: List[Dict[str, Any]] = []
        pub_stats: Dict[str, Dict[str, Any]] = {}

        total = len(sortable)
        for pos, (sort_ts, ts_source, pub_ts, m) in enumerate(sortable):
            art = m["article"]
            rel = m["relationship"]
            if pos == 0:
                evt_type = "first_observed"
            elif pos == total - 1 and total > 1:
                evt_type = "latest_observed"
            elif rel in (RELATIONSHIP_CONFIRMED_DUPLICATE, RELATIONSHIP_PROBABLE_SYNDICATION):
                evt_type = "syndication_or_duplicate_arrival"
            else:
                evt_type = "new_coverage_arrival"

            reported_ts = pub_ts or (sort_ts if ts_source == "ingested_at" else None)
            timeline.append(
                {
                    "timestamp": reported_ts,
                    "timestamp_source": ts_source,
                    "published_at": pub_ts or None,
                    "ingested_at": normalize_published_at(art.ingested_at) or None,
                    "event_type": evt_type,
                    "article_id": art.id,
                    "title": art.title,
                    "publisher": art.publisher,
                    "relationship_type": rel,
                    "similarity": m["similarity"],
                }
            )

            pub_name = str(art.publisher or "Unknown").strip() or "Unknown"
            entry = pub_stats.setdefault(
                pub_name,
                {
                    "publisher": pub_name,
                    "article_count": 0,
                    "first_seen": reported_ts,
                    "latest_seen": reported_ts,
                },
            )
            entry["article_count"] += 1
            if reported_ts:
                if not entry["first_seen"] or reported_ts < entry["first_seen"]:
                    entry["first_seen"] = reported_ts
                if not entry["latest_seen"] or reported_ts > entry["latest_seen"]:
                    entry["latest_seen"] = reported_ts

        pub_participation = sorted(
            pub_stats.values(),
            key=lambda p: (-p["article_count"], p["publisher"].lower()),
        )
        return timeline, first_obs, latest_obs, pub_participation
