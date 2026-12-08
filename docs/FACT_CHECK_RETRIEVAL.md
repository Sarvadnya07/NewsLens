# Fact-Check Retrieval & Evidence Discovery

## 1. Overview & Epistemological Stance

NewsLens correlates news articles, rumors, and claims against verified historical debunks published by recognized watchdogs, press bureaus, and fact-checking organizations.

### The Non-Verdict Principle
Automated systems must never issue unilateral "true" or "false" verdicts on unverified news. In NewsLens:
1. **Search Relevance $\neq$ Factual Truth:** Matching a fact-check means a related topic or claim was previously analyzed by professional journalists—not that the input article is identical or definitively false.
2. **Missing Fact-Check $\neq$ Verified True:** An unindexed story or an emerging local event will have no corresponding debunk in local storage. The system explicitly declares `NO_MATCH` with an advisory that absence of evidence is not evidence of absence.
3. **Attribution Is Paramount:** Every retrieved record preserves the publisher name, rating, debunk summary, and original investigation link.

---

## 2. Source Provenance & Accreditation Audit

In accordance with Master Prompt 17, NewsLens strictly distinguishes between official signatories and other verified public information sources:

| Organization | Entity / Publisher | Classification | Status & Verification Source |
|---|---|---|---|
| **BOOM Live** | Out Going Media Pvt Ltd | `ifcn_signatory` | Verified signatory to the International Fact-Checking Network (IFCN) code of principles since 2017. |
| **Alt News** | Pravda Media Foundation | `ifcn_signatory` | Verified signatory to the International Fact-Checking Network (IFCN) code of principles since 2020. |
| **PIB Fact Check** | Press Information Bureau, Ministry of I&B | `government_press_bureau` | Official Government of India verification unit. (Not eligible for IFCN signatory status due to state governance). |
| **The Hindu / ECI** | Kasturi & Sons Ltd / Election Commission | `statutory_authority_reporting` | National daily reporting statutory determinations by constitutional body (ECI). |

> [!NOTE]
> NewsLens does NOT label all sources as "IFCN accredited". Only BOOM Live and Alt News hold IFCN signatory accreditation. PIB is a government press bureau, and The Hindu is a registered newspaper.

---

## 3. Evidence Coverage Status Semantics

Instead of returning ambiguous empty lists or arbitrary numbers, the system categorizes every retrieval into an explicit `EvidenceCoverageStatus`:

### 3.1 Status Definitions

| Status | Trigger Condition | Meaning | Frontend Presentation |
|---|---|---|---|
| `EXACT_MATCH` | `normalize_claim_text(query) == normalize_claim_text(claim)` | Exact normalized text identity with a previously investigated claim. | High-confidence badge (Emerald); indicates exact claim match. |
| `RELATED_MATCH` | Score $\ge 0.5$ or token overlap | Shared entities, terms, or context discovered, but claim text is not identical. | Related-context badge (Amber); provides context without asserting exact match. |
| `NO_MATCH` | Query valid, but score $< 0.5$ | No relevant fact-checks found in the local repository. | Neutral notice (Slate); emphasizes that absence of debunk does not imply truth. |
| `INSUFFICIENT_QUERY` | Query $< 3$ chars or zero tokens | Input text too short to perform a meaningful evidence lookup. | Informational notice (Blue); prompts user to enter headline or full sentence. |
| `DATABASE_UNAVAILABLE` | SQL/FTS error | Fact-check datastore could not be queried. | Warning notice (Rose); signals operational degradation (never masked as `NO_MATCH`). |

### 3.2 Advisory Text Matrix
- **`EXACT_MATCH`:** *"Exact textual claim match found in fact-check repository. Note: A match indicates this specific claim was previously investigated by the attributed watchdog; it does not constitute an independent automated verdict by NewsLens."*
- **`RELATED_MATCH`:** *"Related fact-checks found sharing terms, entities, or context. This provides historical context but does not imply the queried claim itself has been verified or debunked."*
- **`NO_MATCH`:** *"No matching fact-checks found in the local repository. Important: Absence of evidence is not evidence of absence. An unverified claim may simply not have been investigated yet."*
- **`INSUFFICIENT_QUERY`:** *"Query is too short or contains only generic terms to retrieve evidence reliably."*
- **`DATABASE_UNAVAILABLE`:** *"Fact-check evidence repository is currently unavailable due to an operational issue. Retrying later is recommended."*

---

## 4. UI Presentation & Safe Highlighting

1. **Advisory Banner:** Rendered directly below the article analysis header, displaying the `status` pill and the non-verdict advisory banner.
2. **Match Cards:** Display the claimant, rating badge, publisher name, source link, and match type (`Exact Claim Match` or `Related Investigation`).
3. **Absence Disclosure:** If no matching claim is found, renders a clear educational callout explaining the limitations of fact-check retrieval.
