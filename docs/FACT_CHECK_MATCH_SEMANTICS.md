# Fact-Check Match Semantics & Epistemological Taxonomy

## 1. The Epistemological Problem

In automated misinformation screening systems, naive keyword matching frequently creates dangerous false inferences:
1. **The Fallacy of Lexical Identity:** Because a user query shares 4 out of 5 words with an accredited fact-check debunk, an automated system might declare the user's article "debunked" or "false". In reality, the article might be discussing the debunking process itself, quoting an official rebuttal, or analyzing a completely different event involving the same politician or entity.
2. **The Fallacy of the Missing Debunk:** If a search query yields zero matching fact-checks, a naive user or interface might infer that the claim is therefore "verified true" or "safe". In truth, emerging local rumors, non-viral falsehoods, and hyper-local events are rarely indexed by national fact-checkers.

To resolve these failure modes, NewsLens introduces a strict, mathematically and linguistically defensible semantic taxonomy for all evidence retrieval operations.

---

## 2. Match Classification Taxonomy

Every retrieval outcome is classified into one of six mutually exclusive categories:

```
                            +--------------------------+
                            | User Query / Article Text|
                            +------------+-------------+
                                         |
                                         v
                            +--------------------------+
                            | Token & Text Normalizer  |
                            | (Unicode NFKC, Lowercase)|
                            +------------+-------------+
                                         |
                       +-----------------+-----------------+
                       |                                   |
              (Tokens < 3 or Empty)               (Tokens >= 3)
                       |                                   |
                       v                                   v
             [INSUFFICIENT_QUERY]                 +----------------+
                                                  | Retrieval Pass |
                                                  | (FTS5 + BM25+) |
                                                  +-------+--------+
                                                          |
                 +-------------------+--------------------+-------------------+
                 |                   |                    |                   |
            (Engine Error)     (Exact Match)        (Score >= 0.5)      (Score < 0.5)
                 |                   |                    |                   |
                 v                   v                    v                   v
      [DATABASE_UNAVAILABLE]  [EXACT_MATCH]       [RELATED_MATCH]        [NO_MATCH]
                             (exact_claim_match) (strong_lexical /
                                                 contextual_match)
```

### 2.1 Category Definitions & Criteria

| Category | Classification Rule | Epistemological Meaning | User Facing Badge |
|---|---|---|---|
| `DETERMINISTIC_EXACT_MATCH` | `normalize(query) == normalize(claim)` or exact substring enclosure | The queried text is textually identical to the investigated claim. | `Exact Claim Match` (Emerald) |
| `STRONG_LEXICAL_MATCH` | Score $\ge 1.5$ & token overlap $\ge 0.60$ | High lexical overlap; suggests paraphrasing or discussion of the same claim. | `Related Investigation` (Amber) |
| `RELATED_CONTEXTUAL_MATCH` | Score $\ge 0.5$ or key entity match | Shared entities or topical keywords; may refer to a different claim about the same subject. | `Related Investigation` (Amber) |
| `NO_RECORDED_MATCH` | Score $< 0.5$ across all repository claims | No matching investigation exists in the local repository. | `No Matching Claims` (Slate) |
| `INSUFFICIENT_QUERY` | Query $< 3$ characters or zero non-stopword tokens | Text too short or vague to perform an evidence search. | `Insufficient Query` (Blue) |
| `DATABASE_UNAVAILABLE` | SQLite / FTS operational exception | Storage layer temporarily unreachable or corrupted. | `Service Unavailable` (Rose) |

---

## 3. Normalization Specification (`normalize_claim_text`)

Deterministic claim equality is computed using:
1. **Unicode NFKC Decomposition & Recomposition:** Eliminates compatibility differences (e.g. ligature `ﬁ` $\to$ `fi`, full-width characters $\to$ standard ASCII).
2. **Case Folding:** Normalizes to lowercase (`str.lower()`).
3. **Punctuation Stripping:** Removes all characters not in `\w` or `\s` (`re.sub(r"[^\w\s]", "", text)`).
4. **Whitespace Collapsing:** Replaces multi-spaces, tabs, and newlines with a single space (`re.sub(r"\s+", " ", text).strip()`).

If and only if `normalize_claim_text(query) == normalize_claim_text(candidate.claim)`, the result is assigned `match_type = "exact"`. In all other cases, it is classified as `"related"`.

---

## 4. Epistemological Advisory Matrix

To eliminate algorithmic overreach, every API response and frontend view includes an explicit advisory:

- **Exact Match Advisory:**
  > *"Exact textual claim match found in fact-check repository. Note: A match indicates this specific claim was previously investigated by the attributed watchdog; it does not constitute an independent automated verdict by NewsLens."*
- **Related Match Advisory:**
  > *"Related fact-checks found sharing terms, entities, or context. This provides historical context but does not imply the queried claim itself has been verified or debunked."*
- **No Match Advisory:**
  > *"No matching fact-checks found in the local repository. Important: Absence of evidence is not evidence of absence. An unverified claim may simply not have been investigated yet."*
- **Database Unavailable Advisory:**
  > *"Fact-check evidence repository is currently unavailable due to an operational issue. Retrying later is recommended."*
