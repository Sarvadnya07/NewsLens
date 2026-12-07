"""Tests for the FTS5 query parser, sanitizer, grammar precedence, and security."""

import random
import sqlite3

from src.search.query_parser import parse_search_query


def test_basic_keyword_parsing():
    pq = parse_search_query("railway collision")
    assert not pq.is_empty
    assert pq.fts_expression is not None
    assert '"railway"*' in pq.fts_expression
    assert '"collision"*' in pq.fts_expression


def test_quoted_phrase_parsing():
    pq = parse_search_query('"delhi election"')
    assert not pq.is_empty
    assert pq.phrases == ["delhi election"]
    assert '"delhi election"' in pq.fts_expression


def test_boolean_and_not_parsing():
    pq = parse_search_query("railway NOT derailment")
    assert pq.is_boolean
    assert "derailment" in pq.exclude_terms
    assert "NOT" in pq.fts_expression


def test_minus_exclusion_parsing():
    pq = parse_search_query("railway -derailment")
    assert pq.is_boolean
    assert "derailment" in pq.exclude_terms
    assert "NOT" in pq.fts_expression


def test_special_character_sanitization():
    pq = parse_search_query("covid: 19")
    assert not pq.is_empty
    assert ":" not in pq.fts_expression
    assert '"covid"*' in pq.fts_expression


def test_unclosed_quote_resilience():
    pq = parse_search_query('unclosed "quote test')
    assert not pq.is_empty
    assert pq.fts_expression is not None


def test_empty_and_whitespace_queries():
    assert parse_search_query("").is_empty
    assert parse_search_query("   ").is_empty
    assert parse_search_query(None).is_empty
    assert parse_search_query(" ^:{}() ").is_empty


def test_oversized_query_truncation():
    long_query = "word " * 200
    pq = parse_search_query(long_query)
    assert not pq.is_empty
    assert len(pq.clean_query) <= 500


def test_boolean_or_precedence_and_expression():
    pq = parse_search_query("inflation OR economy")
    assert pq.is_boolean
    assert pq.fts_expression is not None
    assert "OR" in pq.fts_expression
    assert '"inflation"*' in pq.fts_expression
    assert '"economy"*' in pq.fts_expression


def test_boolean_and_explicit():
    pq = parse_search_query("monsoon AND agriculture")
    assert pq.is_boolean
    assert pq.fts_expression is not None
    assert "AND" in pq.fts_expression
    assert '"monsoon"*' in pq.fts_expression
    assert '"agriculture"*' in pq.fts_expression


def test_consecutive_and_dangling_operators():
    # Dangling operators should be stripped safely without causing syntax errors
    pq1 = parse_search_query("AND railway")
    assert not pq1.is_empty
    assert '"railway"*' in pq1.fts_expression

    pq2 = parse_search_query("railway OR")
    assert not pq2.is_empty
    assert '"railway"*' in pq2.fts_expression

    pq3 = parse_search_query("railway AND AND collision")
    assert not pq3.is_empty
    assert "AND AND" not in pq3.fts_expression


def test_hyphenated_words_vs_exclusions():
    # Hyphenated word inside query should be treated as term
    pq_hyphen = parse_search_query("anti-corruption measures")
    assert not pq_hyphen.is_empty
    assert "anti-corruption" in pq_hyphen.include_terms

    # Prefix minus should be treated as NOT exclusion
    pq_minus = parse_search_query("measures -corruption")
    assert "corruption" in pq_minus.exclude_terms
    assert "NOT" in pq_minus.fts_expression


def test_numeric_and_unicode_indic_terms():
    pq_num = parse_search_query("rbi 500 note 2026")
    assert not pq_num.is_empty
    # Numbers should not have trailing wildcards like '500'* which can behave unexpectedly
    assert '"500"' in pq_num.fts_expression

    pq_indic = parse_search_query("आरबीआई ५०० नोट")
    assert not pq_indic.is_empty
    assert "आरबीआई" in pq_indic.fts_expression


def test_sql_injection_and_column_hijacking_attempts():
    malicious = [
        "title:secret AND drop table articles;--",
        "'; DROP TABLE articles_fts; --",
        'title: "admin" OR 1=1',
        "{*root*} ^prefix ~fuzzy",
        "((((unbalanced parens)))",
        "NEAR(a, b, 10)",
    ]
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE VIRTUAL TABLE test_v USING fts5(x)")
    for payload in malicious:
        pq = parse_search_query(payload)
        if pq.fts_expression:
            # Must execute safely without throwing sqlite3.OperationalError
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM test_v WHERE test_v MATCH ?", (pq.fts_expression,))
            assert cursor.fetchall() == []
    conn.close()


def test_fuzz_property_based_random_queries():
    tokens = ["delhi", "rbi", "election", "AND", "OR", "NOT", "-", '"', ":", "{", "}", "^", "*", ""]
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE VIRTUAL TABLE test_v USING fts5(x)")

    # Run 100 randomized queries
    rng = random.Random(42)
    for _ in range(100):
        length = rng.randint(1, 10)
        random_query = " ".join(rng.choice(tokens) for _ in range(length))
        pq = parse_search_query(random_query)
        if pq.fts_expression:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM test_v WHERE test_v MATCH ?", (pq.fts_expression,))
            # Must not crash
            _ = cursor.fetchall()
    conn.close()
