# Search & Evidence Retrieval Security Architecture Review

## 1. Executive Summary

This security review evaluates the defensive posture, input validation, and output encoding mechanisms implemented in the NewsLens SQLite FTS5 search and fact-check retrieval subsystems.

**Threat Model Focus Areas:**
1. FTS5 Query Syntax Injection & Column Hijacking
2. SQL Parameter Injection
3. Denial of Service via Pathological Expressions
4. Cross-Site Scripting (XSS) via Untrusted Snippet Rendering

---

## 2. Threat Analysis & Mitigations

### 2.1 FTS5 Grammar & Column Hijacking Prevention
- **Threat:** SQLite FTS5 supports column-filtering syntax (e.g. `title:term`) and complex auxiliary commands. A malicious query like `publisher:secret AND 1=1` or `drop table articles;--` could alter query semantics or attempt injection.
- **Mitigation:**
  - `src/search/query_parser.py` strips all reserved FTS5 control characters (`^`, `:`, `{`, `}`, `[`, `]`, `/`, `\`, `~`, `+`, `@`).
  - Colons are completely stripped from terms, making column hijacking impossible.
  - Every individual term and phrase is enclosed in explicit double quotes (`"term"*`), ensuring FTS5 interprets it strictly as a string literal or prefix token.
  - The query is passed to SQLite via parameterized queries (`WHERE articles_fts MATCH ?`), ensuring zero SQL injection risk.

### 2.2 Denial of Service (DoS) Bounds
- **Threat:** An attacker inputs an enormous query string or dozens of nested Boolean operators to consume CPU time or memory.
- **Mitigation:**
  - Length is strictly bounded to `MAX_QUERY_LENGTH = 500` characters.
  - Token count is bounded to `MAX_QUERY_TOKENS = 30` tokens.
  - Consecutive operators (`AND AND`, `OR OR`) are collapsed or pruned.
  - Dangling operators (`AND term`, `term OR`) are stripped.
  - The syntax compiler executes against a pre-compiled in-memory connection without file I/O.

### 2.3 Cross-Site Scripting (XSS) Prevention in Snippets
- **Threat:** External RSS feeds, GDELT stories, or submitted news articles can contain malicious HTML payloads (`<script>alert(1)</script>`, `<svg onload=...>`). When FTS5 extracts snippets around matching keywords, these tags might be rendered directly in the user's browser.
- **Mitigation (Two-Layer Defense):**
  1. **Backend Layer (`src/search/engine.py`):**
     - SQLite `snippet()` function wraps matched keywords in unique non-HTML sentinel tokens: `[[_MARK_START_]]` and `[[_MARK_END_]]`.
     - The raw snippet string is escaped via Python's `html.escape()`, converting `<` to `&lt;`, `>` to `&gt;`, and `"` to `&quot;`.
     - Sentinel tokens are then converted to `<mark class="...">` and `</mark>`.
  2. **Frontend Layer (`NewsMonitorPage.tsx`):**
     - `dangerouslySetInnerHTML` was completely removed.
     - The frontend implements `SafeSnippet`: it splits the snippet by `<mark...>` tags and renders matched words as native `<mark>` elements and surrounding text as pure React text nodes (`<span>{part}</span>`), which React automatically escapes.
     - Even if an attacker somehow injected an unescaped tag, React's virtual DOM renders it as plain text.

---

## 3. Security Verification Evidence

Automated security tests in `tests/test_fts5_query_parser.py` and `tests/test_fts5_search.py` verify:
1. `test_sql_injection_and_column_hijacking_attempts`: Evaluates payloads including `' DROP TABLE articles; --`, `title: "admin" OR 1=1`, `NEAR(a, b, 10)`, proving zero SQL or syntax errors.
2. `test_fuzz_property_based_random_queries`: 100 randomized combinations of quotes, brackets, and operators executed safely without crashes.
3. `test_xss_safe_snippet_highlighting`: Verified that `<script>` tags are strictly escaped to `&lt;script&gt;`.
