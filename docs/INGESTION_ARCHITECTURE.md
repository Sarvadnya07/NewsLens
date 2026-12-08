# NewsLens Ingestion Architecture

> See the implementation record at [docs/audits/INGESTION_RELIABILITY_REPORT.md](audits/INGESTION_RELIABILITY_REPORT.md).

This document describes the ingestion subsystem built in Prompt 02 of the NewsLens engineering programme. It supersedes the historical "providers patch code in-place" model. The new model separates concerns: transport, provider-specific request policy, rate control, deduplication, persistence and orchestration talk to one another through typed contracts rather than by each adapter reaching into the database or the HTTP session directly.

## 1. Layered flow

```
Provider registry                     SQLite-backed runtime state
        |                                        |
        v                                        v
Ingestion orchestrator <----- configurable per-provider request policy
        |
        +-----------------------+
        |                       |
        v                       v
GDELT adapter           NewsData adapter
        |                       |
        v                       v
Provider-specific rate control (RateGate / provider_runtime_state)
        |                       |
        +-----------+-----------+
                    |
                    v
             HTTP transport (pooled session + validation seam)
                    |
                    v
          Response validation (bounded read, content-type, schema)
                    |
                    v
          Provider normalization (per-adapter field mapping)
                    |
                    v
         Canonical article model (NormalizedArticle)
                    |
                    v
       Deduplication + upserts (idempotent, provenance-preserving)
                    |
                    v
              SQLite
                    |
                    v
        Provider telemetry (execution, quota, circuit, cooldown)
                    |
                    v
              FastAPI
                    |
                    v
          NewsLens frontend
```

RSS is fed through the same transport, persistence and observability path; feed-specific behavior (per-feed language, conditional requests, feed-level isolation, all-feeds fetch) is expressed at the RSS adapter layer rather than by forcing it through a profile model that does not fit RSS.

## 2. Module map

### `src/ingestion/registry.py`

The single source of truth for which providers exist, their endpoints, authentication requirements, whether they are enabled by environment variable, and which RSS feeds are active.

- `get_active_rss_feeds()` returns the six national English feeds.
- `get_active_rss_feeds(include_extensions=True)` returns all fifteen active feeds: the six national feeds, plus PIB (English/Hindi/Marathi), ABP (English/Hindi/Marathi/Bengali) and Amar Ujala (Breaking/UP).
- API providers (GDELT, NewsData.io) expose their descriptor alongside the RSS feeds.

Adding a feed is a registry change. It does not change the fetch client.

### `src/ingestion/contracts.py`

The vocabulary shared by adapters, orchestrator, persistence and the API. Nothing here performs I/O. It exists so that an ingestion run is never summarised by a bare `success: bool`.

- `RunStatus` — `QUEUED`, `RUNNING`, `SUCCESS`, `SUCCESS_EMPTY`, `PARTIAL_SUCCESS`, `FAILED`, `CANCELLED`, `INTERRUPTED`.
- `ERROR_CATEGORIES` — the stable, user-facing error categories persisted in telemetry and returned by the API.
- `error_category_for_status(status)` — deterministic map from a provider status constant to a category.
- `Status sets` — `ANSWERED_STATUSES`, `FAILURE_STATUSES`, `REJECTED_STATUSES`, `UNCONTACTED_STATUSES`.
- `PersistenceResult` — outcome of persisting one batch: `inserted`, `updated`, `duplicates`, `invalid_records`, `execution_id`, `errors`. A `no_results` fetch returns an empty-but-valid result, not an exception.
- `ProviderRunResult` — one provider's result within an execution: `source_id`, `source_name`, `status`, `items_count`, `inserted`, `updated`, `duplicates`, `invalid_records`, `failed_pages`, `partial`, `error_message`, `http_status`, `duration_ms`, `requests_issued`, `retry_after_seconds`, `cooldown_remaining_seconds`.
- `IngestionExecution` — the whole run: `execution_id`, `scope`, `trigger`, `status`, `provider_results`, `started_at`, `completed_at`, `duration_ms`.

### `src/ingestion/models.py`

- The provider status taxonomy: `STATUS_SUCCESS`, `STATUS_NO_RESULTS`, `STATUS_RATE_LIMITED`, `STATUS_QUOTA_EXCEEDED`, `STATUS_TIMEOUT`, `STATUS_PROVIDER_UNAVAILABLE`, `STATUS_INVALID_RESPONSE`, `STATUS_AUTH_FAILED`, `STATUS_FORBIDDEN`, `STATUS_INVALID_REQUEST`, `STATUS_CANCELLED`, `STATUS_CIRCUIT_OPEN`, `STATUS_DISABLED`, `STATUS_NOT_ATTEMPTED`.
- `ProviderFetchResult` — the per-fetch outcome with fields that distinguish received/accepted/inserted/updated/duplicates/invalid/failed pages/requests/retries/partial/invalid_records/duplicate_records/updated_records/from_cache/cooldown_remaining_seconds/retry_after_seconds.
- `RefreshResult` — the service-layer summary enriched with `updated_stored`, `duplicates_seen`, `execution_id`, `status`, `message`.
- `NormalizedArticle` lives in `src.models`; the model module re-exports the provider-facing fields used by adapters.

### `src/ingestion/transport.py`

A single pooled `requests.Session` (`max_retries=0`; retry policy belongs to adapters) is the shared transport for all ingestion callers. It exposes:

- `get`/`post` returning a `requests.Response`-shaped object, used as the seam that tests patch with `@patch("src.ingestion.transport.get")` so that adapter tests never perform a real request.
- `timeout_tuple` (connect/read/write).
- `read_bounded_json` / `_bounded_body` — size-bounded body reads so a provider or feed cannot blow up the process by returning a huge payload.
- `content_type_of` — media type inspection without leaking parameters.
- `header_value` / `parse_retry_after` — structured header access and `Retry-After` parsing, with safe handling for missing/malformed values.
- `sanitize_url` — used before any URL reaches the client.
- `HeaderFilter` — filters sensitive headers from logs and error surfaces.

### `src/ingestion/rate_limit.py`

`RateGate` provides the durable request pacing. It operates two tiers:

- **Process-local decision when constructed without a `db`** — used by legacy tests and by single-process spots that do not need cross-process coordination.
- **SQLite-backed `provider_runtime_state` when `db` is supplied** — the durable source for the cooldown, circuit state and last-request timestamp, accessed under `BEGIN IMMEDIATE` so multiple worker processes can share it without races.

Its public surface:

- `snapshot()` — current state.
- `acquire(attempt, max_wait)` → `GateDecision` with `allowed`, `wait_seconds`, `reason`.
- `record_outcome(status, retry_after)` — records the result after a request.
- `trip(cooldown_seconds, reason)`, `reset()`, `is_open()`.
- `increment_failures()` and `_next_cooldown()` implement escalation with jitter; repeated failures lengthen the cooldown up to a bounded maximum and eventually open the circuit.

### `src/ingestion/gdelt.py` — `GdeltClient`

Centralized GDELT rate control, holding an instance of `RateGate` keyed to `GDELT_ID`. Its behaviour:

- Elaborate request construction is replaced by the HTTP client's parameter encoding. Mode, format, query, timespan, sourcecountry, sourcelang, maxrecords and sorting are expressed as typed parameters, not string concatenation.
- Request limits are validated client-side: a caller's `max_records` is bounded by `GDELT_MAX_RECORDS`/`GDELT_DEFAULT_MAX_RECORDS` and never sent unbounded.
- HTTP 429 is retried **only** when a usable `Retry-After` is supplied (bounded by `GDELT_MAX_COOLDOWN_SECONDS`); otherwise no retry occurs and the cooldown is tripped immediately. This matches the audit finding and `test_gdelt_rate_limiting_retry_after_respected`.
- Response structure is validated before normalization: missing `articles`, a non-list `articles`, a malformed body and a wrong content type all produce explicit failure statuses, never a silent empty result.
- One bounded request per profile per refresh cycle; nested retry loops that multiply request counts are avoided.
- Language codes and article normalization are explicit; no `gdelt_` id prefix is used (identity is derived from the canonical URL and language).
- Class-level `reset_circuit`, `is_circuit_open` and `trip_circuit` are preserved for direct inspection/hardening, and `telemetry()` is exposed for diagnostics.
- `GDELT_ENABLED` gates a disabled client into `STATUS_DISABLED` instead of crashing.

### `src/ingestion/newsdata.py` — `NewsDataClient`

Transport seam, per-profile pagination with repeated-cursor detection and bounded pages, honest error classification, and safe json parsing.

- `q` parameter length is capped at 100; overly long or provider-unsupported filter strings are rejected before the request.
- Authentication is header-based (`X-ACCESS-KEY`); empty/whitespace-only keys produce a clear disabled state.
- Three discovery profiles are preserved but semantically correct:
  - `india_publishers` — publishers in India (`country=in`).
  - `global_latest` — international discovery without country restriction.
  - `india_global_coverage` — global newsrooms covering India (`q=India`).
- Dimensions stay separate: publisher country, publisher identity, story geography, topic/category, language and the ingestion provider are not conflated. `country=in` is retained only as a publication-country filter; classification of whether a story concerns India is left to downstream work.
- Pagination stops on an empty page in the "next cursor present" path, never loops unbounded, and detects repeated cursors so a stuck pagination cursor cannot issue repeated identical requests.
- Partial pagination: if a later page fails, earlier pages keep their results and `pages_completed`/`failed_pages`/`partial` reflect reality. The run never claims to be complete.
- Error classification separates authentication failure (`401` → `auth_failed`), permission failure (`403` → `forbidden`), invalid request (`400`/`422`), rate limiting, quota exhaustion (detected from response body patterns via `_looks_like_quota_exhaustion`), server error (`5xx`), timeout, network error and invalid response. A provider error message is extracted via `_provider_error_message` and then sanitized.
- `_safe_json` surface parses responses without swallowing decode errors into a fake empty result.

### `src/ingestion/rss.py` — `RSSFetchClient`

Fetches all active feeds with per-feed isolation.

- A single configured feed list (15 feeds via `get_active_rss_feeds(include_extensions=True)`) is fetched exhaustively; one broken feed does not block the others. A `ThreadPoolExecutor` isolates fetches.
- The existing SSRF protection is preserved and strengthened: userinfo is stripped, and resolved IP addresses in private/loopback/link-local ranges are rejected. Redirects are re-validated hop by hop.
- Conditional requests use ETag/Last-Modified so unchanged feeds are honoured with a `304` rather than re-downloaded and re-parsed.
- Content-type validation rejects HTML masquerading as a feed.
- Each feed keeps its own language (from the registry) and its own outcome.
- Per-feed results are returned (status, count, url, duration, error) so the API summary can name individual feeds instead of collapsing them into a single RSS aggregate.

### `src/ingestion/orchestrator.py` — `IngestionOrchestrator`

Owns lifecycle only; adapters keep their fetch+persist responsibility.

- `ProviderJob(source_id, source_name, provider_name, source_type, source_config, enabled, fetch, is_configured)` is the job unit.
- `refresh_all` builds `ProviderJob`s for the enabled profiles/feeds; per-feed RSS detail is merged back into the API summary so individual feeds are visible.
- State machine: `QUEUED` → `RUNNING` → `PARTIAL_SUCCESS`/`SUCCESS`/`SUCCESS_EMPTY`/`FAILED`/`CANCELLED`.
- Duplicate refresh prevention: the orchestrator claims an ingestion run in the database (`claim_ingestion_run` under a stale-after window). A second concurrent attempt raises `IngestionAlreadyRunning` and the API returns `409`.
- Cancellation is opt-in via `cancel()` / `cancelled()`; a cancelled run is never marked successful.
- `_to_run_result` promotes a provider that raised an exception to `attempted=True` so the run cannot be summarised as successful when a provider was contacted and failed.
- `_append_unattempted` records providers that were included but never attempted (disabled, missing credential) with honest status.
- Interrupted runs that were left `RUNNING` at process exit are detected at next startup by `mark_interrupted_runs()` and never displayed as successful.

### `src/storage/migrations.py` — migration 005

Adds the durable state tables behind rate control, telemetry and execution history:

- `idx_articles_url` — plain index on `articles.url` (no UNIQUE constraint; identity is `(canonical URL, language)`, enforced transactionally, because `tests/test_multilingual_provenance.py` requires three rows sharing one URL for en/hi/mr).
- `idx_articles_source_ingested` — index supporting ingestion-range queries.
- `ingestion_runs` — persisted executions with `execution_id`, `scope`, `trigger`, `status`, `message`, `started_at`, `completed_at`, `duration_ms`, `total_inserted`, `total_updated`, `total_duplicates`, `total_articles`, `provider_results`.
- `provider_runtime_state` — per-provider cooldown, circuit state, failure count, last request time, min interval. The shared ground truth for cross-process gating.
- `provider_feed_cache` — RSS conditional-request cache (ETag/Last-Modified) per feed URL, restoring the prior ETag behaviour in a structured table.
- `provider_request_log` — per-request audit with `execution_id`, `page_number`, `retry_count` and `quota_remaining_reported` columns so usage can be attributed to a run and a page and so provider-reported quota is recorded as reported, not derived.
- Schema changes are additive and idempotent (`IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`).

### `src/storage/database.py` — `DatabaseManager`

Persistence and durable-state access:

- `_persist_article`, `_resolve_article_identity`, `_provider_id_for`, `_persist_batch` (batch article write + counting, with one bad record failing its own `try` and not sinking the batch) and `upsert_articles_detailed`.
- Identity is `(canonical URL, language)`, resolved transactionally so a provider that discovers the same story as another does not create an unbounded duplicate.
- `acquire_provider_slot` / `record_provider_outcome` / `get_provider_runtime_state` / `reset_provider_runtime_state` — the durable-gate and cooldown API called by `RateGate`.
- `claim_ingestion_run` / `finish_ ingestion_run` (with `json.dumps(default=str)`) — execution lifecycle persistence.
- `list_ingestion_runs`, `get_ingestion_run` — history for the API.
- `mark_interrupted_runs` — honest recovery of abandoned runs.
- `get_feed_cache` / `set_feed_cache` — RSS conditional-request cache.
- `record_provider_request` — per-request audit with attribution arguments, including `execution_id`, `page_number`, `retry_count` and the provider-reported `quota_remaining_reported`.
- A `no_results` fetch is recorded as a successful last-attempt so the telemetry correctly distinguishes "nothing new" from "failed".

### `src/services/news_service.py` — `NewsService`

- Wires the database into gdelt/newsdata/rss refresh paths.
- Calls `mark_interrupted_runs()` at startup.
- Uses `upsert_articles_detailed` (the new persistence path) in all refresh paths, not the legacy single-row insert, so provenance and counts are consistent.
- Runs RSS through the `RSSFetchClient`, preserving per-feed language and isolation.
- `refresh_all` goes through the orchestrator; the service stashes its last per-feed RSS provider results so the API summary keeps per-feed names.
- `RefreshResult` gains `updated_stored`, `duplicates_seen`, `execution_id`, `status` and `message`.

### `src/services/integration_service.py` — `IntegrationService`

- Returns durable provider status: cooldown remaining, circuit state, last attempt vs last success, error category.
- Distinguishes `last_attempt_at` from `last_success_at`; a previous success does not imply the latest attempt succeeded.
- A missing-credential provider is labelled `not_configured`, not `operational`.
- Error category uses the stable `error_category_for_status` mapping.

### `backend/api/routes/ingestion.py`

- Admin-gated ingestion endpoints (P0-1 fixed: `verify_admin_access` is always called; the `REQUIRE_ADMIN_AUTH_FOR_INGESTION=False` short-circuit was removed because that flag only shortened the check, never disabled it).
- `GET /api/v1/ingestion/status` returns provider health with cooldown, circuit state, error category and last attempt/success.
- `POST /api/v1/ingestion/refresh` returns a typed refresh result (status, providers, cooldown) and `409` when an ingestion is already running.
- `GET /api/v1/ingestion/runs` and `GET /api/v1/ingestion/runs/{execution_id}` expose execution history and detail.

### `backend/schemas/ingestion.py` and `backend/schemas/integrations.py`

Typed Pydantic schemas for provider health, run summaries, run detail, quota state and the refresh result. `latest_success_at`, `error_category`, `cooldown_remaining_seconds` and `circuit_state` are surfaced where appropriate. The OpenAPI artifact (`docs/openapi.json`) is regenerated after contract changes.

### Frontend

- `frontend/src/types/api.ts` — `IngestionProviderOutcome`, `IngestionProviderHealth`, `IngestionExecutionSummary`, `IngestionProviderQuota`, `IngestionStatusResponse`, `IngestionRunStatus` matching the new backend schemas.
- `frontend/src/services/api.ts` — typed calls.
- `NewsMonitorPage.tsx` — real run status, per-provider failures, execution history table, credential-driven disabled state, dynamic RSS feed count (15), and in-flight refresh disable.
- `IntegrationsPage.tsx` — last attempt vs last success, cooldown, error category.
- `NewsMonitorPage.test.tsx` — fixtures updated and a partial-success test added.
- Palette preserved: Midnight Navy `#101C2C`, Deep Ink `#0B1424`, Electric Teal `#20C7B7`, Cool White `#F7F9FC`, Canvas `#F4F7FB`, Slate `#64748B`, Amber `#D69E36`. No fake percentages, timestamps or counts are fabricated.

## 3. Request policy is provider-specific

Providers are *not* forced into one policy:

- GDELT — durable interval gating plus a 429 policy: retry only with a usable `Retry-After`, trip cooldown otherwise. Exponential backoff with jitter caps at `GDELT_MAX_COOLDOWN_SECONDS`.
- NewsData.io — budget and page limits, repeated-cursor detection, bounded pages, partial-pagination telemetry, and a classification taxonomy that distinguishes auth from permission from invalid-request from quota from rate-limit from server error.
- RSS — feed-level isolation, conditional requests, content-type rejection of HTML, SSRF protection, one ThreadPoolExecutor with per-feed failure isolation.

## 4. Quota model

Three concepts stay separate:

1. **Provider quota** — the external provider's documented/account limits. NewsLens does not pretend to know these precisely; it records what the provider reports (`quota_remaining_reported`) and marks it as reported, never derived.
2. **Application safety budget** — `NEWSDATA_DAILY_BUDGET`, `NEWSDATA_15MIN_BUDGET`, `NEWSDATA_MAX_PAGES` and the per-profile `NEWSDATA_MIN_REFRESH_INTERVAL`. A request consumes one unit of the application's own budget; how many credits the provider charged is the provider's bookkeeping.
3. **Actual usage** — observed requests, pages, retry counts, execution ids, timestamps and provider-reported quota, recorded in `provider_request_log`.

Concurrency-safe accounting uses the same durable state path; the application never assumes one HTTP request equals one provider credit.

## 5. Circuit breaker

`RateGate` implements per-provider `CLOSED` / `OPEN` / `HALF_OPEN`:

- A configurable consecutive-failure threshold (`GDELT_FAILURE_THRESHOLD`, or the provider's own equivalent) trips the circuit into `OPEN` for `GDELT_CIRCUIT_COOLDOWN_SECONDS` (or the provider equivalent).
- Half-open recovery uses a probe lease so two workers do not both attempt recovery simultaneously.
- A successful recovery is recorded and the circuit resets.
- A single failure does **not** permanently disable a provider.

## 6. Persistence, identity and provenance

- Identity is `(canonical URL, language)`. Two providers can discover the same article without creating an unbounded duplicate.
- Do not confuse discovery provider with original publisher. The article record holds both the `provider` that surfaced the story and the `publisher` that published it, plus `origin` provenance.
- Persistence is idempotent. Upserts are transactional. One malformed record in a batch fails its own try block and is counted as invalid; the batch continues.
- `finish_ingestion_run` serializes with `json.dumps(default=str)` so datetime objects do not break persistence.
- `provider_runtime_state`, `provider_feed_cache` and `provider_request_log` hold durable state rather than mutable process memory.

## 7. Observability and API surface

Every provider and feed exposes, via the integration service and the ingestion status endpoint:

- identity, enabled/disabled, credential state, operational status
- last attempt, last success (kept distinct)
- last HTTP status, last latency, items fetched, inserted, updated, duplicates, invalid records
- pages completed, failed pages, partial flag
- execution id, duration
- error category, cooldown remaining seconds, circuit state

Frontend rendering uses real backend data. A disabled/empty/quota/rate-limited/partial/failed state is shown as such, not masked by a cached previous success.

## 8. Live tests and verification

The unit/integration suite uses mocked transport (`@patch("src.ingestion.transport.get")`) and never requires the internet.

Opt-in live checks issue a single bounded request each:

- `GDELT_LIVE_TESTS=1 pytest tests/test_live_ingestion.py`
- `NEWSDATA_LIVE_TESTS=1 pytest tests/test_live_ingestion.py`

Each check returns one classification from:

`CONNECTED_WITH_RESULTS`, `CONNECTED_EMPTY`, `MISSING_CREDENTIALS`, `AUTHENTICATION_FAILED`, `RATE_LIMITED`, `QUOTA_EXHAUSTED`, `UPSTREAM_ERROR`, `NETWORK_ERROR`, `NOT_TESTED`.

A `RATE_LIMITED` live outcome is an honest, expected result for GDELT; the check does not retry to "make it pass", because that is precisely the behaviour the cooldown exists to prevent.

## 9. Configuration (selected)

| Variable | Purpose |
|---|---|
| `GDELT_ENABLED` | Enable GDELT ingestion |
| `GDELT_MIN_INTERVAL_SECONDS` | Minimum time between GDELT requests (default `5.0`) |
| `GDELT_MAX_RECORDS` | Client-side max for a request (default `30`) |
| `GDELT_DEFAULT_MAX_RECORDS` | Fallback for a profile that does not specify one |
| `GDELT_MAX_RETRIES` | Bounded retries for transient failures (default `2`) |
| `GDELT_BACKOFF_FACTOR` | Exponential backoff factor (default `2.0`) |
| `GDELT_FAILURE_THRESHOLD` | Consecutive failures before the circuit opens |
| `GDELT_CIRCUIT_COOLDOWN_SECONDS` | Circuit-open cooldown (default `60.0`) |
| `GDELT_MAX_COOLDOWN_SECONDS` | Upper bound for a server-supplied `Retry-After` |
| `GDELT_REQUEST_TIMEOUT` | Per-request connect/read timeout (default `15.0`) |
| `NEWSDATA_API_KEY` | Header auth key; empty/missing → disabled, never exposed |
| `NEWSDATA_DAILY_BUDGET` | Application safety budget per day (default `50`) |
| `NEWSDATA_15MIN_BUDGET` | Application safety budget per 15 min (default `10`) |
| `NEWSDATA_MIN_REFRESH_INTERVAL` | Minimum interval per profile (default `60.0`) |
| `NEWSDATA_MAX_PAGES` | Maximum pages per query cycle (default `2`) |
| `NEWSDATA_DEFAULT_PAGE_SIZE` / `NEWSDATA_MAX_PAGE_SIZE` | Page sizes (10 / 50) |
| `GDELT_LIVE_TESTS` / `NEWSDATA_LIVE_TESTS` | Opt-in live test toggles (default off) |

## 10. Extending the system

To add a provider:

1. Add its descriptor to the registry.
2. Choose the appropriate request policy (GDELT-style durable gating, NewsData-style budget/pagination, or RSS-style feed isolation) and implement the adapter using the shared transport seam.
3. Persist outcomes through `upsert_articles_detailed` and the durable-state methods.
4. Let the orchestrator drive it; it becomes visible in the status/runs endpoints automatically.

## 11. Current limitations

- The circuit breaker and durable gate are per-provider; a provider that trips over a different failure pattern than GDELT's needs its own threshold configuration.
- NewsData live verification still depends on a configured key and the provider being reachable; a missing key is reported honestly as `MISSING_CREDENTIALS` rather than faked.
- GDELT's observed behaviour of answering a burst with HTTP 429 and no `Retry-After` is handled by the durable cooldown, but the cooldown duration is still a tuned constant and may need adjustment based on sustained live use.
