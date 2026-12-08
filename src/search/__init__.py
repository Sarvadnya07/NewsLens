"""NewsLens Search & Evidence Retrieval Subsystem.

Provides:
- FTS5 full-text article search with BM25 ranking, snippets, and filtering.
- Persistent fact-check claim retrieval combining SQLite FTS5 and BM25Plus.
- Query parsing, sanitization, and XSS-safe highlight formatting.
- Evidence coverage semantics distinguishing exact, related, and no-match states.
- Extension interface for hybrid retrieval and reciprocal rank fusion.
"""

from src.search.engine import ArticleSearchEngine, SearchResultItem
from src.search.fact_check_search import EvidenceCoverageStatus, FactCheckSearchEngine
from src.search.query_parser import ParsedQuery, parse_search_query

__all__ = [
    "ArticleSearchEngine",
    "SearchResultItem",
    "FactCheckSearchEngine",
    "EvidenceCoverageStatus",
    "ParsedQuery",
    "parse_search_query",
]
