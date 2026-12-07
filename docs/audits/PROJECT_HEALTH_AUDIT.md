# NewsLens India — Project Health Audit (Prompt 01 Baseline)

| | |
|---|---|
| **Audit type** | Forensic, evidence-based, read-only codebase audit |
| **Repository** | `C:\Users\ASUS\Desktop\NewsLens-India` (origin `https://github.com/Sarvadnya07/NewsLens.git`) |
| **Branch / HEAD** | `main` @ `8d58921670adfe87e3e3d6165c225d15a3b2e79a` (2026-11-02 10:44:03 +0530) |
| **Audit date** | 2026-11-07 |
| **Working tree** | **Dirty** — 23 modified, 9 new/untracked paths (2,566 insertions / 604 deletions vs HEAD) |
| **Method** | Direct source reading, live datastore inspection (read-only), execution of the real toolchains, exactly one live request per external provider |
| **Files modified by this audit** | Exactly one: this report. No application source, schema, `.env`, or dependency was changed. |

> **Read this first.** The working tree contains a large, uncommitted body of work
> (`src/ingestion/gdelt.py` +208, `src/services/news_service.py` +377,
> `frontend/src/pages/EvidenceCoveragePage.tsx` +1117, plus new tests
> `tests/test_gdelt_newsdata_hardening.py`, `tests/test_evidence_coverage_osint.py`).
> Those changes were **preserved untouched** and are treated as part of the current
> system under audit. Several findings below are directly attributable to this
> in-flight work (notably the OpenAPI contract drift and the `ruff format` failure).

---

## 1. Executive Summary

### Overall condition

NewsLens is **substantially more built than its historical reports suggest, and also
more operationally broken than its README claims.** It is a well-structured modular
monolith with a genuinely good engineering instinct in several places (real WAL SQLite
persistence, versioned migrations, centralized RFC 9457 error contract, honest ML
disclaimers, SSRF-aware feed fetching, single-flight refresh guards, contract-drift
tests in CI). The backend code quality is above average: `ruff` clean, `mypy` clean
across 49 files, `bandit` with zero Medium/High findings, `pip-audit` with zero known
vulnerabilities.

However, the **product's central promise — multi-provider, multi-source Indian news
monitoring — does not currently function**. Of 23 registered providers only one class
(RSS, 6 feeds) has ever produced a stored article. GDELT has never succeeded once.
NewsData.io is fully working at the provider level but is *structurally excluded* from
the platform's own "refresh all" path. Nine registered, "enabled", documented
government and regional language feeds are unreachable by any bulk code path. There is
no scheduler of any kind, so the database only changes when a human clicks a button.

The data model also cannot yet express its own headline principle. The same URL
discovered by GDELT and by RSS is stored as **two distinct article rows** because each
adapter invents its own primary-key prefix, while the repository already contains an
unused `generate_article_id()` helper that implements the correct unified scheme.
Downstream, the analysis endpoint's recommendation text can assert *"Corroborating
coverage detected across N publishers"* while counting syndicated wire reprints, which
is the exact inference the project's non-negotiable principles forbid.

### The five most consequential verified risks

1. **GDELT ingestion is non-operational and cannot be fixed by pacing.** A single cold,
   un-retried request through the real adapter returned **HTTP 429 after 10.27 s**
   (§3.1). The adapter then retries up to 4 times, which — against an upstream block
   that is widely reported as sticky and IP-scoped — actively worsens it.
2. **`POST /api/v1/ingestion/refresh` is unauthenticated even in production.** The gate
   short-circuits to `True` whenever `REQUIRE_ADMIN_AUTH_FOR_INGESTION` is false, which
   is the default and is unset in `.env`. The sibling
   `POST /api/v1/integrations/{id}/refresh` *does* fail closed. (§8.1)
3. **NewsData.io never runs during a normal sync.** `refresh_all()` computes
   `should_refresh_newsdata = bool(newsdata_query is not None and ...)` and the route
   calls `service.refresh_all()` with no arguments, so it is always `False`. The
   provider is healthy (verified HTTP 200, authenticated) yet contributes zero articles.
   (§3.2, §7.1)
4. **Article identity is not provider-independent.** GDELT writes `gdelt_<hash>`, RSS
   writes `rss_<hash>`, NewsData writes bare `<hash>`. Identifier uniqueness is
   incentive-inconsistent and duplicate discovery inflates coverage counts. (§4.2)
5. **Nine registered RSS providers are dead-on-arrival.** PIB ×3, ABP ×4, Amar Ujala ×2
   are `is_active=True`, shown as enabled in the UI, and documented — but
   `RssIngestionService.fetch_all()` iterates only the 6 core national feeds. All nine
   have `last_attempt_at = NULL`. (§3.4)

### Immediate recommendations (do not implement yet)

Sequence the next stage around **provider correctness before anything else** (§12).
Adding semantic retrieval, UI refinement, or extra providers on top of an ingestion
layer that cannot gate, cannot run, and cannot identify an article consistently would
compound the debt rather than reduce it.

---

## 2. Verified Current Architecture

### 2.1 Stack (actual, from manifests and imports)

| Layer | Verified reality |
|---|---|
| Backend | Python 3.12, FastAPI ≥0.115, Starlette, Pydantic v2, Uvicorn |
| Persistence | SQLite 3, WAL enabled (verified `journal_mode=wal`), no ORM — hand-written SQL |
| HTTP client | `requests` (synchronous) in **every** adapter; `httpx` is declared/installed but **never imported** |
| RSS parsing | `feedparser`; `defusedxml` is installed but **never imported** |
| ML | scikit-learn 1.5+, TF-IDF (1–2 grams, 10k features) + LogisticRegression, joblib artifacts |
| Retrieval | `rank_bm25` BM25Plus over an 8-record curated JSON archive |
| Frontend | React 19, TypeScript 7.0 (`~7.0.2`), Vite 8, Tailwind 4, TanStack Query 5, axios, Cytoscape, Recharts, lucide-react |
| Frontend tests | Vitest 5 + Testing Library + jsdom (canvas `getContext` not installed — 3 benign warnings) |
| CI | GitHub Actions: ruff, ruff-format, mypy, bandit, pip-audit, OpenAPI drift, frontend-contract parity, doc-route parity, pytest, oxlint, tsc+vite build, vitest |
| Deploy | `vercel.json` multi-service (`app` = FastAPI framework, `frontend` = vite) |

### 2.2 Layering (as actually enforced)

```
frontend/src/{pages,components,services,types}
        │  axios → /api/v1 (Problem Details intercepted once)
backend/main.py            app factory, middleware, request-id, CORS, admin policy,
        │                  rate limiter, RefreshCoordinator, OpenAPI contract injection
backend/api/routes/*.py    9 routers: health, dashboard, articles, analysis, evidence,
        │                  coverage, ingestion, integrations, methodology
backend/api/dependencies.py  lru_cache singletons (NewsLensService, IntegrationManager)
src/services/news_service.py       ← primary orchestrator (875 lines)
src/services/integration_service.py ← provider registry/diagnostics (519 lines)
src/ingestion/{rss,gdelt,newsdata,currents,guardian,factcheck}.py
src/storage/{database,migrations}.py
src/ml/{train,predict}.py   src/retrieval/fact_check.py   src/processing/deduplication.py
src/models.py               NormalizedArticle, FactCheckRecord, canonicalize_url
```

Layering discipline is real: `backend/config.py` is a pure re-export facade over
`src/config.py`, so the domain layer never imports the web layer. This is a genuine
strength worth preserving.

### 2.3 Data flow

```
POST /ingestion/refresh ──► NewsLensService.refresh_all()
                              ├─ ThreadPoolExecutor(3)
                              │   ├─ refresh_rss_feeds()  → RssIngestionService.fetch_all()
                              │   ├─ refresh_gdelt()      → GdeltClient.fetch_articles()
                              │   └─ refresh_newsdata()   → ONLY if include_newsdata is truthy  ← defect
                              └─ db.upsert_articles(articles, status_rows=[...])
                                     └─ single transaction: articles + article_discoveries + source_status
```

`ThreadPoolExecutor` is the correct choice here because every adapter is synchronous
`requests`. Routes are declared `def` (not `async def`), so FastAPI dispatches them to
its threadpool and the event loop is never blocked. **This is verified correct** — the
synchronous-adapter-in-async-route hazard does *not* exist in this codebase.

### 2.4 Documented-but-missing / present-but-undocumented

| Documented in README | Actual |
|---|---|
| "HTTPX, Feedparser, DefusedXML" networking stack | `requests` + `feedparser` only. `httpx`/`defusedxml` are unused deps. |
| "6 major Indian newsrooms" (provider table) | Registry holds **15** active RSS feeds; only 6 are fetched. |
| Uncertainty band "0.35 ≤ p ≤ 0.65" | Code uses `margin < 0.15` ⇒ 0.425 < p < 0.575. |
| `scripts/run_all_checks.py` | **Does not exist** (`scripts/` holds export_openapi, check_frontend_contract, check_doc_routes, verify_integrations, verify_newsdata_live). |
| "219 backend tests / 15 frontend tests" | 219 collected backend (217 pass, 1 fail, 1 skip); **16** frontend tests. |

| Present but undocumented | Note |
|---|---|
| `src/ingestion/policy.py` | A full parallel constant set (timeouts, retries, schemes) with **no consumer**; contradicts `config.py` and `rss.py`. |
| `src/ingestion/errors.py` | A complete second exception hierarchy, **entirely unused** in production. |
| `src/ingestion/currents.py`, `guardian.py`, `factcheck.py` | Three implemented providers absent from the README provider table. |
| `/coverage/investigation`, `/coverage/dossier` | Two new endpoints (uncommitted) not in any doc. |
| `generate_article_id()`, `detect_text_language()` | Only called by tests — production adapters bypass them. |
| `research/experimental/*` | Excluded from ruff and pytest; 6 unversioned experimental modules. |

---

## 3. Provider Reliability Report

### 3.1 GDELT 2.0 DOC API — **implemented, correctly wired, upstream-blocked**

**Registration and dispatch.** Implemented (`src/ingestion/gdelt.py`, 529 lines),
registered as `gdelt_doc_api`, dispatched by both `NewsLensService.refresh_gdelt()`
and `IntegrationManager.refresh_provider()`. Endpoint
`https://api.gdeltproject.org/api/v2/doc/doc` — correct. Query construction is correct:

```
query="India" sourcecountry:IN sourcelang:English   mode=artlist  format=json
maxrecords=min(max(n,1),250)  timespan=24h
```

URL encoding is handled by `requests`' `params=`, so no manual-encoding defect exists.
`User-Agent: NewsLensIndia/0.1 (Python 3.12; Academic Research)` is sent (required by
GDELT). `requests` connection pooling is **not** used — a fresh TCP/TLS handshake per
call (no `Session`).

**Live verification (one request, no retries, as permitted):**

```
status      : rate_limited
http_status : 429
items       : 0
duration_ms : 10266.4
error       : GDELT rate limit exceeded (HTTP 429). Circuit open for 0s.
```

This is the single most important measurement in this audit. **A cold first request,
issued with `min_interval_seconds=0.0, max_retries=0`, was refused with 429 after
~10.3 s.** Independent reports of the same endpoint describe the identical signature
(429 after ~10.4 s for a single request, with the block being "sticky" and not cleared
by longer spacing). Conclusion: **the five-second throttle is neither the cause of the
failure nor capable of fixing it.**

**Persisted evidence of the failure** (`source_status`, read-only):

| source_name | status | last_attempt_at | last_http_status | last_successful_refresh_at | items |
|---|---|---|---|---|---|
| `GDELT 2.0 Doc API` | `rate_limited` | 2026-11-02T05:23:02 | 429 | **NULL** | 0 |
| `GDELT: India economy` | `rate_limited` | 2026-10-31T01:34:41 | NULL | **NULL** | 0 |

There are **zero `origin='gdelt'` rows** in `articles` (total 1385: 1380 rss, 5 manual).
GDELT has never successfully ingested in this datastore.

**Confirmed defects**

| # | Defect | Location | Evidence |
|---|---|---|---|
| G1 | 429 is retried, worsening a sticky upstream block | `gdelt.py:270-315` | `for attempt in range(self.max_retries + 1)` with `GDELT_MAX_RETRIES=3` ⇒ **4 upstream requests** per call, each preceded by `_throttle()` (5 s) plus 2/4/8 s backoff. Worst case ≈ 5+2+5+4+5+8+5 = 34 s of sleeps plus up to 4×15 s timeouts. |
| G2 | `GDELT_ENABLED` is never consulted by any ingestion path | `news_service.py:117-143`, `news_service.py:207-250` | Grep: `GDELT_ENABLED` appears only in `integration_service.py:488` (display) and `registry.py` (`env_enabled_name`). `refresh_gdelt()` runs unconditionally; `refresh_all()` submits the GDELT future unconditionally. Toggle is cosmetic. |
| G3 | Rate-limit state is process-local and volatile | `gdelt.py:47-52` | `_shared_last_request_time`, `_circuit_open_until`, `_consecutive_429s`, `_query_cache` are **class attributes**. `vercel.json` deploys FastAPI as serverless; each cold instance starts with a clean limiter ⇒ no cross-instance pacing. |
| G4 | No persistent GDELT request ledger | `migrations.py:002` | `provider_request_log` is written only for newsdata/currents/guardian. GDELT attempt counts, 429 history and cooldown expiry vanish on restart. |
| G5 | `_throttle()` holds the class lock while sleeping | `gdelt.py:119-131` | `with self._class_lock:` wraps `time.sleep(sleep_time)`. Every other GDELT caller (including cache lookups and the circuit check) is blocked for up to 5 s. Effective GDELT concurrency is 1 **and** it stalls unrelated threads. |
| G6 | Circuit-open results are reported as `rate_limited` with `http_status=429` without any upstream call | `gdelt.py:196-215` | Downstream cannot distinguish "we refused to call" from "the provider refused us". |
| G7 | `Retry-After` parsed as float-seconds only | `gdelt.py:276-284` | HTTP-date form is discarded silently. (GDELT currently sends no `Retry-After`, so this is latent.) |
| G8 | Cache returns a stale result object | `gdelt.py:172-188` | `_query_cache` stores the whole `ProviderFetchResult` (including `last_attempt_at`) for 120 s, so a cache hit reports an attempt timestamp that is not the current attempt. |

**Root cause (established):** upstream refusal, not local misconstruction. The endpoint,
parameters, auth-free contract and normalization are all correct. **Root cause of the
*poor handling* (established):** the adapter treats 429 as a transient, retryable,
client-local condition, when empirically it is a sticky upstream quota for this egress.

**Not established:** whether the block is per-IP, per-network, or global, and whether a
query variant (e.g. dropping `sourcelang:English`, or `timespan=1d`) would be accepted.
Determining this requires further requests, which this audit's rules forbid.

### 3.2 NewsData.io — **fully functional, structurally excluded from sync**

**Configuration reality (values masked; presence only):**

| Variable | Status |
|---|---|
| `NEWSDATA_API_KEY` | **Present**, 36 chars, loaded by `settings` |
| `NEWSDATA_ENABLED` | `true` |
| `NEWSDATA_DAILY_BUDGET` / `_15MIN_BUDGET` | `50` / `10` |
| `NEWSDATA_MAX_PAGES` / `_MIN_REFRESH_INTERVAL` | `2` / `60.0` |

**Endpoint and authentication: correct.** `https://newsdata.io/api/1/latest` with
`X-ACCESS-KEY` header — matches the provider's current OpenAPI specification, which
explicitly documents `X-ACCESS-KEY` as an accepted alternative to `apikey`.

**Live verification (one request via `test_upstream_connectivity()`):**

```
status        : SUCCESS
authenticated : True
http_status   : 200
latency_ms    : 1636.8
total_results : 96543
```

**Conclusion: the integration works at the provider level.** The credential is valid,
the endpoint is correct, the header is correct, and the account has quota.

**So why is there no NewsData data?** Three separate, confirmed reasons:

| # | Defect | Location | Evidence |
|---|---|---|---|
| N1 | **`refresh_all()` never includes NewsData** | `news_service.py:207-215` | `should_refresh_newsdata = include_newsdata if include_newsdata is not None else bool(newsdata_query is not None and self.newsdata.is_configured)`. `POST /ingestion/refresh` with `source_type="all"` calls `service.refresh_all()` with **no arguments** ⇒ `include_newsdata=None`, `newsdata_query=None` ⇒ `False`. The global "Refresh All" button can never ingest NewsData. |
| N2 | Stale `disabled` telemetry contradicts live config | `source_status` row | Row still reads `status='disabled'`, `is_active=0`, error `"NewsData.io API key is not configured (NEWSDATA_API_KEY)"`, `last_attempt_at=2026-11-01T22:28:11`. `.env` mtime is **2026-11-02T10:43:27** — i.e. the key was added ~12 h *after* that attempt. The record is a stale historical snapshot that no code path refreshes on configuration change. |
| N3 | Two endpoints report two different truths | `integrations.py` vs `ingestion.py` | `/integrations` derives state live from `settings` ⇒ `configured_not_tested`. `/ingestion/status` returns the raw DB row ⇒ `disabled`, `is_active=0`. Same provider, contradictory UI inputs. |

**Profile review — all three exist and are semantically defensible:**

| Profile | Request emitted | Assessment |
|---|---|---|
| `india_publishers` | `country=in` (+ optional `language`, `q`) | **Correct.** NewsData documents `country` as the *publisher's* country, and the code stores it as `publisher_country` with `story_geography=None` — a properly separated dimension. |
| `global_latest` | `language=en`, no country filter | Correct intent; needs `q` to be useful. |
| `india_global_coverage` | `excludecountry=in` + `q=India` + `language=en` | **Verified valid.** The provider spec forbids combining `excludecountry` with `country` *only*; combining it with `q`/`language` is permitted. This is a genuinely good use of the freshly-added `excludecountry` parameter. |

**Other confirmed NewsData defects**

| # | Defect | Location | Evidence |
|---|---|---|---|
| N4 | `q` length validated against 512, provider limit is **100** | `newsdata.py:143-160` | `max_length: int = 512`; provider OpenAPI: `"schema": {"type":"string","maxLength":100}`. A 101–512 char query passes local validation and is rejected upstream. |
| N5 | 401/403 collapse into `provider_unavailable` | `newsdata.py:531-537` | An **invalid API key** is reported to the UI as a provider outage, not an auth failure. The `test_upstream_connectivity()` path *does* return `UNAUTHORIZED` correctly — so the diagnostic and the ingest path disagree. |
| N6 | No 429 retry / no `Retry-After` handling on the ingest path | `newsdata.py:520-527` | Immediate `return` on 429. `max_retries=1` applies only to transport exceptions. |
| N7 | `_throttle()` interval is a hardcoded 1.0 s, instance-local | `newsdata.py:196-200` | `NEWSDATA_MIN_REFRESH_INTERVAL` is used only for budget checks, never for pacing. |
| N8 | `totalResults`/pagination budget invisible | `newsdata.py:398-430` | `max_pages` caps at `NEWSDATA_MAX_PAGES=2`; free tier returns 10/page ⇒ ≤20 items per run against 96,543 matches, with no surface exposing that ratio. |

**Free-tier reality (documentation, verified):** `/latest` is delayed **12 h** on the
free plan, 10 articles/credit, 200 credits/day, `size` 1–10, and `timeframe` is
paid-only. The configured 50/day budget is therefore a *self-imposed* NewsLens policy,
correctly labelled `source: "newslens_request_budget"` in the quota DTO — **not**
confused with provider quota. That distinction is implemented correctly and deserves
credit. Note the product consequence: on the free tier NewsLens is a **12-hour-delayed**
monitor, which the UI word "near-real-time" does not disclose.

### 3.3 RSS — the only working ingestion path

Six national English feeds are fetched, sequentially, with per-feed isolation and real
HTTP controls: streamed download, 5 MiB cap, 4-redirect cap, scheme allow-list,
`(10s connect, 10s read)` timeouts, `feedparser` bozo detection → `invalid_response`.
All six last returned HTTP 200 on 2026-11-02T04:52:59 with 20–200 items each.

Confirmed defect: **`fetch_all()` is strictly sequential** (`rss.py:434-441`), so one
slow feed delays the rest inside the executor thread.

### 3.4 Nine registered feeds are unreachable — **confirmed P1**

`rss.py:85-101` builds `AUTHORITATIVE_FEEDS` from `get_active_rss_feeds()` **without**
`include_extensions=True`, which returns only the 6 core national IDs
(`registry.py:404-425`). Consequently `DEFAULT_INDIAN_FEEDS` — and therefore
`RssIngestionService.feeds` and `fetch_all()` — contains 6 feeds.

The registry marks `pib_english`, `pib_hindi`, `pib_marathi`, `abp_english`,
`abp_hindi`, `abp_marathi`, `abp_bengali`, `amar_ujala_breaking`, `amar_ujala_up` as
`is_active=True`; `IntegrationManager` reports them `is_enabled=True`; the README
documents PIB/ABP/Amar Ujala as active. All nine show `last_attempt_at = NULL` and
`items_count = 0`. They are reachable **only** one-at-a-time via
`POST /integrations/{id}/refresh`.

`PIB_ENABLED`, `ABP_RSS_ENABLED`, `AMAR_UJALA_RSS_ENABLED` are therefore **cosmetic
toggles**: they change a badge, not behaviour.

### 3.5 Provider inventory (live, from `IntegrationManager`)

23 registered · 20 active descriptors · 19 reported enabled · **0 operational** ·
**14 never attempted** · **0 with a fresh success**.

| Provider | Type | Active | Cfg | Enabled | Label | Last attempt | HTTP | Items |
|---|---|---|---|---|---|---|---|---|
| `toi_national` | rss | Y | Y | Y | degraded | 2026-11-02T04:52 | 200 | 20 |
| `the_hindu_national` | rss | Y | Y | Y | degraded | 2026-11-02T04:52 | 200 | 60 |
| `ndtv_india` | rss | Y | Y | Y | degraded | 2026-11-02T04:52 | 200 | 20 |
| `indian_express_india` | rss | Y | Y | Y | degraded | 2026-11-02T04:52 | 200 | 200 |
| `hindustan_times_india` | rss | Y | Y | Y | degraded | 2026-11-02T04:52 | 200 | 100 |
| `livemint_economy` | rss | Y | Y | Y | degraded | 2026-11-02T04:52 | 200 | 35 |
| `pib_english` ×3, `abp_*` ×4, `amar_ujala_*` ×2 | rss | Y | Y | Y | configured_not_tested | **never** | — | 0 |
| `gdelt_doc_api` | gdelt | Y | Y | Y | **rate_limited** | 2026-11-02T05:23 | **429** | 0 |
| `newsdata_io` | newsdata | Y | Y | Y | configured_not_tested | 2026-11-01T22:28 | — | 0 |
| `currents` | currents | Y | Y | Y | configured_not_tested | **never** | — | 0 |
| `guardian_open_platform` | guardian | Y | N | N | disabled | never | — | 0 |
| `google_fact_check` | factcheck | Y | Y | Y | configured_not_tested | 2026-11-01T22:33 | — | 0 |
| `nyt` | publisher | N | N | N | backlog | never | — | 0 |
| `brave_search` | search | N | N | N | backlog | never | — | 0 |
| `deccan_herald_national` | rss | N | N | N | retired | 2026-10-30T10:49 | — | 0 |

**Reading of this table:**
* `degraded` on all six working feeds is *correct and honest* — the 24 h staleness window
  has elapsed because **no scheduler exists**. This is the clearest structural signal in
  the audit: the system is designed as a polling monitor with nothing to poll it.
* `google_fact_check` last returned `no_results` (a *successful* call with zero matches)
  but is labelled `configured_not_tested`, because the label ladder in
  `integration_service.py:90-125` only promotes `STATUS_SUCCESS`. `no_results` should be
  operational. Note `routes/integrations.py:41` maps `no_results → CONNECTED`, so the two
  modules disagree.

### 3.6 Failure isolation, concurrency, and duplicate refreshes

| Question | Verified answer |
|---|---|
| Are provider failures isolated? | **Yes** — `refresh_all` collects each future independently; `fetch_all` catches per-feed. |
| Does one failed provider block others? | **No.** |
| Can refresh run concurrently? | Yes, but only via `ThreadPoolExecutor(max_workers=3)`; GDELT internally serializes on its class lock (G5). |
| Are duplicate refreshes prevented? | **Within one process only.** `RefreshCoordinator` (`main.py:299-360`) is `threading`-based; the docstring openly admits it. Two workers or two serverless instances can both fan out. |
| Do background tasks survive restart? | **N/A — there are no background tasks.** No APScheduler, no cron, no queue, no `BackgroundTasks` usage. |
| Are last attempt and last success separate? | **Yes** — `last_attempt_at` / `last_attempt_status` vs `last_successful_refresh_at`, and the COALESCE in `_write_source_status` preserves the last success across failures. This is well implemented. |
| Does provider status reflect real activity? | Mostly yes, but see N2/N3 (stale rows) and §3.5 (`no_results` mislabelled). |

### 3.7 Missing abstraction / duplicated adapter logic

There is **no provider protocol**. `IntegrationManager.refresh_provider()` is a 200-line
`if/elif` chain over `provider_id` with five near-identical blocks (fetch → upsert →
`record_source_status` → return dict). Each adapter independently implements throttling,
retry, error mapping, and HTTP handling with mutually inconsistent semantics
(GDELT retries 429 4×, NewsData 1× on transport only, RSS 0×). A small
`ProviderAdapter` protocol (`fetch(profile) -> ProviderFetchResult` + declared
`capabilities`) is the single highest-leverage refactor available, and would collapse
~400 lines of duplication.

---

## 4. Data and Database Integrity Report

### 4.1 Schema as it actually exists

6 tables, 4 applied migrations, 17 indexes. Verified read-only:

```
PRAGMA quick_check    → ok
PRAGMA integrity_check→ ok
PRAGMA journal_mode   → wal
PRAGMA foreign_keys   → 0 (per-connection default; set to ON inside DatabaseManager._connect)
```

| Table | Rows | Purpose |
|---|---|---|
| `articles` | **1,385** (1,380 rss, 5 manual) | Normalized articles; PK `id` |
| `source_status` | 11 | Per-provider telemetry |
| `article_discoveries` | 2,012 | Multi-provider provenance (`article_id, provider_id, discovery_profile` unique) |
| `provider_request_log` | **0** | Quota ledger — proof NewsData never ran a budgeted fetch |
| `fact_check_claims` | 0 | Migration 003 table, unused by the BM25 path |
| `schema_migrations` | 4 | Migrations 001–004 all applied |

**Strengths (verified, worth preserving):** WAL is on; `busy_timeout=5000` is set before
any contending statement; `foreign_keys=ON` per connection; `_connect()` is a proper
context manager that *closes* the handle (the docstring explains this fixed a real
Windows handle leak); migrations run under `BEGIN IMMEDIATE` with per-migration
savepoints and rollback; `_migration_004` adds a matching expression index
`COALESCE(NULLIF(published_at,''), ingested_at)` so ordering never full-scans;
`escape_like_literal` correctly escapes `%`, `_` and the escape char; articles and their
telemetry commit in one transaction.

### 4.2 Article identity — **the most consequential schema defect**

```python
# gdelt.py:475-494
article_id = sha256(canon_url)[:16]
id = f"gdelt_{article_id}"

# rss.py:400-405
url_hash = sha256(canon_url)[:16]
id = f"rss_{url_hash}"

# newsdata.py:633
art_id = sha256(clean_url)[:16]  # no prefix

# currents.py:353, guardian.py:350
art_id = sha256(canonical_url)[:16]  # no prefix
```

Consequences, all verified by reading:

1. **The same URL found by GDELT and by RSS creates two rows.** Duplicate-article
   inflation is guaranteed the moment GDELT starts working — which is precisely the
   failure mode the project's first non-negotiable principle forbids.
2. **NewsData and Currents *do* collide** (both bare hash), so cross-aggregator dedup
   works by accident — but the collision triggers the `ON CONFLICT(id) DO UPDATE` block,
   which **overwrites `publisher`** with whichever adapter wrote last. Publisher identity
   is therefore last-writer-wins.
3. `src/models.py:149 generate_article_id()` implements the intended unified scheme
   (language-aware, `f"{source_type}_"` prefix except newsdata) and is called by
   **tests only** (`tests/test_multilingual_provenance.py`). Production adapters do not
   use it. The tests therefore validate a contract the application does not honour.

`article_discoveries` is the correct *container* for multi-provider provenance — its
unique key `(article_id, provider_id, discovery_profile)` is well chosen — but it can
only unite discoveries that already share an `article_id`.

### 4.3 Other data findings

| # | Finding | Evidence |
|---|---|---|
| D1 | **Per-provider `new_items_inserted` is replicated, not attributed** | `database.py:385-388`: `payload.setdefault("new_items_inserted", inserted_count)`. `refresh_rss_feeds` never sets it, so **all six feeds recorded `81`** — the batch total, six times. Confirmed in the live table. |
| D2 | Ghost provider row survives in telemetry | `source_status` holds `"GDELT: India economy"` (`is_active=1`) from a retired code path. It inflates `total_configured_sources` and pollutes `/ingestion/status`. |
| D3 | Status value outside the taxonomy | `deccan_herald_national` carries `empty_or_failed`, absent from `VALID_PROVIDER_STATUSES`. Legacy. |
| D4 | `country` is not updated on conflict | `upsert_article`'s `DO UPDATE` omits `country`/`language`/`source_type`, so a correction from a better provider is silently dropped. |
| D5 | No unique constraint on `url` | Only `id` is unique. Two ids ⇒ two URLs ⇒ no DB-level defence against the §4.2 duplication. |
| D6 | `raw_metadata` stores the full provider payload including `source_icon`/`image_url` | Acceptable, but it is unbounded JSON with no size cap. |
| D7 | Backups | 5 `.db*.bak` copies sit in `data/` (incl. `phase1`, `phase2`, `pre_remediation`). They are untracked, unversioned, and the README's integrity workflow points at only `.backup`. |

### 4.4 Can the schema support the required model?

| Requirement | Verdict |
|---|---|
| Multiple providers discovering the same article | **Structure yes, identity no** (D5/§4.2). |
| Multiple publishers publishing the same syndicated story | **Partly** — needs a `story_cluster` / `wire_origin` relation; currently recomputed in memory each request. |
| Explicit original wire attribution | **No column.** `news_service.extract_wire_agency()` exists (text heuristics) but there is no persisted field. |
| Related but non-identical coverage | **In-memory only** — clusters are not persisted, so they cannot be cited, versioned, or joined. |
| Conflicting fact-check assessments | `fact_check_claims` exists with `rating_text` + `rating_standardized` and a nullable `matched_article_id`, but **0 rows** and no writer for the BM25 path. Nothing prevents two conflicting ratings for one claim. |
| Historical provider success/failure records | **Partial** — `source_status` keeps only the *latest* snapshot. There is no attempt history table (unlike `provider_request_log`). A provider that failed 500 times shows one row. |
| Time-aware evidence retrieval | **Yes** for filtering (`EFFECTIVE_DATE_SQL`), **no** for point-in-time reconstruction. |

**Schema limitations flagged, none modified.**

---

## 5. AI/ML and Evidence Report

### 5.1 Model — methodology is sound; the docs are not

| Aspect | Verified |
|---|---|
| Training data | LIAR (Wang, ACL 2017), 14-column TSVs, `csv.QUOTE_NONE`, 10,269 train / 1,277 valid / 1,278 test |
| Leakage control | **Real.** TF-IDF is fit *only* on `train_df`; 12 duplicate-statement collisions (5 test, 7 valid) detected and removed before evaluation |
| Features | `TfidfVectorizer(ngram_range=(1,2), max_features=10000, sublinear_tf=True)` over `clean_text(statement)` **only** — no speaker/party/subject leakage |
| Classifier | LogisticRegression, binary label grouping (pants-fire/false/barely-true → 0) |
| Reported metrics | accuracy **0.6307**, macro-F1 **0.6262**, weighted-F1 0.6316, confusion `[[333,221],[251,473]]`, validation acc 0.6147 |
| Label honesty | Output labels are **"Higher-veracity linguistic pattern"** / **"Lower-veracity linguistic pattern"** — not "True/False". `class_semantics` in the metrics JSON explicitly states these "are LIAR label groups, not factual verdicts about Indian news". |

**Assessment: the model is described accurately in the inference path** — this is the
strongest part of the ML layer, and the 0.63 accuracy is honestly reported rather than
dressed up. Two documentation defects remain:

| # | Defect | Evidence |
|---|---|---|
| M1 | Uncertainty band misstated | README: "0.15 margin … (0.35 ≤ p ≤ 0.65)". `predict.py:214-215`: `boundary_margin = abs(prob_true - prob_fake); is_uncertain = boundary_margin < 0.15` ⇒ **0.425 < p_true < 0.575**. The documented band is 2× too wide. |
| M2 | `decision_threshold` is synthesized, not modelled | `analysis.py:145`: `float(raw_screen.get("decision_threshold", 0.5))`. `predict()` never returns the key, so the UI's "decision threshold meter" always shows a hardcoded 0.5. Defensible (LR boundary *is* 0.5) but presented as if derived. |

**Calibration:** probabilities are raw sigmoid outputs; there is no calibration step
(no Platt/isotonic, no Brier/reliability diagram). Calling them "confidence" in the UI
is a known and documented limitation, not a defect — but it must never be surfaced as a
truth probability, and the current disclaimer correctly says so.

**Domain shift is real and severe:** a US political-claim stylometry model applied to
Indian newsroom prose. The visible symptom is handled well — `X.nnz == 0` yields
`insufficient_signal` with `confidence: 0.5` and `raw_class: -1` rather than a fabricated
score. That is exactly the right behaviour.

### 5.2 Retrieval — correct engine, thin corpus, ambiguous "no result"

| Aspect | Verified |
|---|---|
| Engine | `BM25Plus` over `claim + explanation + claimant` tokens, `min_score=1.0` |
| Vocabulary guard | Query must share ≥1 token with corpus vocab, else `[]` — prevents out-of-vocabulary false matches. Correct instinct. |
| Corpus | `data/fact_checks.json` = **8 records** (PIB Fact Check, Alt News, BOOM Live) |
| Ranking | Sorted descending, `top_k` bounded, `relevance_score` rounded, `match_advisory` attached per hit |

| # | Defect | Evidence |
|---|---|---|
| R1 | **"No match" and "retriever unavailable" are indistinguishable** | `retrieve()` returns `[]` for: blank query, `bm25 is None` (file missing/corrupt), zero overlap, and genuine no-score. `evidence.py` maps all four to `total_matches: 0`. The health endpoint knows the difference (`fact_checks_indexed`), but the search response does not expose it. A user seeing "no matches" cannot tell whether the archive is empty, broken, or simply silent on their claim. This violates "prefer transparent failure states over misleading successful-looking UI." |
| R2 | BM25Plus scores are unbounded | `relevance_score` is displayed with no normalization or scale note; consumers may read 7.3 as a probability. `match_advisory` mitigates but does not define the scale. |
| R3 | No duplicate/conflicting-record handling | 8 records; nothing prevents two fact-checkers rating the same claim oppositely, and nothing surfaces that conflict. |
| R4 | `fact_check_claims` (migration 003) is unused | The Google Fact Check provider exists but writes only to `source_status`, never to this table. Evidence acquisition and evidence retrieval are not connected. |

### 5.3 Coverage / syndication — good thresholds, one principle violation

`NewsDeduplicator` (`deduplication.py`) classifies ≥0.90 `exact_or_republished`,
≥0.70 `likely_syndicated`, ≥0.55 `similar_coverage`, via TF-IDF(1–2 grams) cosine on
**titles**. Thresholds are documented and shared with the UI via `QUERY_MIN_SIMILARITY`.

| # | Defect | Evidence |
|---|---|---|
| **C1** | **"Corroborating coverage" can be asserted from syndicated copies — the core principle violation** | `analysis.py:52-56` computes `unique_publishers` over **all** `related_items` (syndicated included); `analysis.py:96-103` then emits `f"Corroborating coverage detected across {len(unique_publishers)} publishers."` gated only on `independent_items` being **non-empty**. One independent article + five verbatim wire copies ⇒ *"Corroborating coverage detected across 6 publishers."* Directly contradicts "repeated publication of the same syndicated article does not establish independent corroboration." |
| C2 | Clustering uses titles only, never bodies | Summary is empty for GDELT; verbatim body syndication under different headlines is missed; same-event different-headline coverage is over-clustered. |
| C3 | Greedy single-linkage chaining | A–B 0.6 and B–C 0.6 collapses A and C into one cluster even at A–C 0.2. |
| C4 | Recomputed per request, O(n²), re-fits TF-IDF | 5-minute cache (`_clusters_cache_ttl`) mitigates; still CPU-bound in the request thread. Clusters are never persisted. |

### 5.4 Does the architecture support future semantic retrieval without a rewrite?

**Yes.** `FactCheckRetriever` is a clean seam: `retrieve(query, top_k, min_score) ->
List[Dict]` with a stable result shape. Swapping BM25Plus for a dense index (or a hybrid
with reciprocal rank fusion) is a contained change inside `src/retrieval/fact_check.py`
plus one dependency. `research/experimental/hybrid_retrieval.py` and
`retrieval_service.py` already sketch it. **No vector database is needed** — an 8-record
corpus does not justify one, and even at 10⁵ records a local FAISS/sqlite-vec index is
sufficient. Do not add infrastructure here.

---

## 6. Backend API Report

FastAPI app built once at import via `create_app()`, which validates security
configuration first (unknown `APP_ENV` or a too-short/lost `ADMIN_API_KEY` raises at
startup — a good fail-closed default).

**Cross-cutting (verified good):** `X-Request-ID` correlation with `contextvars` and a
strict `^[A-Za-z0-9._:-]{8,64}$` acceptance regex; structured access logging with
route *templates* (not raw paths, so no unbounded-cardinality labels); RFC 9457
`application/problem+json` handlers wired for StarletteHTTPException /
RequestValidationError / NewsLensAPIException / Exception; the ProblemDetails schema is
injected into OpenAPI for every operation; CORS restricted to four explicit localhost
origins with `expose_headers=[X-Request-ID]`; `SlidingWindowLimiter` with bounded memory
(512 clients, FIFO eviction); graceful-shutdown drain for in-flight refreshes.

### 6.1 Route inventory

| Method | Path | Auth | Notes |
|---|---|---|---|
| GET | `/api/v1/health` | none | liveness only |
| GET | `/api/v1/health/ready` | none | **503** when DB or model unavailable; `fact_checks_indexed` reported but non-gating |
| GET | `/api/v1/dashboard/summary` | none | real SQL aggregates; see D8 below |
| GET | `/api/v1/articles` | none | `page ≤ 100_000`, `page_size ≤ 100`, `sort_order` regex-constrained |
| GET | `/api/v1/articles/{id}` | none | 404 → `ARTICLE_NOT_FOUND` |
| POST | `/api/v1/articles` | **none** | writes to DB; no rate limit. Unbounded-list risk is low; inflation risk is real. |
| POST | `/api/v1/analysis` | none | ML + coverage + fact-check in one request |
| POST | `/api/v1/evidence/search` | none | BM25; see R1 |
| GET | `/api/v1/coverage/clusters` | none | cached |
| GET | `/api/v1/coverage/graph` | none | Cytoscape payload |
| GET | `/api/v1/coverage/investigation` | none | **new, uncommitted** |
| GET | `/api/v1/coverage/dossier` | none | **new, uncommitted** |
| GET | `/api/v1/ingestion/status` | none | returns raw `source_status` (see N3) |
| POST | `/api/v1/ingestion/refresh` | **see 8.1** | triggers all providers |
| GET | `/api/v1/integrations` | none | live-derived provider truth |
| GET | `/api/v1/integrations/status` | none | |
| GET | `/api/v1/integrations/{id}` | none | 404 → `PROVIDER_NOT_FOUND` |
| GET | `/api/v1/integrations/{id}/quota` | none | `quota_supported: false` for unmanaged providers — **no invented zeros** |
| POST | `/api/v1/integrations/{id}/test` | **required** (`verify_admin_access`) | bounded connectivity test, no ingestion |
| POST | `/api/v1/integrations/{id}/refresh` | **required** | single-flight per provider |

**API quality observations.** No route handler touches SQL directly — all access goes
through `NewsLensService`/`DatabaseManager`, so "database access in route handlers" is
**not** a defect here. Pagination exists everywhere it matters. Response payloads are
bounded (`/articles` ≤100, top stories hard-capped at 10, related coverage ≤10,
fact-checks ≤5). The 404/409/429 codes are stable and documented.

| # | Defect | Evidence |
|---|---|---|
| A1 | `is_syncing` is a hardcoded lie | `ingestion.py:73`: `is_syncing=False` always, despite `RefreshCoordinator.active_count()` being available. The UI can never show "sync in progress". |
| A2 | `last_sync_timestamp` computed across inactive rows | `ingestion.py:65-69` takes `max(last_refresh_at)` over *all* `source_status` rows including retired/ghost ones. |
| A3 | `feedback`/`summary` strings built from provider status | `ingestion.py:139-142` builds `"Status: {status}, Count: {n}"` — a stringly-typed payload parallel to the structured `provider_results`, which are discarded. |
| A4 | No API versioning strategy beyond the `/v1` prefix | Acceptable; flagging for completeness only. |
| A5 | `success` semantics conflated | `refresh.py:148`: `success=refresh_res.all_succeeded or (not refresh_res.all_failed)` — true even when *every* provider failed with a non-`success` status of any kind, because `all_failed` only checks `!= success`. Actually correct on inspection, but the double-negative is a reading hazard. |
| D8 | Dashboard metric mislabelled | `dashboard.py:73`: `fact_check_matches_count = len(service.retriever.records)` = **archive size (8)**, rendered in the UI as **"Fact-Check Matches"**. No match occurred. |

---

## 7. Frontend and UX Report

Six workspaces: Overview `/`, News Monitor `/news`, Analyze `/analyze`,
Evidence & Coverage `/evidence`, Methodology `/methodology`, Integrations `/integrations`
(plus a new theme context + `ThemeToggle`, uncommitted).

**Verified good:** every displayed number traces to a backend field — no mock arrays, no
hardcoded statistics (grep for `MOCK|mockData|fakeData|sampleClaims|SIMULATED` returns
only input `placeholder` attributes). `parseProblem()`/`getProblem()` centralize RFC 9457
parsing so components never interpret error bodies. `getErrorMessage` deliberately refuses
messages ≥300 chars. Badges are driven by backend `status_label` (operational / degraded /
rate_limited / disabled / retired / backlog / not_configured / configured_not_tested).
React Query provides real loading and retry states. Production build passes; TypeScript
`tsc -b` clean.

| # | Defect | Evidence |
|---|---|---|
| F1 | **Provider state cannot distinguish auth failure from outage** | `IntegrationsPage._normalize_state` consumes `ConnectionState`, but the *ingest* path (N5) never emits `auth_failed`, so a bad key renders as provider error. |
| F2 | "Stale" is the permanent state | All six working feeds show `degraded`/`Stale` because no scheduler refreshes them (§3.5). Visually indistinguishable from a real degradation event. |
| F3 | No "sync in progress" state | `is_syncing` is always false (A1). |
| F4 | Two dashboards disagree on NewsData | `/ingestion/status` payload says `disabled`; `/integrations` says `configured_not_tested` (N3). Different pages, different truth. |
| F5 | `provider_error` label has no badge case | Falls through to the generic red "Error" in `getStatusBadge`'s `default`. Acceptable but not intentional. |
| F6 | Evidence empty-state is under-specified | R1's four-way ambiguity surfaces as one "no matches" state. |
| F7 | Single 922 kB JS chunk (283 kB gzip) | `vite build` warns; no route-level `React.lazy`/manual chunks. Cytoscape + Recharts dominate. Real but non-blocking perf cost. |
| F8 | Accessibility not systematically verified | Semantic buttons/labels present; no audit performed (out of scope for a static read, and explicitly *not* claimed). |
| F9 | 4 oxlint warnings (`setState` inside effect) | `pnpm run lint` exits 0 with 4 warnings, including the canvas-mount fallback in Evidence & Coverage. |

**Honesty verdict for the UI layer: good.** The type system, error taxonomy, and
provider-state vocabulary are genuinely well designed. The failures are in the *data
feeding them*, not in the presentation.

---

## 8. Security Report

**Baseline tooling (executed):** `bandit -r src backend scripts -ll` → **0 Medium,
0 High**, 9 Low (one `#nosec B104` on the loopback block-list). `pip-audit` →
**no known vulnerabilities**. No secrets were read, printed, or copied; all credential
checks reported presence/length only. `.env` is git-ignored (it does not appear in
`git status`).

### 8.1 P0 — Unauthenticated privileged ingestion in production

```python
# backend/api/routes/ingestion.py:23-33
def _admin_gate(request: Request) -> bool:
    from backend.main import verify_admin_access, verify_ingestion_access

    if not bool(getattr(settings, "REQUIRE_ADMIN_AUTH_FOR_INGESTION", False)):
        return True  # ← unconditional bypass
    ...
```

`REQUIRE_ADMIN_AUTH_FOR_INGESTION` defaults to `False` (`src/config.py:100`) and is not
set in `.env`. Therefore `POST /api/v1/ingestion/refresh` — which fans out to 6 RSS
fetches **and** a GDELT call with up to 4 retries **and** writes to SQLite — is
reachable **without any credential, in every environment including `APP_ENV=production`**.
`enforce_rate_limit` is also skipped because it sits inside the same `if` flag check.

The authoritative policy in `backend/main.py:verify_admin_access` fails closed in
production, but this route never reaches it. Compare `routes/integrations.py:_authorize`,
which calls `verify_admin_access` unconditionally and *is* correctly protected.

**Impact:** unauthenticated outbound request amplification (provider-quota exhaustion on
a 50/day NewsData budget and a fragile GDELT quota), unbounded DB writes, and a
denial-of-service lever against the platform's own provider standing.
**Fix:** delete the fast-path `if` and always delegate to the centralized policy; keep
`REQUIRE_ADMIN_AUTH_FOR_INGESTION` only as an explicit *relaxation* that is itself
refused in production.

### 8.2 SSRF filter — real gaps, currently latent

`rss.py:_is_safe_redirect` blocks `localhost`, `127.0.0.1`, `0.0.0.0`, `::1`, `10.*`,
`192.168.*`, `169.254.*`. Gaps:

* **Userinfo bypass:** `http://evil.example@127.0.0.1/x` → `urlparse(...).netloc` is
  `evil.example@127.0.0.1`, `netloc.split(":")[0]` yields `evil.example@127.0.0.1`, which
  matches **none** of the block-list patterns; `requests` would connect to `127.0.0.1`.
* `172.16.0.0/12` (RFC 1918) not covered.
* `127.0.0.0/8` beyond `.1` not covered; `::ffff:127.0.0.1` not covered; `fc00::/7`,
  `fe80::/10` not covered.
* No DNS resolution check ⇒ a hostname resolving to a private address passes (DNS
  rebinding).
* Decimal/octal encodings (`http://2130706433/`) not normalized.

**Severity is currently P2, not P0, because the filter is not reachable from user input.**
Every call site passes either a registry constant (`IntegrationManager` looks the
provider up in `PROVIDER_REGISTRY` and uses `descriptor.endpoint_url`) or
`DEFAULT_INDIAN_FEEDS`. **No code path fetches `article.url`** — verified by grepping
every `requests.get` in `src/` and `backend/`: all targets are fixed endpoints. The
required property ("an article source URL must not automatically become a trusted URL for
unrestricted backend requests") therefore **holds today**. Harden the filter before any
user-supplied URL feature is introduced.

### 8.3 Other defensive observations

| Aspect | Verdict |
|---|---|
| Secret handling | `redact_secret()` (3-char prefix/suffix) and `sanitize_text()` (strips `key=`, `api-key=`, Bearer) exist and are used; `ProviderError._sanitize` strips paths and `key=`. No key is logged, returned, or placed in a frontend payload. **Good.** |
| Admin key comparison | `hmac.compare_digest`, `TypeError`-guarded for non-ASCII. **Correct.** |
| Feed parsing | `feedparser.parse(bytes)`; bozo detection; 5 MiB cap enforced *during* streaming; 4-redirect cap; scheme allow-list on initial URL **and** final URL. External entity expansion is not explicitly disabled — `defusedxml` is installed but unused, so the README's protection claim is false. |
| XML/HTML extraction | RSS summaries stripped with a regex (`re.sub(r"<[^>]+>")`) — adequate for plain-text snippets, but no structural sanitizer. |
| SQL injection | No string interpolation of user values anywhere; `LIKE` wildcards escaped; dynamic fragments are generated from a fixed allow-list and all values bound. **Clean.** |
| Response size limits | Feed bodies capped (5 MiB). API JSON responses are NOT read through a cap — `resp.json()` on GDELT/NewsData accepts whatever arrives, bounded only by `timeout`. Minor. |
| Timeouts | Every outbound call has one (RSS 10/10, GDELT 15, NewsData 12/8, Currents/Guardian/FactCheck similar). **Good.** |
| Filesystem | No user-controlled paths. `DB_PATH`/`FACT_CHECKS_PATH` from env. |
| CORS | Explicit origin list, `allow_credentials=True`. Correct pairing. |
| Secrets in repo | Gitleaks workflow runs only on `master`, while the default branch is `main` (`secrets.yml:5`) — **the scanner effectively never runs.** |

---

## 9. Testing Report

All commands run from the repository root with the project virtualenv
(`./.venv/Scripts/python.exe`), on Windows, 2026-11-07.

### 9.1 Executed results

| # | Command | Exit | Result |
|---|---|---|---|
| 1 | `python -m pytest tests/ -q` | **1** | **217 passed, 1 failed, 1 skipped** in 59.3 s (219 collected) |
| 2 | `python -m pytest tests/ -q -rs` | 1 | same; skip reason: `test_backend_validation.py:424` — `could not import 'psutil'` |
| 3 | `python -m ruff check .` | **0** | All checks passed |
| 4 | `python -m ruff format --check .` | **1** | **1 file would be reformatted, 120 already formatted** — `backend/api/routes/coverage.py` |
| 5 | `python -m mypy backend src` | **0** | Success: no issues in **49** source files |
| 6 | `python -m bandit -r src backend scripts -ll` | **0** | 0 High, 0 Medium, 9 Low (9,768 LOC) |
| 7 | `python -m pip_audit` | **0** | No known vulnerabilities |
| 8 | `pnpm run lint` (oxlint) | **0** | 4 warnings, 0 errors, 24 files |
| 9 | `pnpm run build` (`tsc -b && vite build`) | **0** | 2,151 modules; 922.41 kB JS / 283.37 kB gzip; chunk-size warning |
| 10 | `pnpm run test` (vitest) | **0** | **7 files, 16 tests passed** (4.95 s) |
| 11 | `PRAGMA quick_check` / `integrity_check` (read-only URI) | — | `ok` / `ok` |
| 12 | Migration state check (read-only) | — | 4 applied, none pending, no drift |

### 9.2 The single failure

```
FAILED tests/test_api_contract.py::test_openapi_artifact_is_current
assert ARTIFACT.read_text() == serialize(build_spec())
-  "additionalProperties": true,
+     "title": "Data",
```

`docs/openapi.json` is out of sync with the live app — a direct consequence of the
uncommitted changes to `backend/schemas/coverage.py` (+34/−…) and
`backend/api/routes/coverage.py` (+114) that added `/coverage/investigation` and
`/coverage/dossier`. This is the CI contract-drift gate doing exactly its job.
**Not repaired** — regenerating the artifact would modify a source file, which this audit
forbids.

### 9.3 The skipped test (silent coverage hole)

`tests/test_backend_validation.py:424` is skipped because `psutil` is absent from
`requirements-dev.txt`. A resource-leak / process-environment test is therefore not
running, and nothing in CI fails because of it. Either add `psutil` to dev requirements
or make the skip an explicit `xfail` with a tracked issue.

### 9.4 What IS covered (contra the blanket "missing tests" assumption)

Genuine coverage exists for: GDELT 429 + `Retry-After` + backoff + circuit breaker +
query cache (`test_gdelt_newsdata_hardening.py`); NewsData key-resolution hierarchy,
`BLOCKED` without key, 401/403 → `UNAUTHORIZED`, quota exhaustion, pagination tokens,
cycle-safe paging (`test_newsdata_ingestion.py`, 917 lines); provider failure isolation;
DB idempotency; single-flight 409s; multilingual provenance; top-story curation; API
contract and validation.

### 9.5 Genuine test gaps (each maps to a confirmed defect above)

| Gap | Would have caught |
|---|---|
| No test that `refresh_all()` includes NewsData | **N1** |
| No test that `GDELT_ENABLED=false` suppresses GDELT | **G2** |
| No test that the 9 extension feeds are fetched | §3.4 |
| No test unifying provider article IDs for one URL | §4.2 |
| No test asserting per-provider `new_items_inserted` | **D1** |
| No test that syndicated-only coverage is not called corroboration | **C1** |
| No test that `/ingestion/refresh` is denied in production | **8.1** |
| No test for 401/403 → `auth_failed` on the *ingest* path | **N5** |
| No network guard in `tests/conftest.py` | Any unmocked call can reach upstream live |
| No test for retriever-unavailable vs no-match distinction | **R1** |

### 9.6 Reproducibility caveats

* CI's `ruff format --check` and OpenAPI-drift steps **fail on the current tree**; a push
  of the working tree as-is breaks the quality gate.
* `pytest.ini` sets `pythonpath = .` but no `-p no:randomly`/seed control; test order is
  file-order deterministic today.
* No fixture blocks outbound sockets, so "mocked provider tests" and "live integration
  tests" are not structurally separated. Several tests patch `requests.get`; nothing
  prevents a future test from silently calling GDELT.

---

## 10. Technical Debt Report

Ranked by how much they raise the cost of the next five stages.

### 10.1 Dead, duplicate and contradictory modules

| Item | Verdict |
|---|---|
| `src/ingestion/policy.py` (60 lines) | **Duplicate configuration with no consumer.** Re-exported by `src/ingestion/__init__.py` only. Its values *contradict* what runs: `GDELT_DEFAULT_MAX_RETRIES=1` vs `config.GDELT_MAX_RETRIES=3`; `RSS_FEED_TIMEOUT_SECONDS=15` vs `rss.FEED_TIMEOUT_SECONDS=10`; `GDELT_DOC_ENDPOINT` duplicated in `gdelt.py`. |
| `src/ingestion/errors.py` (146 lines) | **Entirely unused second exception hierarchy.** `ProviderError`, `GdeltUnavailableError`, `FeedUnavailableError`, `RateLimitedError`, `EmptyResultError` — zero production call sites. `models.py` has a *third* (`ProviderError`, `ProviderRateLimitedError`, `ProviderTimeoutError`, `ProviderInvalidResponseError`) — also zero call sites. Two dead hierarchies, plus `ProviderFetchResult.status` strings that carry the real semantics. |
| `generate_article_id()`, `detect_text_language()` | Production-dead, test-live. Tests assert a contract the adapters ignore (§4.2). |
| `research/experimental/*` (6 files) | Excluded from ruff and pytest; unversioned; referenced by no import. |
| `fact_check_claims` table | Provisioned, indexed, empty, unwritten. |
| `docs/` (~30 files) | `MASTER_DOCUMENTATION_*`, `FINAL_SYSTEM_*` (×3), `PHASE1..4`, `REMEDIATION_PROGRESS`, `REMAINING_DEFECTS`, `COMPREHENSIVE_ISSUE_REGISTER`, `VERIFIED_FEATURE_MATRIX`… overlapping, mutually stale, and partly contradicted by this audit. `MASTER_DOCUMENTATION_SOURCE_MAP.md` exists to reconcile documents that keep diverging. |
| `data/newslens.db.{bak,backup,phase1.bak,phase2.bak,pre_remediation.bak}` | 5 unversioned snapshots; only `.backup` is documented. |

### 10.2 Structural weaknesses

1. **No provider abstraction.** Five parallel `if provider_id ==` blocks in
   `IntegrationManager.refresh_provider()` (~200 lines) plus six independently-implemented
   retry/throttle/error-mapping schemes.
2. **Six sources of truth for the same configuration.** `src/config.py`,
   `src/ingestion/policy.py`, `src/ingestion/registry.py` (`env_enabled_name`),
   adapter-local constants, `.env`, `.env.example` — with actual drift (see 10.1).
3. **Three mutually inconsistent orchestration paths**: `NewsLensService.refresh_all()`
   (excludes NewsData), `POST /ingestion/refresh` (per-type), and
   `IntegrationManager.refresh_provider()` (per-provider, different auth, different
   telemetry, different `new_items_inserted` semantics).
4. **Oversized modules** — `src/storage/database.py` (1,159), `EvidenceCoveragePage.tsx`
   (1,029), `src/services/news_service.py` (875), `src/ingestion/newsdata.py` (808).
   `news_service.py` carries ingestion, querying, clustering, export, provenance and
   dashboard curation in one class (no circular imports detected, but high fan-out).
5. **Process-local state presented as system-wide**: GDELT limiter/circuit/cache,
   NewsData throttle, `RefreshCoordinator`, `SlidingWindowLimiter`, cluster cache. Under
   `vercel.json`'s serverless model, none of these are shared.
6. **Type-safety boundary is Python-only and non-strict.** `mypy` passes with
   `check_untyped_defs=false` and `ignore_missing_imports=true`; the frontend's
   `types/api.ts` (355 lines) is kept in sync by a *script*
   (`check_frontend_contract.py`), not by code generation. Good mitigation, weak
   guarantee.

---

## 11. Prioritized Remediation Backlog

> No item below was implemented. Each carries the verification method the next stage must use.

### P0 — Critical

| ID | Category | Description | Evidence | Files / symbols | Impact | Root cause | Recommended fix | Depends on | Verification | Regression risk |
|---|---|---|---|---|---|---|---|---|---|---|
| **P0-1** | Security / AuthZ | `POST /api/v1/ingestion/refresh` is unauthenticated in **every** environment, including production | `_admin_gate` returns `True` when `REQUIRE_ADMIN_AUTH_FOR_INGESTION` is false (default, unset in `.env`) | `backend/api/routes/ingestion.py:23-33, 84-90`; `src/config.py:100` | Anyone reachable can force 6 RSS + GDELT(4 retries) + NewsData calls and DB writes; quota exhaustion; provider standing damage | Flag used as an *enabling* switch instead of a *relaxation* | Always call `verify_admin_access`; allow bypass only in non-production **and** loopback; add a test asserting 401/503 in `APP_ENV=production` | none | `pytest -k ingestion_auth`; manual `curl -X POST` with `APP_ENV=production` → 401 | Low (existing dev UX preserved by loopback rule) |

### P1 — High

| ID | Category | Description | Evidence | Files / symbols | Impact | Root cause | Recommended fix | Depends on | Verification | Regression risk |
|---|---|---|---|---|---|---|---|---|---|---|
| **P1-1** | Ingestion | GDELT has never succeeded; a single cold request returns 429 after 10.27 s; adapter retries 4× and worsens it | Live probe; `source_status` 429 w/ `last_successful_refresh_at=NULL`; 0 gdelt rows | `src/ingestion/gdelt.py:170-330` | Core discovery provider contributes nothing; burns time in the request thread (~34 s worst case) | 429 treated as transient/client-local | Stop retrying 429; treat it as a durable provider-level cooldown with persistent state; surface `rate_limited` + next-eligible-time in the UI; investigate egress/query variant **once** out-of-band | P2-4 (persistent ledger) | One probe after cooldown; `pytest -k gdelt_429` asserting **1** upstream call | Medium (behaviour change is intentional) |
| **P1-2** | Ingestion | "Refresh All" can never ingest NewsData.io | `should_refresh_newsdata` requires a non-None `newsdata_query`; route passes none | `src/services/news_service.py:207-215`; `backend/api/routes/ingestion.py:118-119` | A healthy provider (verified 200) contributes 0 articles; product promise unmet | Parameter defaulting instead of capability-driven orchestration | Drive inclusion from provider state (`is_configured and is_enabled`) + explicit profile list, not from a query argument | P1-5 | `pytest` asserting NewsData future submitted when configured | Low |
| **P1-3** | Data integrity | Same URL stored twice across providers (`gdelt_`/`rss_` prefixes vs bare hash) | ID derivation in 5 adapters; `generate_article_id` unused by all | `gdelt.py:494`, `rss.py:405`, `newsdata.py:633`, `currents.py:353`, `guardian.py:350`, `models.py:149` | Duplicate rows inflate coverage/publisher counts; violates the anti-syndication principle at the identity layer | Per-adapter ID invention | Route every adapter through one `generate_article_id()`; add a `url` uniqueness constraint **in a new migration** (not in stage 2 without the P1-4 backfill plan) | P1-4 | Insert one URL via two adapters → exactly 1 row, 2 `article_discoveries` | **High** — needs a dedup/backfill plan for 1,385 existing rows |
| **P1-4** | Data integrity | `publisher` is last-writer-wins on ID collision | `ON CONFLICT ... publisher=excluded.publisher` | `src/storage/database.py:196-232` | Publisher attribution can silently flip | Upsert updates mutable identity fields | Separate mutable content fields from immutable provenance; record per-provider publisher in `article_discoveries` | P1-3 | Upsert same ID twice with different publishers → assert provenance preserved | Medium |
| **P1-5** | Ingestion | 9 registered/enabled RSS providers unreachable by `fetch_all()` | `get_active_rss_feeds()` called without `include_extensions=True`; all 9 have `last_attempt_at=NULL` | `src/ingestion/rss.py:85-101`; `registry.py:404-425` | PIB, ABP (4 languages), Amar Ujala advertised but absent; multilingual claim is hollow | Backward-compat default parameter leaking into production path | Add an explicit `include_extensions` config; wire `PIB_ENABLED`/`ABP_*`/`AMAR_UJALA_*` to actual fetching | none | `pytest` asserting 15 feeds in `fetch_all`; live smoke per feed | Medium (adds outbound volume) |
| **P1-6** | Evidence integrity | "Corroborating coverage detected across N publishers" counts syndicated copies | `unique_publishers` computed over **all** related items | `backend/api/routes/analysis.py:52-56, 96-103` | Directly violates non-negotiable principle #1; may mislead a journalist | Publisher count conflated with independence | Count only `independent_items`; if syndicated items exist, state them separately and never use the word "corroborating" | none | Unit test: 1 independent + 5 verbatim → recommendation must not claim corroboration | Low |
| **P1-7** | Telemetry | Per-provider `new_items_inserted` is the batch total replicated to every provider | `payload.setdefault("new_items_inserted", inserted_count)`; all 6 rows = 81 | `src/storage/database.py:385-388`; `news_service.py:60-98` | Provider productivity is unmeasurable; dashboards imply 486 inserts where 81 occurred | Batch-level counter leaking into row-level telemetry | Attribute insert counts per provider before writing status rows (or record `NULL` honestly) | P1-3 | Insert 10 articles across 2 providers → each row reports its own count | Low |

### P2 — Medium

| ID | Category | Description | Files | User impact | Recommended fix | Verification |
|---|---|---|---|---|---|---|
| P2-1 | Operations | **No scheduler exists** — every provider ages into `degraded` after 24 h | (absent) | Permanent "Stale" badges; data frozen at 2026-11-02 | Add a single in-process scheduler or external cron hitting an authenticated refresh endpoint; keep it opt-in | Restart app, wait past TTL, assert status transitions without manual clicks |
| P2-2 | Observability | `is_syncing` hardcoded `False` | `ingestion.py:73` | No in-progress feedback; user double-clicks | Return `RefreshCoordinator.active_count() > 0` | Test during a slow mocked refresh |
| P2-3 | Reliability | Limiter/circuit/single-flight/throttle are process-local | `gdelt.py:47-52`, `newsdata.py:196`, `main.py:299`, `main.py:210` | Multi-worker/serverless deployments can burst upstream | Persist the limiter window + circuit expiry in SQLite (reuse `provider_request_log`); document single-instance constraint | Two-process test asserting shared cooldown |
| P2-4 | Observability | `provider_request_log` is written only for newsdata/currents/guardian | `migrations.py:002` | No GDELT attempt history; cooldown unknowable after restart | Extend the ledger to every provider | Assert rows after a mocked GDELT call |
| P2-5 | Correctness | 401/403 → `provider_unavailable` on the ingest path | `newsdata.py:531-537` | Invalid key looks like an outage | Add `STATUS_AUTH_FAILED` to the taxonomy; map to `ConnectionState.AUTH_FAILED` | Mock 401 → assert `auth_failed` in the badge |
| P2-6 | Performance | `_throttle()` sleeps while holding the class lock | `gdelt.py:119-131` | Serializes all GDELT work; stalls unrelated threads up to 5 s | Compute the deadline under the lock, sleep outside it | Concurrency test: 3 threads, assert wall time < 3× interval |
| P2-7 | Validation | NewsData `q` validated at 512 chars; provider limit is 100 | `newsdata.py:143-160` | 101–512-char queries fail upstream instead of locally | Set `max_length=100`; cite the provider rule in a comment | Boundary test at 100/101 |
| P2-8 | Security | SSRF filter gaps (userinfo@, 172.16/12, 127/8, IPv6, DNS rebinding) | `rss.py:127-153` | Latent — no user-controlled URL reaches it today | Resolve and validate the final peer IP; reject userinfo; use `ipaddress` for all private ranges | Unit tests per bypass vector |
| P2-9 | Security | Gitleaks runs only on `master`; default branch is `main` | `.github/workflows/secrets.yml:5` | Secret scanning effectively disabled | Add `main` to the trigger | Workflow dry-run on a PR |
| P2-10 | Configuration | `policy.py` contradicts `config.py`/`rss.py`; no consumer | `policy.py` | Future edits will read the wrong constant | Delete or make it the single source and re-point adapters | grep: zero duplicate constants |
| P2-11 | Testing | No network guard in `conftest.py` | `tests/conftest.py` | A test can silently hit GDELT/NewsData | Autouse socket-block fixture with explicit opt-out marker | Full suite passes with sockets blocked |
| P2-12 | Testing | `psutil` skip silently disables a test | `tests/test_backend_validation.py:424` | Coverage hole invisible in CI | Add `psutil` to `requirements-dev.txt` | Test runs, not skipped |
| P2-13 | CI | Current tree fails two CI gates | `coverage.py` formatting; `docs/openapi.json` | The working tree cannot be merged green | `ruff format backend/api/routes/coverage.py`; `python scripts/export_openapi.py` | Both gates exit 0 |
| P2-14 | Data hygiene | Ghost provider row `GDELT: India economy` (`is_active=1`) | `source_status` | Inflates `total_configured_sources`; wrong last-sync | Deactivate/migrate in a new migration | `/ingestion/status` shows 10 sources |
| P2-15 | Evidence | Retriever returns `[]` for both "no match" and "index unavailable" | `fact_check.py:96-140`; `evidence.py` | Misleading empty state | Return an explicit `retrieval_status` field | Test with a missing corpus file |
| P2-16 | UX | `fact_check_matches_count` = archive size, labelled "Fact-Check Matches" | `dashboard.py:73`; `DashboardPage.tsx:148-157` | Implies 8 matches occurred | Rename to `fact_check_index_size` / relabel "Fact-Checks Indexed" | Contract + frontend test |
| P2-17 | Performance | 922 kB single JS chunk | `vite.config.ts` | Slow first load on mobile | Route-level `lazy()` + manual chunks for Cytoscape/Recharts | Build warns no more; measure LCP |

### P3 — Low

| ID | Description | Files |
|---|---|---|
| P3-1 | Uncertainty band documented as 0.35–0.65, actually 0.425–0.575 | `README.md`; `predict.py:214` |
| P3-2 | `decision_threshold` synthesized (always 0.5) | `analysis.py:145` |
| P3-3 | Two dead exception hierarchies (9 classes, 0 call sites) | `errors.py`; `models.py` |
| P3-4 | `generate_article_id`/`detect_text_language` test-only | `models.py:109,149` |
| P3-5 | `empty_or_failed` status outside the taxonomy | `source_status` row |
| P3-6 | `httpx`/`defusedxml` declared-and-installed-but-unused; README claims them | `requirements.txt`; `README.md` |
| P3-7 | README references a non-existent `scripts/run_all_checks.py` | `README.md` |
| P3-8 | `no_results` labelled `configured_not_tested` | `integration_service.py:90-125` |
| P3-9 | 4 oxlint `setState`-in-effect warnings | `EvidenceCoveragePage.tsx` |
| P3-10 | ~30 overlapping stale audit docs | `docs/**` |
| P3-11 | 5 unversioned DB snapshots in `data/` | `data/*.bak` |
| P3-12 | Free tier's 12-hour delay not disclosed next to "near-real-time" | `README.md`; UI |
| P3-13 | GDELT cache returns stale `last_attempt_at` | `gdelt.py:172-188` |
| P3-14 | Clustering is title-only, single-linkage, O(n²), unpersisted | `deduplication.py` |

---

## 12. Sequential Upgrade Strategy

Recommended order, with the reasoning that made it the order.

**Stage 2 — Ingestion correctness and provider contract (P0-1, P1-1, P1-2, P1-5, P2-1…P2-7).**
This must come first because *every* downstream capability (coverage, evidence,
clustering, dashboard) presently operates on a single-provider dataset that is five days
stale. Concretely, in this order:
1. P0-1 authorization (small, isolated, unblocks safe deployed testing).
2. A `ProviderAdapter` protocol + one orchestration path; retire the three parallel
   refresh paths.
3. Fix P1-2, P1-5 (make the registry actually drive fetching), then P1-1 (stop retrying
   429; make cooldown durable).
4. P2-1 scheduler, P2-2/P2-4/P2-5 observability, P2-3 constraints documented.
   5. Restore green CI (P2-13) before merging anything.

**Stage 3 — Article identity and provenance (P1-3, P1-4, P1-7, P2-14).**
Depends on Stage 2 because deduplicating identities is much cheaper once only one
orchestration path writes rows, and it requires a *backfill plan* for 1,385 existing
records. Add the `url` uniqueness constraint in a **new** migration only after the
backfill is verified against a copy of the real database.

**Stage 4 — Evidence semantics (P1-6, P2-15, P2-16, R1–R4, C1–C4).**
Only meaningful once multi-provider coverage exists. Fix the synthetic corroboration
claim first — it is a correctness/ethics issue, not a UI issue — then separate
"no match" from "index unavailable", then consider persisting clusters and wire
`fact_check_claims` to the Google Fact Check provider.

**Stage 5 — Frontend truth alignment (F1–F6) and performance (P2-17).**
Deliberately last: the frontend is the *healthiest* layer and its defects are almost all
consequences of backend ambiguity. Fixing the backend first avoids painting a UI over
data that is about to change shape.

**Explicitly NOT recommended now:** semantic/vector retrieval (the 8-record corpus and
even a 10⁵-record corpus do not justify a vector DB; a library-level dense index is
enough), microservices, Redis, Kafka, Kubernetes, or any paid infrastructure. The
project's actual bottleneck is one unauthenticated endpoint, one excluded provider, one
blocked provider, and one missing scheduler. None of those need new infrastructure.

---

## 13. Baseline Metrics

Measured 2026-11-07. Nothing here is estimated; unavailable values are marked
**not measurable**.

| Metric | Value | Source |
|---|---|---|
| Registered providers | **23** | `len(PROVIDER_REGISTRY)` |
| Active provider descriptors | **20** | `get_active_providers(include_extensions=True)` |
| Reported enabled (active ∧ enabled) | **19** | `IntegrationManager` |
| **Operationally verified providers** | **0** | 0 reported `operational`; 6 last succeeded 5 days ago (stale); GDELT 429; rest never attempted |
| Providers never attempted | **14** | `last_attempt_at IS NULL` |
| RSS feeds fetched by `fetch_all()` | **6** of 15 registered | `rss.py:85-101` |
| Articles stored | **1,385** | `SELECT COUNT(*) FROM articles` |
| — by origin | rss **1,380**, manual **5**, gdelt **0**, newsdata **0**, currents **0**, guardian **0** | SQL group-by |
| Discovery provenance events | **2,012** | `article_discoveries` |
| Provider request ledger entries | **0** | `provider_request_log` |
| Fact-check claim rows | **0** | `fact_check_claims` |
| Fact-check corpus (JSON) | **8** records | `data/fact_checks.json` |
| Database integrity | `ok` (quick_check) / `ok` (integrity_check) | read-only URI |
| Journal mode | `wal` | `PRAGMA journal_mode` |
| Migrations applied / pending | **4 / 0** | `schema_migrations` |
| DB size | 2,150,400 bytes | filesystem |
| Backend tests | **219 collected** — 217 passed, 1 failed, 1 skipped | `pytest tests/ -q` (exit 1) |
| Frontend tests | **16 passed** / 7 files | `pnpm run test` (exit 0) |
| Ruff lint | **pass** (exit 0) | `ruff check .` |
| Ruff format | **fail** — 1 file (exit 1) | `ruff format --check .` |
| mypy | **pass** — 49 files, 0 issues | `mypy backend src` |
| Production build | **pass** — 2,151 modules, 922.41 kB JS (283.37 kB gzip) | `pnpm run build` |
| oxlint | **pass with 4 warnings** | `pnpm run lint` |
| Security scan (bandit) | **0 High, 0 Medium, 9 Low** | `bandit -r src backend scripts -ll` |
| Dependency audit | **no known vulnerabilities** | `pip-audit` |
| OpenAPI contract drift | **drift present** | `test_openapi_artifact_is_current` fails |
| GDELT live outcome | **HTTP 429** after 10,266 ms, 0 items, 1 request | live probe |
| GDELT last success | **never** (`last_successful_refresh_at = NULL`) | `source_status` |
| NewsData live outcome | **HTTP 200**, authenticated, 96,543 total results, 1,636 ms | live probe |
| NewsData last stored article | **never** (0 rows) | `articles` |
| Ingestion error rate | **not measurable** — no attempt-history table; only latest snapshot per provider | `source_status` design |
| Test coverage (%) | **not measured** — no `pytest-cov` in dev requirements | — |
| Frontend bundle count | 1 JS + 1 CSS chunk | `vite build` output |

---

## Appendix A — Audit method and constraints honoured

**Inspected:** all 9 routers, all 9 schema modules, `main.py`, `dependencies.py`,
`config.py` (×2), every `src/ingestion/*` module, `src/services/*`, `src/storage/*`,
`src/ml/*`, `src/retrieval/*`, `src/processing/*`, `src/models.py`, `src/preprocessing/`,
all 6 frontend pages, `api.ts`, `types/api.ts`, both CI workflows, `vercel.json`,
`pyproject.toml`, `pytest.ini`, `requirements*.txt`, `.env.example`, `README.md`,
`data/liar/PROVENANCE.md`, `models/evaluation_metrics.json`, and the test suite structure.

**Constraints honoured:**
* No application source, schema, dependency, or `.env` file modified.
* No commit, push, or deploy.
* No API key printed, logged, or copied — credential checks reported presence/length only.
* Exactly **one** live request per external provider (GDELT, NewsData.io); no NewsData
  ingest cycle was run, so no credits were consumed beyond the 1-credit diagnostic call.
* The real database was opened with `file:...?mode=ro` URI to avoid triggering
  `DatabaseManager.__init__` (which would run migrations and rewrite the file).
* All existing uncommitted work preserved.
* One new file created, at the permitted path.

**Not verified (see Appendix B).**

## Appendix B — Blockers and unverifiable items

| Item | Reason |
|---|---|
| Whether GDELT's 429 is per-IP, per-network, or global | Requires repeated upstream probing, which the audit rules forbid. One request is insufficient to separate these hypotheses. |
| Whether a GDELT query variant would be accepted | Same constraint. |
| Live NewsData **ingest** (`fetch_profile`) end-to-end | Would consume real credits and write to the datastore. Only the 1-credit diagnostic path was exercised. |
| Live RSS re-ingestion | Would mutate `data/newslens.db`. Existing telemetry from 2026-11-02 was used instead. |
| Test coverage percentage | `pytest-cov` is not installed and installing it would modify the environment. |
| Accessibility / responsive layout / visual binding | Requires rendering. No browser session was opened, and per the audit scope no visual claims are made. |
| `psutil`-dependent test | Dependency missing; the test skipped rather than ran. |
| Frontend behaviour under a live backend | Not exercised; this is a static read of components plus the existing Vitest suite. |
| Whether `NEWSDATA_API_KEY` was rotated between 2026-11-01 and 2026-11-02 | Only the `.env` mtime (2026-11-02T10:43:27) and the failure timestamp are known; the causal inference is strong but not certain. |
| Historical accuracy of prior AI-generated reports | Deliberately not trusted; every claim in this document traces to a file, a query result, or a command output. |
