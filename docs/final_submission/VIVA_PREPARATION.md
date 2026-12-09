# NewsLens India — Complete B.Tech Viva Preparation Guide

**Project:** NewsLens India  
**Baseline Commit:** `761117f8cecdc0e72d7222f3d597f260fc9e3265`  
**Audience:** B.Tech Final-Year Project Evaluation & Viva Voce  

---

## Part 1: Structured Verbal Explanations

### 30-Second Introduction
> "NewsLens India is an end-to-end news intelligence, linguistic screening, and evidence-retrieval web application built for Indian news analysis. It ingests articles from Indian RSS feeds and GDELT into a SQLite database with FTS5 full-text search, clusters related coverage across publishers, retrieves historical fact-checks using BM25Plus, and runs a calibrated TF-IDF + Logistic Regression linguistic screening model trained on the LIAR dataset. Crucially, it reports uncertainty rather than claiming to determine objective truth."

### 1-Minute Explanation
> "Our project, NewsLens India, addresses information overload and potential misinformation in fast-moving Indian news cycles without overclaiming what lightweight NLP can prove. On the backend, we built a FastAPI and Python 3.12 service backed by SQLite in WAL mode with FTS5 indexing, storing 2,514 snapshot articles in our demo database. It supports keyless Indian RSS feeds and GDELT ingestion with URL canonicalization and SHA-256 deduplication. On top of ingested articles, we provide three analytical layers: first, story clustering and coverage diversity across publishers; second, a BM25Plus historical fact-check retriever over our indexed fact-check corpus; and third, a TF-IDF + Logistic Regression screening classifier trained on 10,248 cleaned LIAR statements, achieving 63.07% test accuracy and 0.6720 ROC-AUC. Whenever the model's decision margin is below 0.15 or the input lacks sufficient ASCII signal, it abstains as 'Uncertain / Insufficient Signal'. The frontend is built with React 19, TypeScript, and Vite, deployed on Vercel, with the backend on Render."

### 3-Minute Technical Explanation
> "NewsLens India follows a layered full-stack architecture separating ingestion, persistence, analytical engines, and presentation.
> 1. **Ingestion & Deduplication:** Keyless Indian RSS feeds (like PIB, ABP, Amar Ujala, and national feeds) and GDELT are managed through an integration registry (`src/ingestion/registry.py`) with strict status partitioning—distinguishing reachability probes from actual ingestion persistence (`is_ingestion=True/False`) and enforcing GDELT rate-limit cooldowns. Incoming articles undergo URL canonicalization (stripping tracking parameters) and content-hash deduplication before insertion into SQLite.
> 2. **Persistence & Search:** We use SQLite with Write-Ahead Logging (`WAL`), foreign-key enforcement, and FTS5 virtual tables for sub-30 ms full-text search across titles, summaries, and content.
> 3. **Analytical Engines:**
>    - *ML Linguistic Screening:* A scikit-learn pipeline combining `TfidfVectorizer` and `LogisticRegression` trained on the LIAR dataset (`10,248` train / `1,277` valid / `1,278` test after cleaning), mapping `{half-true, mostly-true, true}` to Class `1` and `{pants-fire, false, barely-true}` to Class `0`. It outputs calibrated probabilities, token-level feature contributions, and enforces an abstention margin (`|p1 - p0| < 0.15` or insufficient ASCII tokens) to suppress overconfident predictions.
>    - *Fact-Check Retrieval:* Uses `rank_bm25.BM25Plus` over indexed historical fact-checks (`8` indexed in the readiness check) to surface relevant prior verifications with provenance.
>    - *Story Intelligence:* Groups related articles by publisher diversity and timeline overlap.
> 4. **Security & Deployment:** Administrative endpoints (provider diagnostics and refreshes) are protected via `ADMIN_API_KEY` exchanged at `POST /api/v1/admin/session` for an ephemeral `X-Admin-Session` token—never storing the permanent key in the browser. The React 19 + TypeScript frontend is hosted on Vercel (`news-lens-opal.vercel.app`) and the FastAPI backend on Render (`newslens-api-w81u.onrender.com`), using an ephemeral `/tmp/newslens.db` seeded at startup from `deploy/demo_snapshot.db`."

### 5-Minute Detailed Explanation
*(Combine the 3-minute explanation with the following engineering depth during viva)*:
> - **Why we retained the baseline ML model after 64 experiments:** We benchmarked 64 candidate pipelines including character n-grams (`char_wb`), Multinomial Naive Bayes, and Calibrated Linear SVM. While `char_wb` reached `63.51%` on validation, it dropped to `61.42%` on the untouched official test set (McNemar `p = 0.2062`, not statistically significant) and degraded safety on regional non-ASCII Indian text by dropping our `insufficient_signal` abstention protection from `52.01%` down to `34.85%`. Therefore, we preserved `liar-tfidf-logreg-v1.0` with SHA-256 manifest verification.
> - **Performance bottlenecks we measured and fixed:** Before optimization, `check_fts_integrity` took `950.06 ms`, `get_all_provider_statuses` took `130.20 ms`, and `build_story_clusters(250)` took `1,483.68 ms`. After targeted SQLite indexing and algorithmic optimization, they dropped to `24.83 ms` (`38.3x`), `2.13 ms` (`61.1x`), and `96.01 ms` (`15.5x`), respectively.
> - **Honest Limitations:** We explicitly document that LIAR is a U.S. political statement dataset (PolitiFact), so `63.07%` accuracy measures linguistic pattern screening on LIAR, *not* objective truth verification on Indian news. Additionally, Render's free-tier `/tmp/newslens.db` does not persist live ingested articles across container sleep/restarts.

---

## Part 2: 65 Technical Viva Questions & Answers

### Section A: Project Introduction, Motivation & Scope (Q1–Q6)
**Q1. What is NewsLens India and what problem does it solve?**  
**A:** NewsLens India is an integrated news aggregation, linguistic screening, story clustering, and historical fact-check retrieval platform. It helps readers, journalists, and researchers inspect Indian news coverage across multiple sources, check if similar claims were previously fact-checked, and see linguistic screening signals with explicit uncertainty bounds.

**Q2. Why did you call it a "linguistic screening" system instead of a "fake news detector"?**  
**A:** No text-only statistical classifier can verify whether a real-world event actually happened. Truth verification requires external ground-truth evidence. Our TF-IDF + Logistic Regression model only detects linguistic patterns correlated with veracity labels in the LIAR dataset, so calling it a "truth detector" would be scientifically dishonest.

**Q3. What is the difference between NewsLens India and a standard news aggregator?**  
**A:** Standard aggregators only display headlines and links. NewsLens India adds URL canonicalization and SHA-256 deduplication, SQLite FTS5 full-text search, cross-publisher story clustering, BM25Plus historical fact-check retrieval, token-level ML interpretability, and dossier export workflows.

**Q4. Why is "Feature Freeze" emphasized in your final project documentation?**  
**A:** In software engineering, unbounded feature growth leads to unverified, brittle prototypes. Applying a feature freeze allowed us to stabilize provider telemetry, fix security and contract parity issues, benchmark performance, run 450+ automated tests, and verify actual cloud deployment behavior.

**Q5. Who are the target users of NewsLens India?**  
**A:** Media literacy students, journalism researchers, fact-checking analysts, and general news readers who want multi-source context, provenance tracking, and transparent uncertainty indicators.

**Q6. What are the core analytical modules in the system?**  
**A:** (1) News Ingestion & Deduplication (`src/ingestion/`), (2) SQLite + FTS5 Persistence (`src/storage/`), (3) Story Intelligence & Clustering, (4) BM25Plus Evidence/Fact-Check Retriever, (5) TF-IDF + Logistic Regression ML Screener, and (6) Investigation/Dossier Export.

---

### Section B: System Architecture & Tech Stack (Q7–Q13)
**Q7. Explain the high-level architecture of NewsLens India.**  
**A:** It is a decoupled client-server architecture. The frontend is a Single-Page Application (React 19, TypeScript, Vite, Tailwind CSS) communicating over REST/JSON with a FastAPI (Python 3.12) backend. The backend delegates to domain services (`src/services/`), ingestion adapters (`src/ingestion/`), ML/NLP engines, and a SQLite database (`WAL` + `FTS5`).

**Q8. Why did you choose FastAPI over Flask or Django?**  
**A:** FastAPI provides native Pydantic v2 schema validation, automatic OpenAPI 3.1 schema generation (which we use for frontend-backend contract parity checks), async route support, dependency injection for admin authentication, and high throughput with Uvicorn.

**Q9. Why did you choose React 19 with TypeScript and Vite?**  
**A:** TypeScript enforces compile-time type safety against our OpenAPI-aligned types (`frontend/src/types/api.ts`), React 19 provides component modularity, and Vite offers fast HMR in development and optimized static bundle splitting for Vercel deployment.

**Q10. How do you ensure the frontend and backend API contracts do not drift?**  
**A:** We have automated parity scripts (`scripts/export_openapi.py --check`, `scripts/check_frontend_contract.py`, and `scripts/check_doc_routes.py`) verifying `31` API paths, `36` schemas, and `33` operations stay synchronized between FastAPI, the frontend TypeScript client, and documentation.

**Q11. Why did you choose SQLite instead of PostgreSQL or MongoDB?**  
**A:** NewsLens India follows a zero-cost-first deployment strategy. SQLite requires zero external database hosting cost, embeds directly in the FastAPI process, supports full-text search natively via `FTS5`, and handles concurrent reads safely when configured with Write-Ahead Logging (`WAL`).

**Q12. What is the main architectural trade-off of using SQLite on Render?**  
**A:** On Render's ephemeral filesystem (`/tmp/newslens.db`), any live articles ingested at runtime are lost when the container sleeps, restarts, or redeploys, because `scripts/prepare_demo_db.py` re-seeds `/tmp/newslens.db` from `deploy/demo_snapshot.db` (`2,514` articles).

**Q13. How does the frontend talk to the backend in production without CORS errors?**  
**A:** FastAPI configures `CORSMiddleware` with the allowed Vercel origin (`https://news-lens-opal.vercel.app`). We verified `OPTIONS /api/v1/articles` returns HTTP `200` with `Access-Control-Allow-Origin: https://news-lens-opal.vercel.app`.

---

### Section C: Database, SQLite WAL & FTS5 (Q14–Q20)
**Q14. What is SQLite WAL mode and why do you enable it?**  
**A:** Write-Ahead Logging (`PRAGMA journal_mode=WAL`) writes changes to a separate `-wal` file rather than overwriting the main database file in place. This allows multiple concurrent readers (API queries) to proceed without blocking a writer (ingestion) and improves crash resilience.

**Q15. How does FTS5 work in SQLite, and how do you keep it synchronized with the main `articles` table?**  
**A:** `FTS5` (Full-Text Search 5) builds an inverted index over tokenized text columns (`title`, `summary`, `content`). Synchronization is maintained via SQLite triggers / controlled transactional writes and verified via `DatabaseManager.check_fts_integrity`.

**Q16. What happens if a user searches with special characters or SQL/FTS operators in the search box?**  
**A:** Unsanitized punctuation in FTS5 `MATCH` queries can raise syntax errors (`fts5: syntax error`). Our query builder sanitizes/quotes user input before passing it to `MATCH` and falls back safely when needed.

**Q17. How did you optimize `check_fts_integrity` by 38.3x?**  
**A:** Before optimization, `check_fts_integrity` took `950.06 ms` due to expensive row-by-row comparisons/full scans. By using set-based indexed checks / SQLite FTS5 integrity verification queries, we reduced it to `24.83 ms` (`38.3x` faster), bringing `GET /api/v1/articles/search/health` from `954.36 ms` down to `28.82 ms`.

**Q18. How are database schema changes managed safely?**  
**A:** Through deterministic migration logic in `src/storage/database.py` that preserves existing tables and historical telemetry while applying additive schema updates idempotently on startup, verified by SQLite integrity and migration tests.

**Q19. How do you prevent duplicate articles from being stored in SQLite?**  
**A:** Articles undergo URL canonicalization (normalizing scheme/host, stripping `utm_*` and tracking parameters) and content hashing. Database uniqueness constraints and deduplication checks reject exact and canonical-URL duplicates before insertion.

**Q20. What does `GET /api/v1/health/ready` check?**  
**A:** Unlike `/api/v1/health` (shallow liveness), `/api/v1/health/ready` verifies database connectivity, confirms the ML model artifact is loaded (`"loaded"`), checks the number of indexed fact-checks (`8` in production), and confirms the BM25Plus retriever is `"ready"`.

---

### Section D: News Ingestion, Providers & Telemetry (Q21–Q29)
**Q21. Which news providers are integrated, and which are enabled by default?**  
**A:** The registry tracks `23` total registered providers (`20` active, `2` backlog, `1` retired). In production (`render.yaml`), keyless Indian RSS feeds (`PIB_ENABLED`, `ABP_RSS_ENABLED`, `AMAR_UJALA_RSS_ENABLED`, etc.) and `GDELT_ENABLED` are enabled (`16` enabled/configured), while paid/keyed APIs remain disabled (`4` disabled) unless API keys are provided.

**Q22. Why did you separate "reachability probe" from "ingestion success" in provider telemetry?**  
**A:** Previously, a successful HTTP probe (`POST /diagnose` or `/test`) updated `last_success_at`, making a provider look "operational" even if zero articles had been ingested or parsed recently. Now, `record_source_status(is_ingestion=...)` ensures `last_success_at` only updates on actual article ingestion, while probes use `is_ingestion=False`.

**Q23. What is the difference between `last_attempt_at` and `last_success_at`?**  
**A:** `last_attempt_at` records when the system last tried to fetch/ingest from a provider (whether it succeeded, failed, or was rate-limited), whereas `last_success_at` records only the most recent successful ingestion run.

**Q24. Why does `GET /api/v1/integrations` show `operational_count=0` and `degraded_or_failed_count=16` on the live Render deployment?**  
**A:** Because the live Render service starts from `deploy/demo_snapshot.db`, whose recorded `last_success_at` timestamps are older than the 24-hour freshness window, and GDELT is classified as `rate_limited`. Rather than faking green badges, our telemetry honestly classifies stale snapshots as `degraded` until an admin triggers a fresh sync.

**Q25. How are GDELT rate limits handled?**  
**A:** GDELT enforces strict request cooldowns (HTTP 429). Our ingestion layer preserves a durable rate-limit gate/cooldown and classifies GDELT's status explicitly as `rate_limited`—never misclassifying it as `missing_credentials` or `operational`.

**Q26. How do summary counters in `GET /api/v1/integrations` avoid double-counting?**  
**A:** `backend/api/routes/integrations.py` and `backend/schemas/integrations.py` explicitly partition providers: `total_registered (23) = active_count (20) + backlog_count (2) + retired_count (1)`, and within active providers: `enabled_count (16) + disabled_count (4) = 20`, with `configured_count = operational_count + degraded_or_failed_count + configured_not_tested_count`.

**Q27. What happens if an RSS feed returns malformed XML or times out?**  
**A:** The ingestion adapter catches network timeouts and XML parsing errors per provider, logs the structured failure, updates `last_attempt_at` without overwriting `last_success_at`, and allows other providers to continue unaffected (fault isolation).

**Q28. How do you avoid spending paid API credits during automated testing or unconfigured runs?**  
**A:** Keyed providers (`Currents`, etc.) are disabled when credentials are absent, and `IntegrationManager` / `_conclude_report` classifies them as `not_configured` or `disabled` without making outbound billable HTTP calls. Tests use mocked transports or keyless fixtures.

**Q29. How much faster did provider status aggregation become after optimization?**  
**A:** `IntegrationManager.get_all_provider_statuses` dropped from `130.20 ms` to `2.13 ms` (`61.1x` speedup), reducing `GET /api/v1/integrations` from `136.92 ms` to `4.75 ms` (`28.8x` speedup).

---

### Section E: ML Model, LIAR Dataset, Metrics & Uncertainty (Q30–Q45)
**Q30. What dataset was used to train the NewsLens screening model?**  
**A:** The **LIAR** benchmark dataset (Wang, 2017, PolitiFact short political statements). Raw TSV partitions contain `train=10,269`, `valid=1,284`, and `test=1,283` rows (`csv.QUOTE_NONE` parsing). After cleaning empty/invalid records, `train_clean=10,248`, `valid_clean=1,277`, and `test_clean=1,278`.

**Q31. Why is `csv.QUOTE_NONE` important when parsing LIAR TSV files?**  
**A:** Many statements in LIAR contain unbalanced quotation marks. Standard CSV parsers with default quoting merge multiple rows together, corrupting row counts and leaking/misaligning labels. Using `csv.QUOTE_NONE` guarantees exact row-by-row parsing.

**Q32. How are the 6 LIAR labels mapped to binary classes?**  
**A:**  
- **Class `1` (Higher-veracity linguistic group, `56.21%` of train):** `half-true`, `mostly-true`, `true`.  
- **Class `0` (Lower-veracity linguistic group, `43.79%` of train):** `pants-fire`, `false`, `barely-true`.

**Q33. Why is grouping `half-true` into Class `1` critical to disclose?**  
**A:** A `half-true` statement is partially inaccurate or missing context—it is *not* objectively true. Calling Class `1` "Verified True" would be false; therefore, our documentation and UI strictly describe Class `1` as a higher-veracity linguistic pattern group, not objective truth.

**Q34. What features and classifier does the production model (`liar-tfidf-logreg-v1.0`) use?**  
**A:** A scikit-learn `TfidfVectorizer` (unigrams/bigrams on lowercased normalized text) paired with L2-regularized `LogisticRegression`, serialized with a SHA-256 artifact manifest verified at load time.

**Q35. What are the exact official test metrics of the production model (`n = 1,278`)?**  
**A:**  
- **Accuracy:** `0.6307` (`95%` CI: `[0.6056, 0.6565]`)  
- **Balanced Accuracy:** `0.6272`  
- **Macro F1:** `0.6262` (`95%` CI: `[0.6006, 0.6520]`)  
- **Matthews Correlation Coefficient (MCC):** `0.2531`  
- **ROC-AUC:** `0.6720`  
- **PR-AUC (Class 1):** `0.7172`  
- **Brier Score:** `0.2260`, **Log Loss:** `0.6429`, **ECE:** `0.0511`  
- **Confusion Matrix:** `[[333, 221], [251, 473]]` (TN=333, FP=221, FN=251, TP=473).

**Q36. Why did you report ECE, Brier score, and Log Loss in addition to Accuracy?**  
**A:** Because NewsLens outputs probability scores and uses confidence margins for abstention. A model with high accuracy but poor calibration could be dangerously overconfident. An ECE of `0.0511` and Brier score of `0.2260` confirm reasonably calibrated probabilities.

**Q37. How does the abstention / uncertainty mechanism work?**  
**A:** If the probability margin between Class 1 and Class 0 is below `0.15` (`|p1 - p0| < 0.15`), or if the text lacks sufficient ASCII linguistic tokens (e.g., non-ASCII regional scripts or very short inputs), the model returns an `Uncertain / Insufficient Signal` outcome. On the test set, `margin < 0.15` flags `35.45%` as uncertain and increases selective accuracy on retained predictions from `63.07%` to `67.03%`.

**Q38. What other candidate models did you test, and why didn't you replace the baseline?**  
**A:** We evaluated `64` candidate pipelines (word/char TF-IDF n-grams, Multinomial Naive Bayes, Linear SVM, Calibrated Linear SVM, tuned `C`). A `char_wb` variant scored `63.51%` on validation, but dropped to `61.42%` on the official test set (McNemar `p = 0.2062`, statistically indistinguishable) and dropped non-ASCII Indian regional text `insufficient_signal` protection from `52.01%` down to `34.85%`. Thus, promoting it would have harmed safety without real test gain.

**Q39. Why can't you claim 63.07% accuracy on Indian news articles?**  
**A:** Because LIAR consists of 2007–2016 U.S. PolitiFact political statements, whereas Indian news articles differ in domain, vocabulary, structure, named entities, and regional idioms (domain shift). Without a large annotated Indian news test benchmark, LIAR metrics only measure in-domain LIAR screening.

**Q40. How does the model explain its predictions to the user?**  
**A:** Because Logistic Regression is linear over TF-IDF features, we multiply each non-zero TF-IDF feature weight by its learned coefficient ($w_i \cdot x_i$) to surface top positive and negative influential tokens for every screened article.

**Q41. How fast is ML model inference?**  
**A:** Measured warm inference latency in `FakeNewsScreeningModel.predict` is `5.06 ms` per article, with `198.7 ms` cold model load time and `4.3 MB` peak memory footprint.

**Q42. How do you ensure the serialized model file hasn't been tampered with or corrupted?**  
**A:** A SHA-256 manifest stores the exact cryptographic hash of the serialized model artifact; at startup/load time, the hash is recomputed and verified before serving predictions.

**Q43. Why is the official test set only touched once after model selection?**  
**A:** Repeatedly tuning hyperparameters or choosing models based on test-set scores causes test-set leakage (overfitting to the test partition). All model selection used the validation split (`n=1,277`), and the official test split (`n=1,278`) was used strictly for final unbiased evaluation.

**Q44. What is Matthews Correlation Coefficient (MCC), and why is `0.2531` informative here?**  
**A:** MCC considers all four quadrants of the confusion matrix (`TP, TN, FP, FN`) and ranges from `-1` to `+1` (`0` = random guessing). `0.2531` shows weak-to-moderate signal above random chance—consistent with short text-only screening without external evidence.

**Q45. What happens when a user submits Hindi or Marathi text to the English LIAR model?**  
**A:** The tokenizer detects insufficient ASCII/English vocabulary overlap and triggers `insufficient_signal` abstention rather than outputting a hallucinated probability from out-of-vocabulary noise.

---

### Section F: Evidence Retrieval (BM25Plus) & Story Intelligence (Q46–Q51)
**Q46. What is BM25Plus, and why use it over plain TF-IDF cosine similarity for fact-check retrieval?**  
**A:** BM25Plus is a probabilistic ranking function with term-frequency saturation ($k_1$) and document-length normalization ($b$), plus a lower-bound constant ($\delta$) that prevents long documents from being overly penalized for a matching term. This makes it stronger than raw TF-IDF for matching news articles against historical fact-checks.

**Q47. Why is the fact-check index only 8 records in the readiness check, and how does that limit the system?**  
**A:** The repository seeds a curated demonstration fact-check corpus (`8` records) rather than scraping live third-party fact-checkers without permission. As a result, retrieval demonstrates the architectural workflow accurately, while recall on arbitrary breaking Indian claims is bounded by corpus size.

**Q48. How does Story Intelligence cluster related articles?**  
**A:** `StoryIntelligenceEngine.build_story_clusters` groups articles using normalized title/token similarity and temporal proximity, computing publisher diversity and timeline coverage across sources.

**Q49. How did you optimize `build_story_clusters`?**  
**A:** By avoiding redundant $O(N^2)$ full-text recomputations and pre-computing lightweight token signatures, we reduced `build_story_clusters(250)` latency from `1,483.68 ms` to `96.01 ms` (`15.5x` speedup).

**Q50. What dossier and export workflows does NewsLens India support?**  
**A:** Users can compile investigation findings for articles/stories (screening results, influential tokens, related coverage, retrieved fact-checks, and source provenance) and export structured reports (JSON/CSV/printable report views).

**Q51. How do you ensure exported dossiers preserve source traceability?**  
**A:** Every exported item retains the canonical source URL, publisher name, publication timestamp, ingestion timestamp, and explicit model version/uncertainty labels.

---

### Section G: Security, Authentication & Quality Assurance (Q52–Q60)
**Q52. How is administrative authentication implemented?**  
**A:** The permanent `ADMIN_API_KEY` is stored only as an environment variable on Render. An administrator exchanges it via `POST /api/v1/admin/session`, receiving a short-lived `X-Admin-Session` token. All privileged routes (`/diagnose`, `/refresh`, `/test`) require a valid `X-Admin-Session` (checked by `verify_admin_access`).

**Q53. Why shouldn't the React frontend store `ADMIN_API_KEY` in `localStorage`?**  
**A:** Any script running in the browser (including XSS payloads or browser extensions) can read `localStorage`. Exchanging the key once for an ephemeral, revocable `X-Admin-Session` token limits exposure and supports explicit session expiration and revocation.

**Q54. What HTTP status codes do admin routes return for missing, invalid, or unconfigured keys?**  
**A:** Unauthenticated or expired session requests return `401 Unauthorized` (verified live on `newslens-api-w81u.onrender.com`), insufficient permissions return `403 Forbidden`, and missing server-side `ADMIN_API_KEY` configuration fails closed with `503 Service Unavailable`.

**Q55. What security scanning tools did you run on the backend and dependencies?**  
**A:** We ran `bandit -r src backend scripts -ll -q` (`0` Medium/High findings) and `pip_audit -r requirements.txt` (`0` known CVEs), alongside regression tests for CORS, fail-closed auth, and input sanitization.

**Q56. Summarize your automated test suite across backend and frontend.**  
**A:**  
- **Backend:** `pytest tests/ -q` (`450 passed, 4 skipped`), `ruff check` & `ruff format --check` (`0` errors across `320` files), `mypy backend src` (`0` errors across `71` files).  
- **Frontend:** `oxlint` (`0` errors across `45` files), `tsc -b && vite build`, Vitest (`43/43` unit/component tests across `12` files), and Playwright (`15/15` E2E specs).

**Q57. Why were 4 tests skipped in Pytest?**  
**A:** Those tests guard optional/external environment conditions (such as live third-party API keys or environment-specific fixtures) rather than being disabled due to bugs. No failing assertions were suppressed.

**Q58. How did you verify the production deployment?**  
**A:** We executed live HTTP checks against `https://news-lens-opal.vercel.app` (HTTP `200`, `764 ms`) and `https://newslens-api-w81u.onrender.com` (`/health` `200`, `/health/ready` `200` with `2,514` articles and ML model loaded, `/integrations` `200` with exact partition counts, CORS `OPTIONS` `200`, unauthenticated `/diagnose` `401`). We also documented that the older URL `newslens-api-w81o.onrender.com` returns `404`.

**Q59. What is the difference between Liveness (`/api/v1/health`) and Readiness (`/api/v1/health/ready`)?**  
**A:** Liveness only confirms the FastAPI/Uvicorn process is responsive. Readiness verifies downstream dependencies—SQLite connection, ML model loaded, fact-check count, and BM25Plus retriever state—before routing traffic.

**Q60. Why couldn't Docker be verified locally during final certification?**  
**A:** The local Windows host did not have the Docker Desktop Linux engine pipe running (`//./pipe/dockerDesktopLinuxEngine` unavailable), so we honestly marked local Docker container execution as `NOT VERIFIED` rather than guessing.

---

### Part 3: Difficult Examiner Questions (Challenging Validity, Truth & Trade-offs) (Q61–Q65)

**Q61. Examiner Challenge: "Your model only gets 63.07% accuracy on LIAR! Isn't that barely better than a coin flip, making the project weak?"**  
**A:** A coin flip on a `56.2% / 43.8%` binary split gets `56.2%` accuracy with `0.000` MCC and `0.500` ROC-AUC. Our model achieves `0.6307` accuracy (`95%` CI `[0.6056, 0.6565]`), `0.2531` MCC, and `0.6720` ROC-AUC—comparable to published linear text-only baselines on LIAR *without* speaker metadata leakage. More importantly, **we refused to cheat**: we kept the official test split untouched, rejected a `char_wb` model that looked slightly better on validation (`63.51%`) because it failed on test (`61.42%`) and hurt Indian non-ASCII safety, and added abstention (`35.45%` flagged uncertain), raising retained selective accuracy to `67.03%`.

**Q62. Examiner Challenge: "Why didn't you just fine-tune BERT or GPT-4 to get 90% accuracy?"**  
**A:** Two reasons: (1) **Zero-cost architectural constraint:** Render's free/low-cost tier cannot host heavy transformer inference within tight RAM/cold-start budgets, whereas TF-IDF + Logistic Regression runs in `5.06 ms` using `4.3 MB` RAM (`198.7 ms` cold load). Paid LLM APIs violate zero-cost operation and introduce external billing/privacy risks. (2) **Truth ceiling:** Even GPT-4 cannot know if an unverified breaking claim is objectively true without external real-time evidence.

**Q63. Examiner Challenge: "If your model can't prove truth on Indian news, what is the academic value of NewsLens India?"**  
**A:** The academic value lies in **responsible, measurable systems engineering**: combining deterministic ingestion/deduplication, FTS5 search, BM25Plus historical fact-check retrieval, cross-publisher story clustering, and a *calibrated, abstaining* ML screening layer with full provenance—while rigorously measuring every subsystem (`450` backend tests, `58` frontend/E2E tests, `64` ML ablation experiments, and before/after latency benchmarks) instead of making hype claims.

**Q64. Examiner Challenge: "Why does your live production `/api/v1/integrations` show `0` operational providers out of `16` enabled?"**  
**A:** Because we prioritized **telemetry truthfulness over fake green badges**. The Render deployment boots from a static snapshot (`deploy/demo_snapshot.db`) whose last ingestion timestamps are >24 hours old, and GDELT is rate-limited. Prior code falsely marked providers "operational" after a simple HTTP ping; we fixed that bug so `operational` strictly means "freshly ingested within 24h without errors." Once an admin signs in and triggers sync, active RSS feeds transition to operational.

**Q65. Examiner Challenge: "If Render restarts tonight, won't all newly ingested articles disappear? Is that a bug?"**  
**A:** It is an intentional **documented infrastructure limitation** of Render's free ephemeral filesystem (`/tmp/newslens.db`), not an unhandled bug. Our `FINAL_PROJECT_CERTIFICATION.md` explicitly records this constraint and specifies migrating to a persistent volume or managed Postgres/LibSQL as the immediate production upgrade path.
