"""Query parser and sanitizer for SQLite FTS5 search.

Parses raw user input into validated, structured query components and
generates injection-safe FTS5 MATCH expressions supporting:
- Basic keywords and multi-term queries
- Quoted exact phrases ("...")
- Explicit Boolean operators (AND, OR, NOT) with proper precedence
- Negative/exclusion terms (-term or NOT term)
- Prefix matching (term*)
- Safe sanitization against FTS syntax errors, column hijacking, and operator collisions
"""

from __future__ import annotations

import re
import sqlite3
import threading
from dataclasses import dataclass, field
from typing import List, Optional

MAX_QUERY_LENGTH = 500
MAX_QUERY_TOKENS = 30

# Reserved FTS5 syntax characters that could cause syntax errors if unescaped
_FTS5_SPECIAL_CHARS = re.compile(r"[\^:(){}\[\]/\\~+@]")
# Dangerous control characters
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f-\x9f]")
# Quoted phrases pattern
_QUOTED_PHRASE_RE = re.compile(r'"([^"\\]*(?:\\.[^"\\]*)*)"')

# Thread-safe persistent syntax verification connection
_SYNTAX_CONN: Optional[sqlite3.Connection] = None
_SYNTAX_LOCK = threading.Lock()


def _get_syntax_conn() -> sqlite3.Connection:
    """Returns or creates a persistent in-memory SQLite connection for syntax checks."""
    global _SYNTAX_CONN
    with _SYNTAX_LOCK:
        if _SYNTAX_CONN is None:
            conn = sqlite3.connect(":memory:", check_same_thread=False)
            conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS _syntax_check USING fts5(x)")
            _SYNTAX_CONN = conn
        return _SYNTAX_CONN


def verify_fts_syntax(expr: str) -> Optional[str]:
    """Tests if an FTS5 MATCH expression is syntactically valid in SQLite."""
    if not expr or not expr.strip():
        return None
    try:
        conn = _get_syntax_conn()
        with _SYNTAX_LOCK:
            conn.execute("SELECT * FROM _syntax_check WHERE _syntax_check MATCH ?", (expr,))
        return expr
    except (sqlite3.OperationalError, sqlite3.DatabaseError):
        return None


@dataclass
class ParsedQuery:
    """Represents a validated, parsed, and sanitized search query."""

    raw_query: str
    clean_query: str
    fts_expression: Optional[str] = None
    phrases: List[str] = field(default_factory=list)
    include_terms: List[str] = field(default_factory=list)
    exclude_terms: List[str] = field(default_factory=list)
    is_boolean: bool = False
    is_empty: bool = False
    error: Optional[str] = None


def sanitize_term(term: str) -> str:
    """Removes reserved FTS5 characters and whitespace from a single term."""
    return _FTS5_SPECIAL_CHARS.sub("", term).strip()


def parse_search_query(query: Optional[str], enable_prefix: bool = True) -> ParsedQuery:
    """Parses and sanitizes user input into a safe FTS5 query expression.

    Guarantees:
    - Never raises FTS5 syntax exceptions.
    - Handles unmatched quotes safely.
    - Prevents column-name hijacking via colons.
    - Preserves explicit Boolean operators (AND, OR, NOT).
    - Respects prefix search (*) and hyphenated exclusion terms (-term).
    - Limits input length and token count to prevent DoS.
    """
    if not query or not isinstance(query, str):
        return ParsedQuery(raw_query="", clean_query="", is_empty=True)

    # 1. Bounded length & strip control characters
    bounded = _CONTROL_CHARS.sub(" ", query[:MAX_QUERY_LENGTH]).strip()
    if not bounded:
        return ParsedQuery(raw_query=query, clean_query="", is_empty=True)

    phrases: List[str] = []
    include_terms: List[str] = []
    exclude_terms: List[str] = []
    is_boolean = False

    # 2. Extract quoted phrases
    extracted_phrases = _QUOTED_PHRASE_RE.findall(bounded)
    for p in extracted_phrases:
        clean_p = _FTS5_SPECIAL_CHARS.sub(" ", p).strip()
        if clean_p:
            phrases.append(clean_p)

    # Remove quoted parts to inspect remaining text
    remainder = _QUOTED_PHRASE_RE.sub(" ", bounded)

    # Balance any single unclosed quote left in remainder
    if remainder.count('"') % 2 != 0:
        remainder = remainder.replace('"', " ")

    # 3. Tokenize remaining words and operators
    raw_tokens = remainder.split()
    # Bound token count
    if len(raw_tokens) > MAX_QUERY_TOKENS:
        raw_tokens = raw_tokens[:MAX_QUERY_TOKENS]

    # Structured sequence of tokens / operators
    # Items are tuples of (kind: "TERM" | "OR" | "AND" | "NOT", value: str)
    sequence: List[tuple[str, str]] = []

    i = 0
    while i < len(raw_tokens):
        token = raw_tokens[i].strip()
        upper = token.upper()

        if upper == "AND":
            is_boolean = True
            # Only add AND if there is a preceding term and not consecutive operators
            if sequence and sequence[-1][0] in ("TERM", "PHRASE"):
                sequence.append(("AND", "AND"))
            i += 1
            continue
        elif upper == "OR":
            is_boolean = True
            # Only add OR if there is a preceding term and not consecutive operators
            if sequence and sequence[-1][0] in ("TERM", "PHRASE"):
                sequence.append(("OR", "OR"))
            i += 1
            continue
        elif upper == "NOT":
            is_boolean = True
            # NOT negates the next term
            if i + 1 < len(raw_tokens):
                next_t = sanitize_term(raw_tokens[i + 1])
                if next_t:
                    exclude_terms.append(next_t)
                i += 2
                continue
            i += 1
            continue

        # Check for hyphenated exclusion (-term)
        # Avoid treating hyphenated words like "anti-corruption" or "covid-19" as exclusions
        if token.startswith("-") and len(token) > 1 and not token.startswith("--"):
            term = sanitize_term(token[1:])
            if term:
                exclude_terms.append(term)
                is_boolean = True
        else:
            term = sanitize_term(token)
            if term:
                include_terms.append(term)
                # If previous was also a term without operator, implicit AND
                if sequence and sequence[-1][0] in ("TERM", "PHRASE"):
                    sequence.append(("AND", "AND"))
                sequence.append(("TERM", term))
        i += 1

    # Remove any trailing AND/OR from sequence
    while sequence and sequence[-1][0] in ("AND", "OR"):
        sequence.pop()

    clean_query = " ".join(phrases + include_terms)
    if not phrases and not include_terms and not exclude_terms:
        return ParsedQuery(raw_query=query, clean_query="", is_empty=True)

    # 4. Build positive FTS5 expression
    pos_parts: List[str] = []

    # Include exact phrases first
    phrase_clauses: List[str] = []
    for p in phrases:
        safe_p = p.replace('"', '""')
        phrase_clauses.append(f'"{safe_p}"')

    # Convert sequence to FTS5 clause
    seq_clauses: List[str] = []
    for kind, val in sequence:
        if kind == "TERM":
            safe_t = val.replace('"', '""')
            if safe_t.endswith("*"):
                bare = safe_t[:-1]
                if bare:
                    seq_clauses.append(f'"{bare}"*')
            elif enable_prefix and len(safe_t) >= 3 and not safe_t.isdigit():
                seq_clauses.append(f'"{safe_t}"*')
            else:
                seq_clauses.append(f'"{safe_t}"')
        elif kind in ("AND", "OR"):
            seq_clauses.append(val)

    if phrase_clauses and seq_clauses:
        pos_parts = [f"({' AND '.join(phrase_clauses)})", "AND", f"({' '.join(seq_clauses)})"]
    elif phrase_clauses:
        pos_parts = [f"({' AND '.join(phrase_clauses)})"]
    elif seq_clauses:
        pos_parts = seq_clauses

    pos_expr = " ".join(pos_parts) if pos_parts else ""

    # 5. Build negative/exclusion FTS5 expression
    neg_clauses: List[str] = []
    for neg in exclude_terms:
        safe_neg = neg.replace('"', '""')
        if safe_neg.endswith("*"):
            bare = safe_neg[:-1]
            if bare:
                neg_clauses.append(f'"{bare}"*')
        else:
            neg_clauses.append(f'"{safe_neg}"*')

    fts_expr = pos_expr
    if neg_clauses:
        neg_expr = " OR ".join(neg_clauses)
        if pos_expr:
            fts_expr = f"({pos_expr}) NOT ({neg_expr})"
        else:
            # SQLite FTS5 requires a positive term before NOT
            fts_expr = ""

    # 6. Verify expression validity against FTS5 compiler
    valid_fts_expr = verify_fts_syntax(fts_expr)
    if not valid_fts_expr and clean_query:
        # Fallback to simple quoted words joined by AND
        fallback_terms = [f'"{w.replace(chr(34), "")}"' for w in clean_query.split() if w]
        fallback_expr = " AND ".join(fallback_terms)
        valid_fts_expr = verify_fts_syntax(fallback_expr)

    return ParsedQuery(
        raw_query=query,
        clean_query=clean_query,
        fts_expression=valid_fts_expr,
        phrases=phrases,
        include_terms=include_terms,
        exclude_terms=exclude_terms,
        is_boolean=is_boolean or bool(exclude_terms),
        is_empty=not bool(clean_query or fts_expr),
    )
