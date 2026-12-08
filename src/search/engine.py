"""Article Search Engine powered by SQLite FTS5 with BM25 ranking and safe snippets."""

from __future__ import annotations

import html
import json
import logging
import math
import sqlite3
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from src.search.query_parser import parse_search_query
from src.storage.database import DatabaseManager

logger = logging.getLogger(__name__)

# Markers used to isolate FTS5 snippets before HTML escaping
_SNIP_START = "[[_MARK_START_]]"
_SNIP_END = "[[_MARK_END_]]"


@dataclass
class SearchResultItem:
    """Represents a search result article enriched with search relevance metadata."""

    id: str
    title: str
    url: str
    publisher: str
    published_at: str
    ingested_at: str
    source_type: str
    summary: str
    language: str = "en"
    country: Optional[str] = "IN"
    query: Optional[str] = ""
    image_url: Optional[str] = None
    relevance_score: float = 0.0
    matching_snippet: Optional[str] = None
    matching_fields: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _safe_format_snippet(raw_snip: Optional[str]) -> Optional[str]:
    """HTML-escapes snippet text and replaces custom markers with safe <mark> tags.

    Guarantees XSS safety: untrusted article text is strictly escaped.
    """
    if not raw_snip:
        return None
    escaped = html.escape(raw_snip)
    safe = escaped.replace(
        _SNIP_START, '<mark class="bg-amber-500/20 text-amber-200 px-0.5 rounded">'
    )
    safe = safe.replace(_SNIP_END, "</mark>")
    return safe


class ArticleSearchEngine:
    """Orchestrates FTS5 full-text queries and structured metadata filtering."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def search_articles(
        self,
        query: Optional[str] = None,
        source_type: Optional[str] = None,
        publisher: Optional[str] = None,
        since_iso: Optional[str] = None,
        language: Optional[str] = None,
        discovery_profile: Optional[str] = None,
        sort_order: str = "Relevance",
        limit: int = 20,
        offset: int = 0,
        enable_snippets: bool = True,
        search_mode: str = "fts",
    ) -> Dict[str, Any]:
        """Executes full-text or standard article search with pagination and filtering.

        Sort order options:
        - "Relevance": FTS5 BM25 rank ascending (most negative first), secondary recency.
        - "Recency": Effective publication timestamp descending.
        - "Oldest" / "Chronological": Effective publication timestamp ascending.
        """
        limit = max(int(limit), 1)
        offset = max(int(offset), 0)
        clean_source = source_type.strip().lower() if source_type and source_type.strip() else None
        if clean_source in ("all", "none"):
            clean_source = None
        clean_publisher = publisher.strip() if publisher and publisher.strip() else None
        clean_profile = (
            discovery_profile.strip().lower()
            if discovery_profile and discovery_profile.strip()
            else None
        )
        clean_lang = language.strip().lower() if language and language.strip() else None

        # Parse query with safety guarantees
        parsed = parse_search_query(query)

        # Fallback to standard DB query when no search term is provided or FTS is explicitly disabled
        if parsed.is_empty or not parsed.fts_expression or search_mode == "like":
            return self._execute_relational_search(
                raw_query=parsed.clean_query if not parsed.is_empty else None,
                source_type=clean_source,
                publisher=clean_publisher,
                since_iso=since_iso,
                language=clean_lang,
                discovery_profile=clean_profile,
                sort_order=sort_order,
                limit=limit,
                offset=offset,
            )

        # Execute FTS5 search with automatic fallback to relational search on failure
        try:
            return self._execute_fts_search(
                fts_query=parsed.fts_expression,
                raw_query=query or "",
                source_type=clean_source,
                publisher=clean_publisher,
                since_iso=since_iso,
                language=clean_lang,
                discovery_profile=clean_profile,
                sort_order=sort_order,
                limit=limit,
                offset=offset,
                enable_snippets=enable_snippets,
            )
        except (sqlite3.OperationalError, sqlite3.DatabaseError) as exc:
            logger.warning("FTS5 search failed (%s); falling back to relational SQL search", exc)
            fallback_res = self._execute_relational_search(
                raw_query=parsed.clean_query,
                source_type=clean_source,
                publisher=clean_publisher,
                since_iso=since_iso,
                language=clean_lang,
                discovery_profile=clean_profile,
                sort_order=sort_order,
                limit=limit,
                offset=offset,
            )
            fallback_res["search_degraded"] = True
            fallback_res["search_mode"] = "relational_fallback"
            return fallback_res

    def _execute_relational_search(
        self,
        raw_query: Optional[str],
        source_type: Optional[str],
        publisher: Optional[str],
        since_iso: Optional[str],
        language: Optional[str],
        discovery_profile: Optional[str],
        sort_order: str,
        limit: int,
        offset: int,
    ) -> Dict[str, Any]:
        """Executes fallback relational SQL search using LIKE wildcard matching."""
        fallback_order = "ingested_at"
        ascending = "Chronological" in sort_order or "Oldest" in sort_order
        raw_articles = self.db.get_articles(
            query=raw_query,
            source_type=source_type,
            publisher=publisher,
            since_iso=since_iso,
            limit=limit,
            offset=offset,
            order_by=fallback_order,
            ascending=ascending,
            discovery_profile=discovery_profile,
        )
        total = self.db.count_matching_articles(
            query=raw_query,
            source_type=source_type,
            publisher=publisher,
            since_iso=since_iso,
            discovery_profile=discovery_profile,
        )

        items = []
        for a in raw_articles:
            img_url = (a.raw_metadata or {}).get("image_url") or (a.raw_metadata or {}).get("image")
            items.append(
                SearchResultItem(
                    id=a.id,
                    title=a.title,
                    url=a.url,
                    publisher=a.publisher,
                    published_at=a.published_at,
                    ingested_at=a.ingested_at,
                    source_type=a.source_type,
                    summary=a.summary or "",
                    language=a.language or "en",
                    country=a.country,
                    query=a.query or "",
                    image_url=img_url,
                    relevance_score=0.0,
                )
            )

        total_pages = math.ceil(total / limit) if total > 0 else 0
        return {
            "items": items,
            "total_matching": total,
            "page": (offset // limit) + 1,
            "page_size": limit,
            "total_pages": total_pages,
            "search_mode": "standard",
            "applied_filters": {
                "query": raw_query,
                "source_type": source_type,
                "publisher": publisher,
                "since_iso": since_iso,
                "sort_order": sort_order,
                "discovery_profile": discovery_profile,
                "language": language,
            },
        }

    def _execute_fts_search(
        self,
        fts_query: str,
        raw_query: str,
        source_type: Optional[str],
        publisher: Optional[str],
        since_iso: Optional[str],
        language: Optional[str],
        discovery_profile: Optional[str],
        sort_order: str,
        limit: int,
        offset: int,
        enable_snippets: bool,
    ) -> Dict[str, Any]:
        """Runs the parameterized FTS5 query with join back to articles table."""
        where_clauses = ["articles_fts MATCH ?"]
        params: List[Any] = [fts_query]

        if source_type:
            where_clauses.append("a.source_type = ?")
            params.append(source_type)

        if publisher:
            where_clauses.append("a.publisher = ?")
            params.append(publisher)

        if language:
            where_clauses.append("a.language = ?")
            params.append(language)

        if since_iso:
            where_clauses.append("COALESCE(NULLIF(a.published_at, ''), a.ingested_at) >= ?")
            params.append(since_iso)

        if discovery_profile:
            where_clauses.append(
                "a.id IN (SELECT article_id FROM article_discoveries WHERE discovery_profile = ?)"
            )
            params.append(discovery_profile)

        where_sql = " AND ".join(where_clauses)

        # Ordering
        if sort_order == "Recency":
            order_sql = (
                "ORDER BY COALESCE(NULLIF(a.published_at, ''), a.ingested_at) DESC, a.id ASC"
            )
        elif sort_order in ("Oldest", "Chronological"):
            order_sql = "ORDER BY COALESCE(NULLIF(a.published_at, ''), a.ingested_at) ASC, a.id ASC"
        else:
            # BM25 relevance sorting: lower/more negative is more relevant
            order_sql = "ORDER BY fts_rank ASC, COALESCE(NULLIF(a.published_at, ''), a.ingested_at) DESC, a.id ASC"

        # All interpolated clauses (where_sql, order_sql) are static parameterized predicates;
        # snippet markers are internal module constants.
        select_sql = f"""
            SELECT
                a.id,
                a.title,
                a.url,
                a.publisher,
                a.published_at,
                a.ingested_at,
                a.source_type,
                a.summary,
                a.language,
                a.country,
                a.query,
                a.raw_metadata,
                bm25(articles_fts, 5.0, 2.0, 1.0) AS fts_rank,
                snippet(articles_fts, 1, '{_SNIP_START}', '{_SNIP_END}', '...', 25) AS title_snip,
                snippet(articles_fts, 2, '{_SNIP_START}', '{_SNIP_END}', '...', 35) AS sum_snip,
                snippet(articles_fts, 3, '{_SNIP_START}', '{_SNIP_END}', '...', 15) AS pub_snip
            FROM articles_fts
            JOIN articles a ON a.id = articles_fts.id
            WHERE {where_sql}
            {order_sql}
            LIMIT ? OFFSET ?
        """  # nosec B608

        count_sql = f"""
            SELECT COUNT(*)
            FROM articles_fts
            JOIN articles a ON a.id = articles_fts.id
            WHERE {where_sql}
        """  # nosec B608

        with self.db._connect() as conn:
            cursor = conn.cursor()
            # Execute count
            cursor.execute(count_sql, params)
            count_row = cursor.fetchone()
            total_items = int(count_row[0]) if count_row else 0

            # Execute search
            search_params = list(params) + [limit, offset]
            cursor.execute(select_sql, search_params)
            rows = cursor.fetchall()

            items: List[SearchResultItem] = []
            for r in rows:
                raw_meta = {}
                if r["raw_metadata"]:
                    try:
                        raw_meta = json.loads(r["raw_metadata"])
                    except Exception:
                        raw_meta = {}

                img_url = raw_meta.get("image_url") or raw_meta.get("image")
                raw_rank = float(r["fts_rank"])
                # Invert negative BM25 score for human-facing positive relevance scale: -(-rank)
                normalized_score = round(max(0.0, -raw_rank * 1000.0), 3)

                # Determine matching fields & snippet
                matching_fields = []
                best_snippet = None

                title_snip = r["title_snip"]
                sum_snip = r["sum_snip"]
                pub_snip = r["pub_snip"]

                if title_snip and _SNIP_START in title_snip:
                    matching_fields.append("title")
                if sum_snip and _SNIP_START in sum_snip:
                    matching_fields.append("summary")
                    best_snippet = _safe_format_snippet(sum_snip)
                if pub_snip and _SNIP_START in pub_snip:
                    matching_fields.append("publisher")

                if not best_snippet and title_snip and _SNIP_START in title_snip:
                    best_snippet = _safe_format_snippet(title_snip)

                items.append(
                    SearchResultItem(
                        id=r["id"],
                        title=r["title"],
                        url=r["url"],
                        publisher=r["publisher"],
                        published_at=r["published_at"] or "",
                        ingested_at=r["ingested_at"],
                        source_type=r["source_type"],
                        summary=r["summary"] or "",
                        language=r["language"] or "en",
                        country=r["country"],
                        query=r["query"] or "",
                        image_url=img_url,
                        relevance_score=normalized_score,
                        matching_snippet=best_snippet,
                        matching_fields=matching_fields,
                    )
                )

        total_pages = math.ceil(total_items / limit) if total_items > 0 else 0
        return {
            "items": items,
            "total_matching": total_items,
            "page": (offset // limit) + 1,
            "page_size": limit,
            "total_pages": total_pages,
            "search_mode": "fts",
            "applied_filters": {
                "query": raw_query,
                "fts_expression": fts_query,
                "source_type": source_type,
                "publisher": publisher,
                "since_iso": since_iso,
                "sort_order": sort_order,
                "discovery_profile": discovery_profile,
                "language": language,
            },
        }
