# SQLite FTS5 Implementation Guide

## 1. Overview & Engine Prerequisites

NewsLens utilizes SQLite's native **FTS5 (Full-Text Search 5)** extension module to deliver keyword, phrase, and Boolean search across news articles and fact-check claims.

### Engine Prerequisites
- **SQLite Version:** 3.9.0+ with FTS5 enabled (NewsLens verified on SQLite 3.50.4).
- **Journal Mode:** Write-Ahead Logging (`PRAGMA journal_mode = WAL`).
- **Synchronous Mode:** Normal (`PRAGMA synchronous = NORMAL`).
- **Tokenizer:** `unicode61 remove_diacritics 2`.

---

## 2. Virtual Table Schemas

### 2.1 Articles FTS5 Virtual Table (`articles_fts`)
```sql
CREATE VIRTUAL TABLE IF NOT EXISTS articles_fts USING fts5(
    id UNINDEXED,
    title,
    summary,
    publisher,
    tokenize='unicode61 remove_diacritics 2'
);
```
- `id UNINDEXED`: String UUID of the canonical article. Unindexed to avoid inverted index postings overhead for UUID characters.
- `title`: Article title (weighted $5.0\times$ in BM25 ranking).
- `summary`: Article description or lead paragraph (weighted $2.0\times$ in BM25 ranking).
- `publisher`: News agency or publisher name (weighted $1.0\times$ in BM25 ranking).

### 2.2 Fact-Check Claims FTS5 Virtual Table (`fact_check_claims_fts`)
```sql
CREATE VIRTUAL TABLE IF NOT EXISTS fact_check_claims_fts USING fts5(
    id UNINDEXED,
    claim_text,
    claimant,
    explanation,
    publisher_name,
    tokenize='unicode61 remove_diacritics 2'
);
```

---

## 3. Real-Time Trigger Synchronization

Three SQLite database triggers (`AFTER INSERT`, `AFTER UPDATE`, `AFTER DELETE`) guarantee transactional synchronization between canonical tables and FTS5 indexes:

### 3.1 Articles Triggers
```sql
CREATE TRIGGER IF NOT EXISTS trg_articles_ai AFTER INSERT ON articles BEGIN
    INSERT INTO articles_fts (id, title, summary, publisher)
    VALUES (new.id, new.title, coalesce(new.summary, ''), coalesce(new.publisher, ''));
END;

CREATE TRIGGER IF NOT EXISTS trg_articles_au AFTER UPDATE ON articles BEGIN
    DELETE FROM articles_fts WHERE id = old.id;
    INSERT INTO articles_fts (id, title, summary, publisher)
    VALUES (new.id, new.title, coalesce(new.summary, ''), coalesce(new.publisher, ''));
END;

CREATE TRIGGER IF NOT EXISTS trg_articles_ad AFTER DELETE ON articles BEGIN
    DELETE FROM articles_fts WHERE id = old.id;
END;
```

### 3.2 Fact-Check Claims Triggers
```sql
CREATE TRIGGER IF NOT EXISTS trg_fact_check_claims_ai AFTER INSERT ON fact_check_claims BEGIN
    INSERT INTO fact_check_claims_fts (id, claim_text, claimant, explanation, publisher_name)
    VALUES (
        new.id,
        new.claim_text,
        coalesce(new.claimant, ''),
        coalesce(json_extract(new.raw_metadata, '$.explanation'), ''),
        coalesce(new.publisher_name, '')
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_fact_check_claims_au AFTER UPDATE ON fact_check_claims BEGIN
    DELETE FROM fact_check_claims_fts WHERE id = old.id;
    INSERT INTO fact_check_claims_fts (id, claim_text, claimant, explanation, publisher_name)
    VALUES (
        new.id,
        new.claim_text,
        coalesce(new.claimant, ''),
        coalesce(json_extract(new.raw_metadata, '$.explanation'), ''),
        coalesce(new.publisher_name, '')
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_fact_check_claims_ad AFTER DELETE ON fact_check_claims BEGIN
    DELETE FROM fact_check_claims_fts WHERE id = old.id;
END;
```

---

## 4. Rebuild & Recovery Implementation

Because `articles_fts` is a standalone (content-storing) virtual table, running `INSERT INTO articles_fts(articles_fts) VALUES('rebuild')` only optimizes existing virtual table postings. To fully repair missing, orphaned, or corrupted data, `DatabaseManager.rebuild_fts_indexes()` executes an atomic repopulation inside a transaction:

```sql
BEGIN TRANSACTION;
DELETE FROM articles_fts;
INSERT INTO articles_fts(id, title, summary, publisher)
SELECT id, title, COALESCE(summary, ''), COALESCE(publisher, '')
FROM articles;
INSERT INTO articles_fts(articles_fts) VALUES('optimize');

DELETE FROM fact_check_claims_fts;
INSERT INTO fact_check_claims_fts(id, claim_text, claimant, explanation, publisher_name)
SELECT id, claim_text, COALESCE(claimant, ''),
       COALESCE(json_extract(raw_metadata, '$.explanation'), ''),
       COALESCE(publisher_name, '')
FROM fact_check_claims;
INSERT INTO fact_check_claims_fts(fact_check_claims_fts) VALUES('optimize');
COMMIT;
```

### CLI Tool: `scripts/rebuild_fts.py`
```powershell
# Non-destructive integrity and relational synchronization check
python scripts/rebuild_fts.py --check-only

# Transactional rebuild and index optimization
python scripts/rebuild_fts.py
```

---

## 5. Tokenizer Mechanics & Indian Language Behavior

- **`remove_diacritics 2`:** Strips Latin diacritics (`Śiva` $\leftrightarrow$ `siva`).
- **Unicode Case-Folding:** Standard case-folding applies across all scripts.
- **Same-Script Matching:** Devanagari text matches Devanagari text (`आरबीआई` $\leftrightarrow$ `आरबीआई`).
- **No Transliteration:** FTS5 does **not** perform script transliteration (`भारत` does not match `Bharat`).
- **No Morphological Stemming:** Inflected forms require wildcard prefix expressions (`किसान*`).

---

## 6. BM25 Scoring & Ranking Semantics

SQLite FTS5 provides an auxiliary scoring function `bm25(virtual_table, weight_col1, weight_col2, ...)`.

> [!IMPORTANT]
> **Negative Score Convention:** In SQLite FTS5, `bm25()` returns negative values where lower/more negative values indicate greater relevance.
>
> Ordering for maximum relevance:
> ```sql
> ORDER BY fts_rank ASC, a.published_at DESC
> ```
> Normalization for query-relative display:
> $$\text{relevance\_score} = \text{round}(\max(0.0, -\text{rank}), 4)$$
>
> This score is strictly a query-relative lexical ranking signal. It must never be presented as a truth probability, factual confidence score, or calibrated cross-query metric.
