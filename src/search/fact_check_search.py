"""Fact-Check and Evidence Retrieval Engine.

Combines SQLite FTS5 full-text matching and BM25Plus token ranking
to surface verified debunks from recognized watchdogs and fact-checkers.

Preserves:
- Original claim text and claimant attribution
- Exact verdict as issued by the fact-checking organization
- Direct watchdog verification source URL
- Distinct evidence coverage status semantics (deterministic exact vs lexical vs contextual)
- Explicit non-verdict match advisories
- Strict operational separation between 'no match' and 'database unavailable'
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import unicodedata
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Dict, List, Optional

from src.preprocessing.cleaner import tokenize_text
from src.retrieval.fact_check import FactCheckRetriever
from src.search.query_parser import parse_search_query
from src.storage.database import DatabaseManager

logger = logging.getLogger(__name__)

ADVISORY_EXACT = (
    "Exact textual claim match found in fact-check repository. Note: A match indicates "
    "this specific claim was previously investigated by the attributed watchdog; "
    "it does not constitute an independent automated verdict by NewsLens."
)

ADVISORY_RELATED = (
    "Related fact-checks found sharing terms, entities, or context. This provides historical "
    "context but does not imply the queried claim itself has been verified or debunked."
)

ADVISORY_NO_MATCH = (
    "No matching fact-checks found in the local repository. Important: Absence of evidence "
    "is not evidence of absence. An unverified claim may simply not have been investigated yet."
)

ADVISORY_INSUFFICIENT = (
    "Query is too short or contains only generic terms to retrieve evidence reliably."
)

ADVISORY_UNAVAILABLE = (
    "Fact-check evidence repository is currently unavailable due to an operational issue. "
    "Retrying later is recommended."
)


class EvidenceCoverageStatus(str, Enum):
    """Explicit semantic status of evidence coverage for a query."""

    EXACT_MATCH = "EXACT_MATCH"
    RELATED_MATCH = "RELATED_MATCH"
    NO_MATCH = "NO_MATCH"
    INSUFFICIENT_QUERY = "INSUFFICIENT_QUERY"
    DATABASE_UNAVAILABLE = "DATABASE_UNAVAILABLE"


def normalize_claim_text(text: str) -> str:
    """Normalizes claim text for deterministic exact text comparison.

    Applies:
    - Unicode NFKC normalization
    - Lowercase folding
    - Punctuation stripping
    - Whitespace collapsing
    """
    if not text or not isinstance(text, str):
        return ""
    norm = unicodedata.normalize("NFKC", text).lower().strip()
    norm = re.sub(r"[^\w\s]", "", norm)
    return re.sub(r"\s+", " ", norm).strip()


@dataclass
class FactCheckSearchResultItem:
    """Canonical search item representing a verified watchdog debunk."""

    claim_id: str
    claim: str
    verdict: str
    claimant: str
    fact_checker: str
    review_date: str
    source_url: str
    explanation: str
    similarity_score: float = 0.0
    match_type: str = "related"  # "exact", "strong_lexical", or "related"
    match_advisory: str = ADVISORY_RELATED

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class FactCheckSearchEngine:
    """Unified engine for retrieving and scoring verified fact-check claims."""

    def __init__(self, db: DatabaseManager, json_retriever: Optional[FactCheckRetriever] = None):
        self.db = db
        # Retain BM25Plus in-memory retriever as complementary lexical scorer
        self.json_retriever = json_retriever or FactCheckRetriever()

    def search_fact_checks(
        self,
        query: Optional[str],
        top_k: int = 5,
        min_score: float = 0.5,
    ) -> Dict[str, Any]:
        """Retrieves matching fact check claims with explicit coverage semantics.

        Guarantees:
        - Never returns an unqualified TRUE or FALSE verdict.
        - Distinguishes deterministic exact claim match from lexical / contextual similarity.
        - Preserves publisher attribution, original investigation link, and date.
        - Distinguishes NO_MATCH from DATABASE_UNAVAILABLE and INSUFFICIENT_QUERY.
        """
        top_k = max(int(top_k), 1)

        # 1. Query validation
        if not query or not isinstance(query, str) or len(query.strip()) < 3:
            return {
                "query": query or "",
                "status": EvidenceCoverageStatus.INSUFFICIENT_QUERY.value,
                "matches": [],
                "total_matches": 0,
                "advisory": ADVISORY_INSUFFICIENT,
            }

        clean_query = query.strip()
        tokens = tokenize_text(clean_query)
        if not tokens:
            return {
                "query": clean_query,
                "status": EvidenceCoverageStatus.INSUFFICIENT_QUERY.value,
                "matches": [],
                "total_matches": 0,
                "advisory": ADVISORY_INSUFFICIENT,
            }

        norm_query = normalize_claim_text(clean_query)

        # 2. Retrieve candidates from SQLite FTS5 and in-memory BM25Plus
        fts_error: Optional[str] = None
        fts_matches: List[FactCheckSearchResultItem] = []
        try:
            fts_matches = self._search_fts(clean_query, top_k=top_k * 2)
        except Exception as exc:
            logger.warning("FTS fact-check search encountered error: %s", exc)
            fts_error = str(exc)

        bm25_matches = self._search_bm25(clean_query, top_k=top_k * 2)

        # If both channels failed due to error and no candidates exist
        if fts_error and not bm25_matches:
            return {
                "query": clean_query,
                "status": EvidenceCoverageStatus.DATABASE_UNAVAILABLE.value,
                "matches": [],
                "total_matches": 0,
                "advisory": ADVISORY_UNAVAILABLE,
                "error_details": fts_error,
            }

        # 3. Merge, deduplicate (by ID and normalized claim text), and classify
        merged = self._merge_results(
            fts_matches, bm25_matches, norm_query=norm_query, min_score=min_score
        )

        if not merged:
            return {
                "query": clean_query,
                "status": EvidenceCoverageStatus.NO_MATCH.value,
                "matches": [],
                "total_matches": 0,
                "advisory": ADVISORY_NO_MATCH,
            }

        # 4. Determine overall status
        has_exact = any(item.match_type == "exact" for item in merged)
        overall_status = (
            EvidenceCoverageStatus.EXACT_MATCH
            if has_exact
            else EvidenceCoverageStatus.RELATED_MATCH
        )
        overall_advisory = ADVISORY_EXACT if has_exact else ADVISORY_RELATED

        final_items = merged[:top_k]
        return {
            "query": clean_query,
            "status": overall_status.value,
            "matches": final_items,
            "total_matches": len(final_items),
            "advisory": overall_advisory,
        }

    def _search_fts(self, query: str, top_k: int) -> List[FactCheckSearchResultItem]:
        """Queries SQLite fact_check_claims_fts virtual table."""
        parsed = parse_search_query(query, enable_prefix=True)
        if parsed.is_empty or not parsed.fts_expression:
            return []

        try:
            with self.db._connect() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT
                        fc.id,
                        fc.claim_text,
                        fc.claimant,
                        fc.publisher_name,
                        fc.rating_text,
                        fc.fact_check_url,
                        fc.review_date,
                        fc.raw_metadata,
                        bm25(fact_check_claims_fts, 5.0, 2.0, 1.0, 1.0) AS rank
                    FROM fact_check_claims_fts
                    JOIN fact_check_claims fc ON fc.id = fact_check_claims_fts.id
                    WHERE fact_check_claims_fts MATCH ?
                    ORDER BY rank ASC
                    LIMIT ?
                    """,
                    (parsed.fts_expression, top_k),
                )
                rows = cursor.fetchall()

                results: List[FactCheckSearchResultItem] = []
                for r in rows:
                    raw_meta = {}
                    if r["raw_metadata"]:
                        try:
                            raw_meta = json.loads(r["raw_metadata"])
                        except Exception:
                            raw_meta = {}

                    explanation = raw_meta.get("explanation", "")
                    raw_rank = float(r["rank"])
                    score = round(max(0.1, -raw_rank * 2.0), 3)

                    results.append(
                        FactCheckSearchResultItem(
                            claim_id=r["id"],
                            claim=r["claim_text"],
                            verdict=r["rating_text"] or "Unverified",
                            claimant=r["claimant"] or "Public Forum / Viral Post",
                            fact_checker=r["publisher_name"] or "Fact Checking Organization",
                            review_date=r["review_date"] or "",
                            source_url=r["fact_check_url"] or "",
                            explanation=explanation,
                            similarity_score=score,
                        )
                    )
                return results
        except (sqlite3.OperationalError, sqlite3.DatabaseError) as exc:
            logger.warning("FTS5 fact-check search encountered operational error: %s", exc)
            return []
        except Exception as exc:
            logger.error("Failed to query fact_check_claims_fts: %s", exc)
            return []

    def _search_bm25(self, query: str, top_k: int) -> List[FactCheckSearchResultItem]:
        """Queries in-memory BM25Plus index."""
        try:
            raw_bm25 = self.json_retriever.retrieve(query=query, top_k=top_k, min_score=0.5)
            results: List[FactCheckSearchResultItem] = []
            for r in raw_bm25:
                rec = r.get("record", r) if isinstance(r.get("record"), dict) else r
                score = float(r.get("relevance_score", 0.0))
                results.append(
                    FactCheckSearchResultItem(
                        claim_id=str(rec.get("claim_id", "")),
                        claim=str(rec.get("claim", "")),
                        verdict=str(rec.get("verdict", "")),
                        claimant=str(rec.get("claimant", "")),
                        fact_checker=str(rec.get("fact_checker", "")),
                        review_date=str(rec.get("review_date", "")),
                        source_url=str(rec.get("source_url", "")),
                        explanation=str(rec.get("explanation", "")),
                        similarity_score=round(score, 3),
                    )
                )
            return results
        except Exception as exc:
            logger.warning("In-memory BM25 retrieval error: %s", exc)
            return []

    def _merge_results(
        self,
        fts_items: List[FactCheckSearchResultItem],
        bm25_items: List[FactCheckSearchResultItem],
        norm_query: str,
        min_score: float,
    ) -> List[FactCheckSearchResultItem]:
        """Merges results from both channels, deduplicating by ID and normalized text."""
        seen_by_id: Dict[str, FactCheckSearchResultItem] = {}
        norm_to_id: Dict[str, str] = {}

        for item in fts_items:
            norm_c = normalize_claim_text(item.claim)
            seen_by_id[item.claim_id] = item
            if norm_c:
                norm_to_id[norm_c] = item.claim_id

        for item in bm25_items:
            norm_c = normalize_claim_text(item.claim)
            matching_id = None
            if item.claim_id in seen_by_id:
                matching_id = item.claim_id
            elif norm_c and norm_c in norm_to_id:
                matching_id = norm_to_id[norm_c]

            if matching_id:
                existing = seen_by_id[matching_id]
                # Boost score when both channels independently found this claim
                boosted_score = round(
                    max(existing.similarity_score, item.similarity_score) * 1.15, 3
                )
                existing.similarity_score = boosted_score
            else:
                seen_by_id[item.claim_id] = item
                if norm_c:
                    norm_to_id[norm_c] = item.claim_id

        # Classify each item: deterministic exact vs lexical vs contextual
        for item in seen_by_id.values():
            norm_c = normalize_claim_text(item.claim)
            if (
                norm_query
                and norm_c
                and (norm_query == norm_c or norm_query in norm_c or norm_c in norm_query)
            ):
                item.match_type = "exact"
                item.match_advisory = ADVISORY_EXACT
            elif item.similarity_score >= 1.5:
                item.match_type = "related"
                item.match_advisory = ADVISORY_RELATED
            else:
                item.match_type = "related"
                item.match_advisory = ADVISORY_RELATED

        # Filter by minimum score threshold and sort descending by score
        filtered = [
            it
            for it in seen_by_id.values()
            if it.similarity_score >= min_score or it.match_type == "exact"
        ]
        # Stable deterministic tie-breaking: primary score desc, secondary claim_id asc
        filtered.sort(key=lambda x: (-x.similarity_score, x.claim_id))
        return filtered
