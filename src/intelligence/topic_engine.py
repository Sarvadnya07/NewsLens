"""Topic & Narrative Intelligence Engine for NewsLens India.

Builds on Story Intelligence Engine V2 so duplicate/syndicated articles do not
artificially inflate topic trends or coverage spikes.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.intelligence.story_engine import (
    extract_content_keywords,
    normalize_article_text,
)
from src.models import NormalizedArticle, normalize_published_at

_KNOWN_INSTITUTIONS = frozenset(
    {
        "RBI",
        "SEBI",
        "ISRO",
        "ECI",
        "NDRF",
        "IMD",
        "CBI",
        "Supreme Court",
        "Parliament",
        "NITI Aayog",
        "CAG",
        "TRAI",
        "UIDAI",
        "DRDO",
        "AIIMS",
        "UPI",
    }
)

_PROPER_PHRASE_RE = re.compile(r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,}){1,2})\b")
_ACRONYM_RE = re.compile(r"\b([A-Z]{2,6})\b")
_GENERIC_ACRONYMS = frozenset({"HTTP", "HTTPS", "HTML", "JSON", "RSS", "API", "PDF", "CSV", "LIVE"})


def _slugify_topic(text: str) -> str:
    norm = normalize_article_text(text)
    tokens = [t.rstrip("s") if len(t) > 4 and t.endswith("s") else t for t in norm.split()]
    return "-".join(t for t in tokens if t)[:80]


def extract_entities_lightweight(text: Optional[str]) -> List[str]:
    """Extracts lightweight institutional acronyms and capitalized multi-word phrases."""
    raw = str(text or "")
    if not raw.strip():
        return []
    found: set[str] = set()
    for inst in _KNOWN_INSTITUTIONS:
        if re.search(rf"\b{re.escape(inst)}\b", raw):
            found.add(inst)
    for match in _PROPER_PHRASE_RE.findall(raw):
        if len(match) >= 5:
            found.add(match)
    for acr in _ACRONYM_RE.findall(raw):
        if acr not in _GENERIC_ACRONYMS and acr not in {"THE", "AND", "FOR", "NEW", "LIVE"}:
            found.add(acr)
    return sorted(found)[:10]


def _article_date_key(article: NormalizedArticle) -> Optional[str]:
    ts = normalize_published_at(article.published_at) or normalize_published_at(article.ingested_at)
    if not ts:
        return None
    return ts[:10]


class TopicIntelligenceEngine:
    """Extracts normalized topics, timelines, explainable spikes, and emerging candidates."""

    def extract_and_analyze(
        self,
        articles: Sequence[NormalizedArticle],
        story_clusters: Optional[Sequence[Dict[str, Any]]] = None,
        *,
        recent_days: int = 2,
        baseline_days: int = 7,
    ) -> Dict[str, Any]:
        if not articles:
            return {
                "topics": [],
                "spikes": [],
                "emerging_candidates": [],
                "methodology": (
                    "Empty dataset: no articles available for topic extraction or spike detection."
                ),
            }

        article_to_cluster: Dict[str, str] = {}
        for cluster in story_clusters or []:
            cid = cluster["cluster_id"]
            for member in cluster.get("members", []):
                art = member.get("article")
                if art and getattr(art, "id", None):
                    article_to_cluster[art.id] = cid

        # Extract candidate topic terms per article (query seed or top content keywords/entities)
        article_terms: Dict[str, List[str]] = {}
        term_doc_freq: Counter[str] = Counter()

        for art in articles:
            combined = f"{art.title or ''} {art.summary or ''}"
            keywords = extract_content_keywords(combined)
            entities = extract_entities_lightweight(combined)
            seed_query = normalize_article_text(art.query) if art.query else ""

            candidate_terms: List[str] = []
            if (
                seed_query
                and len(seed_query) >= 3
                and seed_query not in {"india", "news", "default"}
            ):
                candidate_terms.append(seed_query)
            for ent in entities:
                ent_norm = normalize_article_text(ent)
                if ent_norm and ent_norm not in candidate_terms:
                    candidate_terms.append(ent_norm)
            for kw in keywords[:6]:
                if kw not in candidate_terms:
                    candidate_terms.append(kw)

            article_terms[art.id] = candidate_terms[:6]
            for term in set(article_terms[art.id]):
                term_doc_freq[term] += 1

        # Select salient topic seeds (appears in >= 2 articles when dataset >= 4, else >= 1)
        min_df = 2 if len(articles) >= 4 else 1
        salient_terms = [
            term
            for term, count in term_doc_freq.most_common(60)
            if count >= min_df and len(term) >= 2
        ]
        if not salient_terms and term_doc_freq:
            salient_terms = [term for term, _ in term_doc_freq.most_common(15)]

        # Group & merge duplicate/near-identical topic slugs
        slug_groups: Dict[str, Dict[str, Any]] = {}
        for term in salient_terms:
            slug = _slugify_topic(term)
            if not slug:
                continue
            if slug not in slug_groups:
                display_name = term.upper() if term.upper() in _KNOWN_INSTITUTIONS else term.title()
                slug_groups[slug] = {
                    "name": display_name,
                    "slug": slug,
                    "terms": {term},
                }
            else:
                slug_groups[slug]["terms"].add(term)

        # Map articles to topics
        articles_by_id = {a.id: a for a in articles}
        topic_records: List[Dict[str, Any]] = []
        topic_article_sets: Dict[str, set[str]] = {}

        for slug, info in slug_groups.items():
            terms = info["terms"]
            matched_articles: List[Tuple[NormalizedArticle, List[str], float]] = []
            for art in articles:
                art_t = set(article_terms.get(art.id, []))
                overlap = sorted(art_t & terms)
                if overlap:
                    score = round(min(1.0, len(overlap) / max(1, len(art_t)) + 0.35), 3)
                    matched_articles.append((art, overlap, score))

            if not matched_articles:
                continue

            topic_id = f"top_{hashlib.sha256(slug.encode('utf-8')).hexdigest()[:12]}"
            art_ids = sorted(a.id for a, _, _ in matched_articles)
            topic_article_sets[topic_id] = set(art_ids)

            cluster_ids = sorted(
                {article_to_cluster[aid] for aid in art_ids if aid in article_to_cluster}
            )
            publishers = sorted(
                {
                    str(a.publisher).strip()
                    for a, _, _ in matched_articles
                    if str(a.publisher or "").strip()
                    and str(a.publisher).strip().lower() != "unknown"
                }
            )

            all_keywords: Counter[str] = Counter()
            all_entities: set[str] = set()
            timestamps: List[str] = []

            for art, _, _ in matched_articles:
                for kw in extract_content_keywords(f"{art.title} {art.summary or ''}"):
                    all_keywords[kw] += 1
                for ent in extract_entities_lightweight(f"{art.title} {art.summary or ''}"):
                    all_entities.add(ent)
                ts = normalize_published_at(art.published_at) or normalize_published_at(
                    art.ingested_at
                )
                if ts:
                    timestamps.append(ts)

            timestamps.sort()
            activity = self._build_activity_and_spike(
                matched_articles=[a for a, _, _ in matched_articles],
                article_to_cluster=article_to_cluster,
                recent_days=recent_days,
                baseline_days=baseline_days,
            )

            topic_records.append(
                {
                    "topic_id": topic_id,
                    "name": info["name"],
                    "normalized_slug": slug,
                    "keywords": [kw for kw, _ in all_keywords.most_common(12)],
                    "entities": sorted(all_entities)[:12],
                    "article_ids": art_ids,
                    "article_links": [
                        {
                            "article_id": a.id,
                            "relevance_score": sc,
                            "matched_terms": ov,
                        }
                        for a, ov, sc in matched_articles
                    ],
                    "story_cluster_ids": cluster_ids,
                    "publishers": publishers,
                    "total_articles": len(art_ids),
                    "unique_story_count": len(cluster_ids) if cluster_ids else len(art_ids),
                    "distinct_publishers": len(publishers),
                    "first_observed_at": timestamps[0] if timestamps else None,
                    "latest_observed_at": timestamps[-1] if timestamps else None,
                    "activity_timeline": activity["timeline"],
                    "publisher_timeline": activity["publisher_timeline"],
                    "spike_analysis": activity["spike"],
                    "emerging_status": activity["emerging_status"],
                    "related_topics": [],
                    "_articles_ref": [
                        articles_by_id[aid] for aid in art_ids if aid in articles_by_id
                    ],
                }
            )

        # Compute related topics by shared articles/clusters
        for rec in topic_records:
            tid = rec["topic_id"]
            base_set = topic_article_sets[tid]
            related: List[Dict[str, Any]] = []
            for other in topic_records:
                oid = other["topic_id"]
                if oid == tid:
                    continue
                shared = len(base_set & topic_article_sets[oid])
                if shared > 0:
                    union = len(base_set | topic_article_sets[oid])
                    related.append(
                        {
                            "topic_id": oid,
                            "name": other["name"],
                            "shared_articles": shared,
                            "jaccard_similarity": round(shared / union, 3) if union else 0.0,
                        }
                    )
            related.sort(key=lambda r: (-r["shared_articles"], r["name"].lower()))
            rec["related_topics"] = related[:6]
            rec.pop("_articles_ref", None)

        topic_records.sort(
            key=lambda t: (
                -t["unique_story_count"],
                -t["total_articles"],
                t["name"].lower(),
            )
        )

        spikes = [
            {
                "topic_id": t["topic_id"],
                "topic_name": t["name"],
                **t["spike_analysis"],
            }
            for t in topic_records
            if t["spike_analysis"]["is_spike"]
        ]
        spikes.sort(key=lambda s: (-s["spike_ratio"], -s["current_unique_stories"]))

        emerging = [
            {
                "topic_id": t["topic_id"],
                "topic_name": t["name"],
                "status": t["emerging_status"],
                "total_articles": t["total_articles"],
                "unique_story_count": t["unique_story_count"],
                "distinct_publishers": t["distinct_publishers"],
                "spike_analysis": t["spike_analysis"],
            }
            for t in topic_records
            if t["emerging_status"] in ("newly_appearing", "increasing_coverage")
        ]

        return {
            "topics": topic_records,
            "spikes": spikes,
            "emerging_candidates": emerging,
            "methodology": (
                "Deterministic keyword + lightweight institutional entity extraction grouped into "
                "normalized topic profiles. Coverage spikes are computed on deduplicated story "
                "counts per UTC day to avoid duplicate-article inflation."
            ),
        }

    def _build_activity_and_spike(
        self,
        matched_articles: Sequence[NormalizedArticle],
        article_to_cluster: Dict[str, str],
        recent_days: int,
        baseline_days: int,
    ) -> Dict[str, Any]:
        by_day_articles: Dict[str, List[NormalizedArticle]] = defaultdict(list)
        undated_count = 0

        for art in matched_articles:
            dk = _article_date_key(art)
            if dk:
                by_day_articles[dk].append(art)
            else:
                undated_count += 1

        sorted_days = sorted(by_day_articles.keys())
        timeline: List[Dict[str, Any]] = []
        publisher_timeline: List[Dict[str, Any]] = []

        for day in sorted_days:
            day_arts = by_day_articles[day]
            unique_stories = {article_to_cluster.get(a.id, a.id) for a in day_arts}
            pubs = sorted(
                {
                    str(a.publisher).strip()
                    for a in day_arts
                    if str(a.publisher or "").strip()
                    and str(a.publisher).strip().lower() != "unknown"
                }
            )
            timeline.append(
                {
                    "date": day,
                    "raw_article_count": len(day_arts),
                    "unique_story_count": len(unique_stories),
                    "distinct_publishers": len(pubs),
                }
            )
            publisher_timeline.append({"date": day, "publishers": pubs})

        if len(sorted_days) < 2:
            limitations = [
                "Insufficient historical days (< 2 dated buckets) for baseline comparison."
            ]
            if undated_count:
                limitations.append(f"{undated_count} article(s) lacked valid timestamps.")
            return {
                "timeline": timeline,
                "publisher_timeline": publisher_timeline,
                "emerging_status": "insufficient_data",
                "spike": {
                    "is_spike": False,
                    "comparison_period": f"recent_{recent_days}d_vs_baseline_{baseline_days}d",
                    "current_raw_articles": sum(t["raw_article_count"] for t in timeline),
                    "current_unique_stories": sum(t["unique_story_count"] for t in timeline),
                    "baseline_mean_stories": 0.0,
                    "spike_ratio": 1.0,
                    "z_score": 0.0,
                    "explanation": "Insufficient historical data to evaluate coverage spike.",
                    "limitations": limitations,
                },
            }

        recent_slice = timeline[-recent_days:]
        baseline_slice = timeline[:-recent_days][-baseline_days:]

        curr_stories = sum(t["unique_story_count"] for t in recent_slice)
        curr_raw = sum(t["raw_article_count"] for t in recent_slice)
        curr_avg_stories = curr_stories / max(1, len(recent_slice))

        if not baseline_slice:
            # All observations fall in the most recent window
            is_new = curr_stories >= 2
            return {
                "timeline": timeline,
                "publisher_timeline": publisher_timeline,
                "emerging_status": "newly_appearing" if is_new else "insufficient_data",
                "spike": {
                    "is_spike": False,
                    "comparison_period": f"recent_{len(recent_slice)}d_no_prior_baseline",
                    "current_raw_articles": curr_raw,
                    "current_unique_stories": curr_stories,
                    "baseline_mean_stories": 0.0,
                    "spike_ratio": round(float(curr_stories), 2),
                    "z_score": 0.0,
                    "explanation": (
                        f"Newly appearing topic with {curr_stories} unique story(ies) "
                        f"({curr_raw} total article(s)) in the recent window; no prior baseline."
                    ),
                    "limitations": ["No prior baseline days available for statistical spike test."],
                },
            }

        base_vals = [float(t["unique_story_count"]) for t in baseline_slice]
        base_mean = sum(base_vals) / len(base_vals)
        variance = sum((v - base_mean) ** 2 for v in base_vals) / len(base_vals)
        base_std = math.sqrt(variance)

        ratio = round(curr_avg_stories / max(0.5, base_mean), 2)
        z_score = round((curr_avg_stories - base_mean) / base_std, 2) if base_std > 0 else 0.0

        # Spike requires genuine story growth (not duplicate-only ingestion)
        is_spike = (
            curr_stories >= 2
            and ratio >= 1.75
            and (base_std == 0 or z_score >= 1.25 or curr_avg_stories >= base_mean + 1.5)
        )

        if ratio >= 1.5 and curr_stories >= 2:
            status = "increasing_coverage"
        elif base_mean >= 1.0 and ratio < 0.7:
            status = "declining"
        else:
            status = "established"

        spike_limitations: List[str] = []
        if len(baseline_slice) < 3:
            spike_limitations.append(
                f"Sparse baseline: only {len(baseline_slice)} historical day(s) observed."
            )
        if curr_raw > curr_stories:
            spike_limitations.append(
                f"Excluded {curr_raw - curr_stories} duplicate/syndicated article(s) from story-level spike count."
            )
        if undated_count:
            spike_limitations.append(f"Excluded {undated_count} article(s) missing timestamps.")

        explanation = (
            f"Recent {len(recent_slice)}-day average of {round(curr_avg_stories, 2)} unique story(ies)/day "
            f"({curr_stories} unique stories, {curr_raw} raw articles) vs {len(baseline_slice)}-day "
            f"baseline mean of {round(base_mean, 2)} stories/day (ratio={ratio}x, z={z_score})."
        )

        return {
            "timeline": timeline,
            "publisher_timeline": publisher_timeline,
            "emerging_status": status,
            "spike": {
                "is_spike": is_spike,
                "comparison_period": f"recent_{len(recent_slice)}d_vs_baseline_{len(baseline_slice)}d",
                "current_raw_articles": curr_raw,
                "current_unique_stories": curr_stories,
                "baseline_mean_stories": round(base_mean, 2),
                "spike_ratio": ratio,
                "z_score": z_score,
                "explanation": explanation,
                "limitations": spike_limitations,
            },
        }
