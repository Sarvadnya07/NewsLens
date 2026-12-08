"""Advanced Investigation Dossier Engine & JSON/CSV/PDF Exporters."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Sequence

from src.intelligence.pdf_export import render_dossier_pdf
from src.intelligence.story_engine import (
    StoryIntelligenceEngine,
    extract_content_keywords,
    extract_wire_agency,
)
from src.intelligence.topic_engine import TopicIntelligenceEngine
from src.models import NormalizedArticle, normalize_published_at

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_csv_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    if text.startswith(_CSV_FORMULA_PREFIXES):
        return "'" + text
    return text


def build_investigation_id(source_type: str, source_id: str) -> str:
    """Produces a deterministic investigation identifier for an article, story, or topic."""
    prefix_map = {"article": "ART", "story": "STR", "topic": "TOP"}
    prefix = prefix_map.get(source_type, "INV")
    cleaned = "".join(ch for ch in source_id.upper() if ch.isalnum())[-10:] or "DEFAULT"
    return f"INV-{prefix}-{cleaned}"


def export_dossier_csv(dossier: Dict[str, Any]) -> str:
    """Serializes all key dossier sections into a single safe tabular CSV string."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "record_section",
            "timestamp",
            "identifier",
            "title_or_label",
            "publisher_or_source",
            "relationship_or_status",
            "score",
            "url",
            "details",
        ]
    )

    for ref in dossier.get("source_provenance", {}).get("article_references", []):
        writer.writerow(
            [
                _safe_csv_cell("article"),
                _safe_csv_cell(ref.get("published_at") or ref.get("ingested_at") or ""),
                _safe_csv_cell(ref.get("article_id")),
                _safe_csv_cell(ref.get("title")),
                _safe_csv_cell(ref.get("publisher")),
                _safe_csv_cell(ref.get("relationship_type")),
                _safe_csv_cell(ref.get("similarity")),
                _safe_csv_cell(ref.get("url")),
                _safe_csv_cell(
                    "deterministic_fact"
                    if ref.get("is_deterministic_fact")
                    else "similarity_inference"
                ),
            ]
        )

    for evt in dossier.get("chronological_timeline", []):
        writer.writerow(
            [
                _safe_csv_cell("timeline_event"),
                _safe_csv_cell(evt.get("timestamp") or ""),
                _safe_csv_cell(evt.get("article_id")),
                _safe_csv_cell(evt.get("title")),
                _safe_csv_cell(evt.get("publisher")),
                _safe_csv_cell(evt.get("event_type")),
                _safe_csv_cell(evt.get("similarity")),
                "",
                _safe_csv_cell(f"timestamp_source={evt.get('timestamp_source')}"),
            ]
        )

    for pub in dossier.get("publisher_analysis", {}).get("article_count_by_publisher", []):
        writer.writerow(
            [
                _safe_csv_cell("publisher_participation"),
                _safe_csv_cell(pub.get("first_seen") or ""),
                _safe_csv_cell(pub.get("publisher")),
                _safe_csv_cell(pub.get("publisher")),
                _safe_csv_cell(pub.get("publisher")),
                _safe_csv_cell(f"articles={pub.get('article_count')}"),
                _safe_csv_cell(pub.get("article_count")),
                "",
                _safe_csv_cell(f"latest_seen={pub.get('latest_seen') or ''}"),
            ]
        )

    for fc in dossier.get("evidence_and_fact_checks", {}).get("matches", []):
        writer.writerow(
            [
                _safe_csv_cell("evidence_fact_check"),
                _safe_csv_cell(fc.get("published_at") or ""),
                _safe_csv_cell(fc.get("claim_id") or ""),
                _safe_csv_cell(fc.get("claim")),
                _safe_csv_cell(fc.get("publisher")),
                _safe_csv_cell(fc.get("verdict")),
                _safe_csv_cell(fc.get("relevance_score")),
                _safe_csv_cell(fc.get("url")),
                _safe_csv_cell(fc.get("relevance_explanation") or ""),
            ]
        )

    for topic in dossier.get("topic_context", {}).get("related_topics", []):
        writer.writerow(
            [
                _safe_csv_cell("topic_relationship"),
                _safe_csv_cell(topic.get("latest_observed_at") or ""),
                _safe_csv_cell(topic.get("topic_id")),
                _safe_csv_cell(topic.get("name")),
                _safe_csv_cell(f"publishers={topic.get('distinct_publishers', 0)}"),
                _safe_csv_cell(topic.get("emerging_status") or "observed"),
                _safe_csv_cell(topic.get("total_articles")),
                "",
                _safe_csv_cell(", ".join(topic.get("keywords", [])[:6])),
            ]
        )

    return output.getvalue()


def export_dossier_pdf(dossier: Dict[str, Any]) -> bytes:
    """Renders structured dossier to PDF bytes."""
    return render_dossier_pdf(dossier)


class DossierEngine:
    """Compiles traceable 8-section investigation dossiers from articles, stories, or topics."""

    def __init__(
        self,
        story_engine: Optional[StoryIntelligenceEngine] = None,
        topic_engine: Optional[TopicIntelligenceEngine] = None,
    ):
        self.story_engine = story_engine or StoryIntelligenceEngine()
        self.topic_engine = topic_engine or TopicIntelligenceEngine()

    def build_dossier(
        self,
        *,
        source_type: str,
        source_id: str,
        subject_articles: Sequence[NormalizedArticle],
        story_cluster: Optional[Dict[str, Any]],
        topic_profile: Optional[Dict[str, Any]],
        related_topics: Sequence[Dict[str, Any]],
        fact_checks: Sequence[Dict[str, Any]],
        fact_check_state: str,
        ml_screening: Dict[str, Any],
        datastore_article_count: int,
    ) -> Dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        inv_id = build_investigation_id(source_type, source_id)

        primary_art = (
            story_cluster.get("primary_article")
            if story_cluster
            else (subject_articles[0] if subject_articles else None)
        )

        title = (
            topic_profile["name"]
            if source_type == "topic" and topic_profile
            else (
                story_cluster["canonical_title"]
                if story_cluster
                else (primary_art.title if primary_art else f"Investigation {source_id}")
            )
        )

        # Normalize members from story_cluster or fallback articles
        members: list[Dict[str, Any]] = (
            list(story_cluster.get("members", []))
            if story_cluster
            else [
                {
                    "article": a,
                    "is_primary": idx == 0,
                    "similarity": 1.0 if idx == 0 else 0.5,
                    "relationship": "topic_member" if source_type == "topic" else "primary",
                    "relationship_confidence": 1.0 if idx == 0 else 0.5,
                    "is_deterministic_fact": idx == 0,
                    "evidence": ["Direct member of investigation scope"],
                    "wire_agency": extract_wire_agency(a),
                }
                for idx, a in enumerate(subject_articles)
            ]
        )

        pub_participation = (
            story_cluster.get("publisher_participation", []) if story_cluster else []
        )
        if not pub_participation and members:
            pub_map: Dict[str, Dict[str, Any]] = {}
            for m in members:
                a = m["article"]
                pname = str(a.publisher or "Unknown").strip() or "Unknown"
                ts = normalize_published_at(a.published_at) or normalize_published_at(a.ingested_at)
                row = pub_map.setdefault(
                    pname,
                    {
                        "publisher": pname,
                        "article_count": 0,
                        "first_seen": ts or None,
                        "latest_seen": ts or None,
                    },
                )
                row["article_count"] += 1
                if ts:
                    if not row["first_seen"] or ts < row["first_seen"]:
                        row["first_seen"] = ts
                    if not row["latest_seen"] or ts > row["latest_seen"]:
                        row["latest_seen"] = ts
            pub_participation = sorted(
                pub_map.values(), key=lambda r: (-r["article_count"], r["publisher"].lower())
            )

        timeline = story_cluster.get("timeline", []) if story_cluster else []
        if not timeline and members:
            timeline = [
                {
                    "timestamp": normalize_published_at(m["article"].published_at)
                    or normalize_published_at(m["article"].ingested_at)
                    or None,
                    "timestamp_source": "published_at"
                    if normalize_published_at(m["article"].published_at)
                    else (
                        "ingested_at"
                        if normalize_published_at(m["article"].ingested_at)
                        else "unavailable"
                    ),
                    "event_type": "observed_article",
                    "article_id": m["article"].id,
                    "title": m["article"].title,
                    "publisher": m["article"].publisher,
                    "relationship_type": m["relationship"],
                    "similarity": m["similarity"],
                }
                for m in members
            ]

        article_refs = [
            {
                "article_id": m["article"].id,
                "title": m["article"].title,
                "url": m["article"].url,
                "publisher": m["article"].publisher,
                "published_at": normalize_published_at(m["article"].published_at) or None,
                "ingested_at": normalize_published_at(m["article"].ingested_at) or None,
                "source_type": m["article"].source_type,
                "similarity": m["similarity"],
                "relationship_type": m["relationship"],
                "relationship_confidence": m["relationship_confidence"],
                "is_deterministic_fact": m["is_deterministic_fact"],
                "wire_agency": m.get("wire_agency"),
                "evidence": m.get("evidence", []),
            }
            for m in members
        ]

        distinct_pubs = sorted(
            {
                r["publisher"]
                for r in article_refs
                if r["publisher"] and str(r["publisher"]).lower() != "unknown"
            }
        )
        unknown_rels = [
            r["article_id"]
            for r in article_refs
            if r["relationship_type"] == "unknown_relationship"
            or not r["publisher"]
            or str(r["publisher"]).lower() == "unknown"
        ]

        fc_matches = [
            {
                "claim_id": fc.get("id") or fc.get("claim_id") or "",
                "claim": fc.get("claim", ""),
                "publisher": fc.get("publisher", "Fact-Check Archive"),
                "verdict": fc.get("verdict", "Unknown"),
                "url": fc.get("url", ""),
                "published_at": fc.get("published_at") or None,
                "relevance_score": round(float(fc.get("score", 0.0)), 4),
                "relevance_explanation": (
                    "Matched via BM25Plus lexical retrieval against curated historical fact-checks."
                ),
            }
            for fc in fact_checks
        ]

        kw_list = (
            topic_profile.get("keywords", [])
            if topic_profile
            else extract_content_keywords(title)[:10]
        )

        limitations = [
            "Automated similarity and syndication groupings are lexical inferences unless backed by exact URL or headline matches.",
            "Publisher diversity does not constitute independent corroboration when wire syndication is possible.",
            "Historical fact-check matches come from curated reference records and do not verify newly published claims.",
            "On ephemeral deployments (Render Free), investigation records reset on container restart unless persisted externally.",
        ]
        if any(r["published_at"] is None for r in article_refs):
            limitations.append(
                "Some articles lacked valid publication timestamps; collection timestamps were used without fabrication."
            )
        if not fc_matches:
            limitations.append("No historical fact-check matches met the retrieval threshold.")

        overview_text = (
            f"Traceable investigation originating from {source_type} '{source_id}' covering "
            f"{len(article_refs)} observed article(s) across {len(distinct_pubs)} named publisher(s). "
            f"Fact-check retrieval status: {fact_check_state}."
        )

        return {
            "schema_version": "2.0",
            "investigation_id": inv_id,
            "source_type": source_type,
            "source_id": source_id,
            "created_at": now_iso,
            "generated_at": now_iso,
            "executive_overview": {
                "investigation_id": inv_id,
                "title": title,
                "source_type": source_type,
                "source_id": source_id,
                "central_subject": title,
                "topic_associations": [t.get("name") for t in related_topics[:6]],
                "concise_overview": overview_text,
                "created_at": now_iso,
                "generated_at": now_iso,
            },
            "story_context": {
                "cluster_id": story_cluster["cluster_id"] if story_cluster else None,
                "canonical_title": story_cluster["canonical_title"] if story_cluster else title,
                "story_description": story_cluster.get("summary", "") if story_cluster else "",
                "first_observed_at": story_cluster.get("first_observed_at")
                if story_cluster
                else None,
                "latest_observed_at": story_cluster.get("latest_observed_at")
                if story_cluster
                else None,
                "total_articles": len(article_refs),
                "distinct_publishers": len(distinct_pubs),
                "identifiable_origin_count": (
                    story_cluster.get("identifiable_origin_count", len(distinct_pubs))
                    if story_cluster
                    else len(distinct_pubs)
                ),
                "related_articles": article_refs,
            },
            "chronological_timeline": timeline,
            "publisher_analysis": {
                "publishers": distinct_pubs,
                "article_count_by_publisher": pub_participation,
                "probable_syndicated_groups": (
                    story_cluster.get("suspected_syndicated_groups", []) if story_cluster else []
                ),
                "identifiable_independent_origins": (
                    story_cluster.get("identifiable_origin_count", len(distinct_pubs))
                    if story_cluster
                    else len(distinct_pubs)
                ),
                "unknown_source_relationships": unknown_rels,
                "independence_note": (
                    "Publisher count is not equivalent to independent editorial corroboration; "
                    "wire attribution and high-similarity duplicates are isolated separately."
                ),
            },
            "evidence_and_fact_checks": {
                "fact_check_state": fact_check_state,
                "matches": fc_matches,
                "limitations": [
                    "Historical fact-check retrieval reflects curated archive records only."
                ],
            },
            "source_provenance": {
                "article_references": article_refs,
                "datastore_articles_count": datastore_article_count,
                "database_engine": "SQLite WAL Mode",
            },
            "topic_context": {
                "primary_topic": topic_profile,
                "associated_keywords": kw_list,
                "related_topics": [
                    {
                        "topic_id": t.get("topic_id"),
                        "name": t.get("name"),
                        "total_articles": t.get("total_articles", 0),
                        "distinct_publishers": t.get("distinct_publishers", 0),
                        "emerging_status": t.get("emerging_status"),
                        "latest_observed_at": t.get("latest_observed_at"),
                        "keywords": t.get("keywords", [])[:8],
                    }
                    for t in related_topics
                ],
            },
            "ml_screening": ml_screening,
            "methodology_and_limitations": {
                "story_grouping": "Connected components over multi-signal TF-IDF title/summary + keyword overlap.",
                "syndication_inference": "Wire-service regex attribution + lexical similarity thresholds.",
                "evidence_retrieval": "BM25Plus lexical search over curated fact-check claims.",
                "topic_activity": "Deduplicated story-level daily counts with baseline comparison.",
                "limitations": limitations,
            },
        }
