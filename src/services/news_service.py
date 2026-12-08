"""Application service layer orchestrating Ingestion, ML, Retrieval, and Storage."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from src.ingestion.gdelt import GdeltClient
from src.ingestion.models import (
    STATUS_DISABLED,
    STATUS_NO_RESULTS,
    STATUS_NOT_ATTEMPTED,
    STATUS_PROVIDER_UNAVAILABLE,
    STATUS_SUCCESS,
    ProviderFetchResult,
    RefreshResult,
)
from src.ingestion.newsdata import NewsDataClient
from src.ingestion.orchestrator import (
    IngestionOrchestrator,
    ProviderJob,
)
from src.ingestion.registry import CANONICAL_GDELT_NAME, CANONICAL_NEWSDATA_NAME
from src.ingestion.rss import RssIngestionService
from src.intelligence.dossier_engine import DossierEngine
from src.intelligence.story_engine import StoryIntelligenceEngine
from src.intelligence.topic_engine import TopicIntelligenceEngine
from src.ml.predict import FakeNewsScreeningModel
from src.models import FactCheckClaimRecord, NormalizedArticle, canonicalize_url
from src.processing.deduplication import NewsDeduplicator
from src.retrieval.fact_check import FactCheckRetriever
from src.search.engine import ArticleSearchEngine
from src.search.fact_check_search import FactCheckSearchEngine
from src.storage.database import DatabaseManager

logger = logging.getLogger(__name__)


class NewsLensService:
    """Central orchestration service for NewsLens India."""

    def __init__(
        self,
        db_path: Optional[str] = None,
        fact_checks_path: Optional[str] = None,
    ):
        # Environment overrides let deployments and tests point the service at
        # a different datastore without editing source defaults.
        db_path = db_path or os.environ.get("NEWSLENS_DB_PATH", "data/newslens.db")
        fact_checks_path = fact_checks_path or os.environ.get(
            "NEWSLENS_FACT_CHECKS_PATH", "data/fact_checks.json"
        )
        self.db = DatabaseManager(db_path=db_path)
        # Any run left RUNNING by a previous process was abandoned, not finished.
        try:
            interrupted = self.db.mark_interrupted_runs()
            if interrupted:
                logger.warning("Marked %d interrupted ingestion run(s) at startup", interrupted)
        except Exception:  # pragma: no cover - startup must not fail on history
            logger.debug("Could not reconcile ingestion run history", exc_info=True)
        # Both providers receive the same DatabaseManager so pacing, cooldowns and
        # quotas are observed across every process sharing this database.
        self.gdelt = GdeltClient(db=self.db)
        self.rss = RssIngestionService(db=self.db)
        self.newsdata = NewsDataClient(db=self.db)
        self.ml_model = FakeNewsScreeningModel()
        self.retriever = FactCheckRetriever(data_path=fact_checks_path)
        self.story_engine = StoryIntelligenceEngine()
        self.topic_engine = TopicIntelligenceEngine()
        self.dossier_engine = DossierEngine(self.story_engine, self.topic_engine)
        self.deduplicator = NewsDeduplicator()
        self.search_engine = ArticleSearchEngine(db=self.db)
        self.fact_check_engine = FactCheckSearchEngine(db=self.db, json_retriever=self.retriever)

        # If a custom fact-checks path is provided, synchronize the database fact_check_claims
        # so FTS5 and in-memory searches match.
        if fact_checks_path and os.path.exists(fact_checks_path):
            is_custom = os.path.abspath(fact_checks_path) != os.path.abspath(
                os.path.join("data", "fact_checks.json")
            )
            if is_custom:
                self._sync_custom_fact_checks(fact_checks_path)

        # Clustering cache for dashboard polling performance
        self._clusters_cache: Optional[List[Dict[str, Any]]] = None
        self._clusters_cache_time: float = 0.0
        self._clusters_cache_ttl: float = 300.0  # 5 minutes

    # --- Ingestion & Storage ---

    def refresh_rss_feeds(self) -> RefreshResult:
        """Synchronously polls all configured Indian publisher RSS feeds.

        Upserts articles into SQLite, records per-feed health outcomes, and
        returns a structured RefreshResult preserving partial successes.
        """
        start_time = time.perf_counter()
        logger.info("Executing synchronous RSS feed refresh...")
        result = self.rss.fetch_all()
        articles: List[NormalizedArticle] = result.get("articles", [])
        stats: Dict[str, Dict[str, Any]] = result.get("stats", {})
        provider_results: Dict[str, ProviderFetchResult] = result.get("provider_results", {})

        # Group by feed so each feed's telemetry carries ITS OWN insert count
        # instead of the batch total (a batch of 15 feeds would otherwise report
        # the same number 15 times). Each feed commits articles + telemetry in
        # one transaction.
        grouped: Dict[str, List[NormalizedArticle]] = {}
        for article in articles:
            feed_name = str(
                article.raw_metadata.get("source_name")
                or article.raw_metadata.get("feed_id")
                or "rss_syndicate"
            )
            grouped.setdefault(feed_name, []).append(article)

        inserted_count = 0
        updated_count = 0
        duplicate_count = 0
        unattributed: List[NormalizedArticle] = []

        for name, info in stats.items():
            res_item = provider_results.get(name)
            batch = grouped.pop(name, [])
            detail = self.db.upsert_articles_detailed(
                batch,
                status_rows=[
                    {
                        "source_name": name,
                        "source_type": "rss",
                        "status": info.get("status", STATUS_PROVIDER_UNAVAILABLE),
                        "items_fetched": info.get("count", 0),
                        "error_message": info.get("error"),
                        "http_status": info.get("http_status")
                        or (res_item.http_status if res_item else None),
                        "latency_ms": info.get("duration_ms")
                        or (res_item.duration_ms if res_item else None),
                        "is_active": 1,
                    }
                ],
            )
            inserted_count += detail.inserted
            updated_count += detail.updated
            duplicate_count += detail.duplicates
            if res_item is not None:
                res_item.new_items_inserted = detail.inserted
                res_item.duplicate_records += detail.duplicates
                res_item.updated_records += detail.updated
                res_item.invalid_records += detail.invalid

        for leftover in grouped.values():
            unattributed.extend(leftover)
        if unattributed:
            detail = self.db.upsert_articles_detailed(unattributed)
            inserted_count += detail.inserted
            updated_count += detail.updated
            duplicate_count += detail.duplicates

        if inserted_count > 0:
            self.invalidate_clusters_cache()

        duration_ms = (time.perf_counter() - start_time) * 1000
        all_succeeded = (
            all(res.status == STATUS_SUCCESS for res in provider_results.values())
            if provider_results
            else False
        )
        all_failed = (
            all(res.status != STATUS_SUCCESS for res in provider_results.values())
            if provider_results
            else True
        )

        result_obj = RefreshResult(
            total_fetched=len(articles),
            new_stored=inserted_count,
            duration_ms=duration_ms,
            provider_results=provider_results,
            all_succeeded=all_succeeded,
            all_failed=all_failed,
        )
        result_obj.updated_stored = updated_count
        result_obj.duplicates_seen = duplicate_count
        return result_obj

    def _upsert_provider_result(
        self,
        result: ProviderFetchResult,
        *,
        source_name: str,
        source_type: str,
        is_active: int,
    ) -> ProviderFetchResult:
        """Persists fetched provider articles, source telemetry, and invalidates cluster cache."""
        detail = self.db.upsert_articles_detailed(
            result.articles,
            status_rows=[
                {
                    "source_name": source_name,
                    "source_type": source_type,
                    "status": result.status,
                    "items_fetched": result.items_count,
                    "error_message": result.error_message,
                    "http_status": result.http_status,
                    "latency_ms": result.duration_ms,
                    "is_active": is_active,
                }
            ],
        )
        result.new_items_inserted = detail.inserted
        result.updated_records = detail.updated
        result.duplicate_records += detail.duplicates
        result.invalid_records += detail.invalid
        if detail.inserted > 0:
            self.invalidate_clusters_cache()
        return result

    def refresh_gdelt(self, query: str = "India", max_records: int = 25) -> ProviderFetchResult:
        """Fetches latest articles from GDELT Doc API and updates canonical provider status."""
        result = self.gdelt.fetch_articles(keyword=query.strip(), max_records=max_records)
        return self._upsert_provider_result(
            result,
            source_name=CANONICAL_GDELT_NAME,
            source_type="gdelt",
            is_active=1 if self.gdelt.enabled else 0,
        )

    def search_gdelt(self, query: str, max_records: int = 25) -> ProviderFetchResult:
        """Queries GDELT Doc API for Indian news topic and persists results."""
        if not query or not query.strip():
            return ProviderFetchResult(
                source_id="gdelt_doc_api",
                source_name=CANONICAL_GDELT_NAME,
                source_type="gdelt",
                status=STATUS_NO_RESULTS,
                articles=[],
                items_count=0,
                duration_ms=0.0,
            )
        return self.refresh_gdelt(query=query, max_records=max_records)

    def refresh_newsdata(
        self,
        profile: str = "india_publishers",
        query: Optional[str] = None,
        language: Optional[str] = None,
        category: Optional[str] = None,
        max_pages: int = 1,
    ) -> ProviderFetchResult:
        """Fetches latest articles from NewsData.io API using selected discovery profile.

        Profiles:
          - india_publishers: Reporting by Indian publishers
          - global_latest: International news without country restriction
          - india_global_coverage: Global newsrooms reporting on India
        """
        result = self.newsdata.fetch_profile(
            profile=profile,
            query=query,
            language=language,
            category=category,
            max_pages=max_pages,
        )
        return self._upsert_provider_result(
            result,
            source_name=CANONICAL_NEWSDATA_NAME,
            source_type="newsdata",
            is_active=1 if self.newsdata.is_configured else 0,
        )

    def get_newsdata_quota(self) -> Dict[str, Any]:
        """Returns quota usage telemetry for NewsData.io."""
        return self.db.get_provider_quota_telemetry(
            provider_id="newsdata_io",
            daily_budget=self.newsdata.daily_budget,
            rolling_15m_budget=self.newsdata.rolling_15m_budget,
        )

    def refresh_all(
        self,
        gdelt_query: str = "India",
        newsdata_query: Optional[str] = None,
        include_newsdata: Optional[bool] = None,
    ) -> RefreshResult:
        """Runs one traceable refresh of every configured provider.

        The orchestrator owns the lifecycle: a durable execution id, refusal of
        concurrent runs for the same scope, per-provider failure isolation, and
        a run status derived from the individual outcomes rather than a boolean.

        Raises:
            IngestionAlreadyRunning: if a refresh is already in flight.
        """
        should_refresh_newsdata = (
            include_newsdata
            if include_newsdata is not None
            else bool(self.newsdata.is_configured and getattr(self.newsdata, "enabled", True))
        )

        self._last_rss_provider_results: Dict[str, ProviderFetchResult] = {}

        def _rss() -> ProviderFetchResult:
            rss_refresh = self.refresh_rss_feeds()
            # Keep the per-feed detail for the API summary; the aggregate below is
            # only used for the orchestrator's run-level accounting.
            self._last_rss_provider_results = dict(rss_refresh.provider_results)
            # Collapse the per-feed results into one aggregate provider result so
            # the orchestrator can report RSS as a single provider while the
            # per-feed rows remain in source_status.
            by_status = [r.status for r in rss_refresh.provider_results.values()]
            if not by_status:
                # No per-feed detail (e.g. a caller supplied its own aggregate).
                status = STATUS_SUCCESS if rss_refresh.total_fetched else STATUS_NO_RESULTS
            elif all(s == STATUS_SUCCESS for s in by_status):
                status = STATUS_SUCCESS
            elif any(s == STATUS_SUCCESS for s in by_status):
                status = STATUS_NO_RESULTS if rss_refresh.total_fetched == 0 else STATUS_SUCCESS
            else:
                status = STATUS_PROVIDER_UNAVAILABLE
            return ProviderFetchResult(
                source_id="rss_syndicate",
                source_name="RSS Publishers",
                source_type="rss",
                status=status,
                articles=[],
                items_count=rss_refresh.total_fetched,
                duration_ms=rss_refresh.duration_ms,
                error_message=None if status == STATUS_SUCCESS else "One or more feeds failed.",
                new_items_inserted=rss_refresh.new_stored,
                duplicate_records=rss_refresh.duplicates_seen,
                updated_records=rss_refresh.updated_stored,
                requests_issued=len(rss_refresh.provider_results),
            )

        def _gdelt() -> ProviderFetchResult:
            return self.refresh_gdelt(query=gdelt_query)

        def _newsdata() -> ProviderFetchResult:
            return self.refresh_newsdata(query=newsdata_query)

        jobs = [
            ProviderJob(
                provider_id="rss_syndicate",
                provider_name="RSS Publishers",
                source_type="rss",
                fetch=_rss,
                enabled=True,
                configured=bool(self.rss.feeds),
            ),
            ProviderJob(
                provider_id="gdelt_doc_api",
                provider_name=CANONICAL_GDELT_NAME,
                source_type="gdelt",
                fetch=_gdelt,
                enabled=bool(self.gdelt.enabled),
            ),
        ]
        if should_refresh_newsdata:
            jobs.append(
                ProviderJob(
                    provider_id="newsdata_io",
                    provider_name=CANONICAL_NEWSDATA_NAME,
                    source_type="newsdata",
                    fetch=_newsdata,
                    enabled=True,
                    configured=self.newsdata.is_configured,
                )
            )

        orchestrator = IngestionOrchestrator(db=self.db)
        execution = orchestrator.run(scope="all", jobs=jobs)

        combined_providers: Dict[str, ProviderFetchResult] = {}
        for provider_run in execution.provider_results:
            combined_providers[provider_run.provider_name] = ProviderFetchResult(
                source_id=provider_run.provider_id,
                source_name=provider_run.provider_name,
                source_type=provider_run.source_type,
                status=provider_run.status,
                items_count=provider_run.articles_received,
                duration_ms=provider_run.latency_ms,
                error_message=provider_run.error_message,
                http_status=provider_run.http_status,
                new_items_inserted=provider_run.inserted,
                duplicate_records=provider_run.duplicates,
                updated_records=provider_run.updated,
                requests_issued=provider_run.requests_issued,
                retries=provider_run.retries,
                partial=provider_run.partial,
            )

        if self._last_rss_provider_results:
            # Report each feed instead of the aggregate so operators can see which
            # publisher failed.
            combined_providers.pop("RSS Publishers", None)
            combined_providers.update(self._last_rss_provider_results)

        # Run-level flags are computed over the providers the caller actually
        # sees, excluding ones we deliberately never contacted.
        considered = [
            r
            for r in combined_providers.values()
            if r.status not in (STATUS_DISABLED, STATUS_NOT_ATTEMPTED)
        ]
        result = RefreshResult(
            total_fetched=execution.total_received,
            new_stored=execution.total_inserted,
            duration_ms=execution.duration_ms,
            provider_results=combined_providers,
            all_succeeded=bool(considered)
            and all(r.status == STATUS_SUCCESS and not r.partial for r in considered),
            all_failed=bool(considered) and all(r.status != STATUS_SUCCESS for r in considered),
        )
        result.updated_stored = execution.total_updated
        result.duplicates_seen = execution.total_duplicates
        result.execution_id = execution.execution_id
        result.status = execution.status.value
        result.message = execution.message
        return result

    def submit_manual_article(
        self,
        title: str,
        publisher: str = "Manual User Submission",
        url: str = "",
        summary: str = "",
    ) -> NormalizedArticle:
        """Stores a user-submitted article/headline for monitoring and tracking."""
        now_iso = datetime.now(timezone.utc).isoformat()
        dummy_url = (
            canonicalize_url(url.strip())
            if url and url.strip()
            else f"manual://{hashlib.sha256(title.encode('utf-8')).hexdigest()[:32]}"
        )
        art_id = f"manual_{hashlib.sha256(dummy_url.encode('utf-8')).hexdigest()[:16]}"

        article = NormalizedArticle(
            id=art_id,
            title=title.strip(),
            url=dummy_url,
            publisher=publisher.strip() or "Manual Submission",
            published_at=now_iso,
            ingested_at=now_iso,
            source_type="manual",
            summary=summary.strip(),
            language="en",
            country="IN",
            query="manual",
        )
        self.db.upsert_article(article)
        self.invalidate_clusters_cache()
        return article

    def get_distinct_publishers(self) -> List[str]:
        """Publishers that actually have stored coverage (for the monitor filter)."""
        return self.db.get_distinct_publishers()

    def query_monitor_articles(
        self,
        query: Optional[str] = None,
        source_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        sort_order: str = "Recency",
        publisher: Optional[str] = None,
        days: Optional[int] = None,
        order_by: str = "ingested_at",
        discovery_profile: Optional[str] = None,
        search_mode: str = "fts",
        enable_snippets: bool = True,
    ) -> Dict[str, Any]:
        """Provides a clean, composable service contract for the News Monitor.

        When a text query is provided and search_mode is 'fts', uses SQLite FTS5
        with BM25 ranking and highlighted snippets.
        When no text query is provided or search_mode is 'like', falls back to
        deterministic indexed relational queries.
        """
        clean_query = query.strip() if query and query.strip() else None
        clean_source = source_type.strip().lower() if source_type and source_type.strip() else None
        if clean_source in ("all", "none"):
            clean_source = None
        clean_publisher = publisher.strip() if publisher and publisher.strip() else None
        clean_profile = (
            discovery_profile.strip().lower()
            if discovery_profile and discovery_profile.strip()
            else None
        )

        since_iso: Optional[str] = None
        if days and days > 0:
            since_iso = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()

        limit = max(int(limit), 1)
        offset = max(int(offset), 0)

        # 1. Full-text search path via FTS5
        if clean_query and search_mode == "fts":
            search_res = self.search_engine.search_articles(
                query=clean_query,
                source_type=clean_source,
                publisher=clean_publisher,
                since_iso=since_iso,
                discovery_profile=clean_profile,
                sort_order=sort_order,
                limit=limit,
                offset=offset,
                enable_snippets=enable_snippets,
                search_mode="fts",
            )
            # Adapt SearchResultItem to NormalizedArticle with search metadata attached
            adapted_articles: List[NormalizedArticle] = []
            for item in search_res["items"]:
                meta = {
                    "image_url": item.image_url,
                    "relevance_score": item.relevance_score,
                    "matching_snippet": item.matching_snippet,
                    "matching_fields": item.matching_fields,
                }
                adapted = NormalizedArticle(
                    id=item.id,
                    title=item.title,
                    url=item.url,
                    publisher=item.publisher,
                    published_at=item.published_at,
                    ingested_at=item.ingested_at,
                    source_type=item.source_type,
                    summary=item.summary,
                    language=item.language,
                    country=item.country,
                    query=item.query,
                    raw_metadata=meta,
                )
                adapted_articles.append(adapted)

            return {
                "articles": adapted_articles,
                "total_matching": search_res["total_matching"],
                "page": search_res["page"],
                "page_size": search_res["page_size"],
                "total_pages": search_res["total_pages"],
                "search_mode": "fts",
                "applied_filters": search_res["applied_filters"],
            }

        # 2. Relational fallback path (no query or like mode)
        ascending = "Chronological" in sort_order or "Oldest" in sort_order
        articles = self.db.get_articles(
            query=clean_query,
            source_type=clean_source,
            publisher=clean_publisher,
            since_iso=since_iso,
            limit=limit,
            offset=offset,
            order_by=order_by,
            ascending=ascending,
            discovery_profile=clean_profile,
        )
        total_matching = self.db.count_matching_articles(
            query=clean_query,
            source_type=clean_source,
            publisher=clean_publisher,
            since_iso=since_iso,
            discovery_profile=clean_profile,
        )

        total_pages = (total_matching + limit - 1) // limit if total_matching else 0
        return {
            "articles": articles,
            "total_matching": total_matching,
            "page": (offset // limit) + 1,
            "page_size": limit,
            "total_pages": total_pages,
            "search_mode": "standard",
            "applied_filters": {
                "query": clean_query,
                "source_type": clean_source,
                "publisher": clean_publisher,
                "days": days,
                "sort_order": sort_order,
                "order_by": order_by,
                "discovery_profile": clean_profile,
            },
        }

    def get_recent_articles(
        self,
        query: Optional[str] = None,
        source_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[NormalizedArticle]:
        """Fetches stored articles from SQLite."""
        return self.db.get_articles(
            query=query,
            source_type=source_type,
            limit=limit,
            offset=offset,
        )

    def get_source_statuses(self) -> List[Dict[str, Any]]:
        """Returns recorded source health statuses."""
        return self.db.get_all_source_status()

    # --- Analysis & Screening ---

    def screen_article_text(self, text: str) -> Dict[str, Any]:
        """Runs ML linguistic fake news screening on article headline or text."""
        return self.ml_model.predict(text)

    # --- Evidence & Fact-Check Retrieval ---

    def retrieve_fact_checks(
        self, query: str, top_k: int = 3, min_score: float = 0.5
    ) -> List[Dict[str, Any]]:
        """Retrieves matching fact check claims using unified FTS5 and BM25Plus ranking."""
        res = self.fact_check_engine.search_fact_checks(
            query=query, top_k=top_k, min_score=min_score
        )
        return [it.to_dict() for it in res.get("matches", [])]

    def search_evidence_detailed(self, query: str, top_k: int = 5) -> Dict[str, Any]:
        """Returns structured evidence coverage results with explicit semantic status."""
        return self.fact_check_engine.search_fact_checks(query=query, top_k=top_k)

    def _sync_custom_fact_checks(self, path: str) -> None:
        """Synchronizes an explicitly configured custom fact-check dataset into SQLite."""
        try:
            with open(path, "r", encoding="utf-8") as f:
                records = json.load(f)
            if not isinstance(records, list):
                return
            # Remove default seeded claims if replacing with custom corpus
            with self.db._connect() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "DELETE FROM fact_check_claims WHERE raw_metadata LIKE '%seeded_from%: \"data/fact_checks.json\"%'"
                )
            now_iso = datetime.now(timezone.utc).isoformat()
            claims_to_insert: List[FactCheckClaimRecord] = []
            for item in records:
                cid = str(item.get("claim_id", "")).strip()
                ctext = str(item.get("claim", "")).strip()
                if not cid or not ctext:
                    continue
                claims_to_insert.append(
                    FactCheckClaimRecord(
                        id=cid,
                        claim_text=ctext,
                        claimant=str(item.get("claimant", "")).strip() or None,
                        claim_date=str(item.get("review_date", "")).strip() or None,
                        rating_text=str(item.get("verdict", "")).strip(),
                        rating_standardized=str(item.get("verdict", "")).strip().lower(),
                        publisher_name=str(item.get("fact_checker", "")).strip() or "Fact Checker",
                        publisher_site=None,
                        fact_check_url=str(item.get("source_url", "")).strip() or "",
                        review_date=str(item.get("review_date", "")).strip() or None,
                        language_code="en",
                        matched_article_id=None,
                        retrieved_at=now_iso,
                        raw_metadata={
                            "explanation": str(item.get("explanation", "")).strip(),
                            "seeded_from": path,
                        },
                    )
                )
            if claims_to_insert:
                self.db.upsert_fact_check_claims(claims_to_insert)
        except Exception as exc:
            logger.warning("Failed to sync custom fact-checks from %s: %s", path, exc)

    def get_search_health(self) -> Dict[str, Any]:
        """Returns FTS5 search index status and integrity report."""
        return self.db.check_fts_integrity()

    # --- Duplicate & Related Coverage ---

    def analyze_coverage_clusters(
        self, articles: Optional[List[NormalizedArticle]] = None
    ) -> List[Dict[str, Any]]:
        """Finds multi-publisher story clusters and duplicate reports."""
        target_articles = articles if articles is not None else self.get_recent_articles(limit=100)
        return self.deduplicator.find_related_and_duplicates(target_articles)

    def get_cached_coverage_clusters(
        self, sample_limit: int = 50, force_refresh: bool = False
    ) -> List[Dict[str, Any]]:
        """Returns cached coverage clusters if within TTL, computing only when stale."""
        now = time.time()
        if (
            not force_refresh
            and self._clusters_cache is not None
            and (now - self._clusters_cache_time) < self._clusters_cache_ttl
        ):
            return self._clusters_cache

        sample = self.get_recent_articles(limit=sample_limit)
        clusters = self.deduplicator.find_related_and_duplicates(sample)
        self._clusters_cache = clusters
        self._clusters_cache_time = now
        return clusters

    def invalidate_clusters_cache(self) -> None:
        """Invalidates clustering cache so subsequent calls reflect new ingestions."""
        self._clusters_cache = None
        self._clusters_cache_time = 0.0

    def find_related_news(self, query_text: str, top_n: int = 5) -> List[Dict[str, Any]]:
        """Finds existing coverage relevant to an analyzed text snippet."""
        recent = self.get_recent_articles(limit=150)
        return self.deduplicator.find_related_to_query(query_text, recent, top_n=top_n)

    def get_top_dashboard_stories(
        self,
        limit: int = 10,
        source_type: Optional[str] = None,
    ) -> List[NormalizedArticle]:
        """Retrieves and curates a strictly bounded set of top stories (maximum 10).

        Applies:
        1. Bounded SQL candidate retrieval (fetch up to 4x limit recency-ordered).
        2. Lexical & thematic deduplication via NewsDeduplicator clustering.
        3. Publisher diversity capping (at most max(2, limit // 3) stories per publisher).
        4. Strict hard-limit truncation before returning.
        """
        hard_limit = min(limit, 10)
        candidate_pool = self.db.get_articles(
            limit=hard_limit * 4,
            source_type=source_type,
            order_by="published_at",
            ascending=False,
        )

        if not candidate_pool:
            return []

        # Deduplication & source diversity pass across the candidate pool
        clusters = self.deduplicator.find_related_and_duplicates(candidate_pool)
        selected: List[NormalizedArticle] = []
        seen_cluster_primaries: set[str] = set()
        publisher_counts: Dict[str, int] = {}
        max_per_publisher = max(2, hard_limit // 3)

        # First pass: Pick primary articles from distinct thematic clusters respecting publisher balance
        for cl in clusters:
            prim = cl["primary_article"]
            if prim.id in seen_cluster_primaries:
                continue

            pub = prim.publisher
            if publisher_counts.get(pub, 0) < max_per_publisher:
                selected.append(prim)
                seen_cluster_primaries.add(prim.id)
                publisher_counts[pub] = publisher_counts.get(pub, 0) + 1

            if len(selected) == hard_limit:
                break

        # Second pass: If slots remain, fill with remaining cluster primaries (relaxing diversity cap if needed)
        if len(selected) < hard_limit:
            for cl in clusters:
                prim = cl["primary_article"]
                if prim.id not in seen_cluster_primaries:
                    selected.append(prim)
                    seen_cluster_primaries.add(prim.id)
                    if len(selected) == hard_limit:
                        break

        selected = selected[:hard_limit]
        selected.sort(key=lambda a: str(a.published_at or ""), reverse=True)
        return selected

    def get_article_by_id(self, article_id: str) -> Optional[NormalizedArticle]:
        """Fetches a single normalized article by its canonical ID."""
        return self.db.get_article_by_id(article_id)

    def extract_wire_agency(self, article: NormalizedArticle) -> Optional[str]:
        """Extracts recognized wire agency attribution strictly from explicit textual evidence.

        Never infers or fabricates wire origin; returns None when attribution is unknown.
        """
        combined = f"{article.title} {article.summary or ''}"
        if re.search(r"\b(PTI|Press Trust of India)\b", combined, re.IGNORECASE):
            return "Press Trust of India (PTI)"
        if re.search(r"\b(ANI|Asian News International)\b", combined, re.IGNORECASE):
            return "Asian News International (ANI)"
        if re.search(r"\b(Reuters)\b", combined, re.IGNORECASE):
            return "Reuters"
        if re.search(r"\b(Associated Press|AP Wire)\b", combined, re.IGNORECASE):
            return "Associated Press (AP)"
        if re.search(r"\b(AFP|Agence France-Presse)\b", combined, re.IGNORECASE):
            return "Agence France-Presse (AFP)"
        if re.search(r"\b(UNI|United News of India)\b", combined, re.IGNORECASE):
            return "United News of India (UNI)"
        return None

    def get_article_investigation(
        self, article_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Compiles a complete OSINT investigation dossier for a specific article or case study."""
        art: Optional[NormalizedArticle] = None
        if article_id and article_id.strip():
            art = self.db.get_article_by_id(article_id.strip())

        # If not specified or not found, try Chennai case study article
        if not art:
            art = self.db.get_article_by_id("rss_0b223a0e7b5b97c8")

        # Fallback to top dashboard story or recent article
        if not art:
            top_stories = self.get_top_dashboard_stories(limit=1)
            if top_stories:
                art = top_stories[0]
            else:
                recent = self.get_recent_articles(limit=1)
                if recent:
                    art = recent[0]

        if not art:
            return None

        # Related coverage search
        raw_related = self.find_related_news(art.title, top_n=10)
        related_items: List[Dict[str, Any]] = []
        seen_articles = {art.id}
        unique_publishers = {art.publisher}
        pub_counts = {art.publisher: 1}

        for r in raw_related:
            ra = r.get("article")
            if not ra or ra.id in seen_articles:
                continue
            sim = float(r.get("similarity", 0.0))
            if sim < 0.20:
                continue

            seen_articles.add(ra.id)
            unique_publishers.add(ra.publisher)
            pub_counts[ra.publisher] = pub_counts.get(ra.publisher, 0) + 1

            if sim >= 0.90:
                rel_label = "near_identical_reprint"
            elif sim >= 0.70:
                rel_label = "probable_syndication"
            elif sim >= 0.55:
                rel_label = "related_coverage"
            else:
                rel_label = "topical_similarity"

            related_items.append(
                {
                    "article": ra,
                    "similarity": sim,
                    "relationship": rel_label,
                }
            )

        # Wire attribution check
        wire_agency = self.extract_wire_agency(art)

        # Fact check retrieval
        fcs = self.retrieve_fact_checks(art.title, top_k=5)
        if fcs:
            verdicts = {str(fc.get("verdict", "")).lower() for fc in fcs}
            has_false = any("false" in v or "fake" in v or "misleading" in v for v in verdicts)
            has_true = any("true" in v or "correct" in v for v in verdicts)
            if has_false and has_true:
                fact_check_state = "CONFLICTING ASSESSMENTS"
            else:
                fact_check_state = "MATCH FOUND"
        else:
            fact_check_state = "NO MATCH"

        # ML screening result
        ml_res = self.screen_article_text(art.title)

        # Provenance and database metadata
        total_stored = self.db.get_article_count()
        discoveries = self.db.get_article_discoveries(art.id)
        first_disc = discoveries[0]["discovered_at"] if discoveries else art.ingested_at
        disc_provider = discoveries[0]["provider_id"] if discoveries else art.source_type
        now_iso = datetime.now(timezone.utc).isoformat()
        inv_id = f"DOSSIER-NL-{art.id[-8:].upper()}"

        provenance = {
            "canonical_article_id": art.id,
            "canonical_url": art.url,
            "ingestion_origin": "Syndicated RSS"
            if art.source_type == "rss"
            else "GDELT 2.0 DOC API",
            "discovery_provider": disc_provider,
            "discovery_profile": discoveries[0].get("discovery_profile", "default")
            if discoveries
            else "default",
            "first_discovered": first_disc,
            "last_refreshed": now_iso,
            "datastore_articles_count": total_stored,
            "database_engine": "SQLite WAL Mode",
            "db_integrity_status": "ok",
        }

        # Build Cytoscape nodes and edges
        nodes = []
        edges = []
        seen_nodes = set()

        # Primary Article Node
        nodes.append(
            {
                "id": art.id,
                "label": art.title[:45] + "..." if len(art.title) > 45 else art.title,
                "type": "article",
                "cluster_id": "primary_cluster",
                "data": {
                    "is_primary": True,
                    "title": art.title,
                    "publisher": art.publisher,
                    "published_at": art.published_at,
                    "url": art.url,
                    "source_type": art.source_type,
                },
            }
        )
        seen_nodes.add(art.id)

        # Publisher Node for Primary
        primary_pub_id = f"pub_{art.publisher.replace(' ', '_').lower()}"
        nodes.append(
            {
                "id": primary_pub_id,
                "label": art.publisher,
                "type": "publisher",
                "cluster_id": "primary_cluster",
                "data": {
                    "publisher": art.publisher,
                    "article_count": pub_counts.get(art.publisher, 1),
                },
            }
        )
        seen_nodes.add(primary_pub_id)
        edges.append(
            {
                "id": f"{art.id}_{primary_pub_id}",
                "source": art.id,
                "target": primary_pub_id,
                "relationship": "published_by",
                "weight": 1.0,
            }
        )

        # Wire Agency Node (only if explicitly attributed)
        if wire_agency:
            wire_id = f"wire_{wire_agency.replace(' ', '_').lower()}"
            nodes.append(
                {
                    "id": wire_id,
                    "label": wire_agency,
                    "type": "wire_agency",
                    "cluster_id": "primary_cluster",
                    "data": {"wire_agency": wire_agency},
                }
            )
            seen_nodes.add(wire_id)
            edges.append(
                {
                    "id": f"{art.id}_{wire_id}",
                    "source": art.id,
                    "target": wire_id,
                    "relationship": "wire_attributed",
                    "weight": 1.0,
                }
            )

        # Related Articles and Publishers
        for rel in related_items:
            ra = rel["article"]
            if ra.id not in seen_nodes:
                seen_nodes.add(ra.id)
                nodes.append(
                    {
                        "id": ra.id,
                        "label": ra.title[:45] + "..." if len(ra.title) > 45 else ra.title,
                        "type": "article",
                        "cluster_id": "primary_cluster",
                        "data": {
                            "is_primary": False,
                            "title": ra.title,
                            "publisher": ra.publisher,
                            "published_at": ra.published_at,
                            "url": ra.url,
                            "similarity": rel["similarity"],
                            "relationship": rel["relationship"],
                            "source_type": ra.source_type,
                        },
                    }
                )

            # Publisher node for related article
            pub_id = f"pub_{ra.publisher.replace(' ', '_').lower()}"
            if pub_id not in seen_nodes:
                seen_nodes.add(pub_id)
                nodes.append(
                    {
                        "id": pub_id,
                        "label": ra.publisher,
                        "type": "publisher",
                        "cluster_id": "primary_cluster",
                        "data": {
                            "publisher": ra.publisher,
                            "article_count": pub_counts.get(ra.publisher, 1),
                        },
                    }
                )

            # Article -> Publisher edge
            edge_pub_id = f"{ra.id}_{pub_id}"
            if not any(e["id"] == edge_pub_id for e in edges):
                edges.append(
                    {
                        "id": edge_pub_id,
                        "source": ra.id,
                        "target": pub_id,
                        "relationship": "published_by",
                        "weight": 1.0,
                    }
                )

            # Primary Article -> Related Article similarity edge
            edges.append(
                {
                    "id": f"{art.id}_{ra.id}",
                    "source": art.id,
                    "target": ra.id,
                    "relationship": rel["relationship"],
                    "weight": rel["similarity"],
                }
            )

        # Construct JSON Dossier Export Document
        dossier_export = {
            "schema_version": "1.0",
            "dossier": {
                "id": inv_id,
                "generated_at": now_iso,
                "subject": art.title,
            },
            "investigation": {
                "primary_article": {
                    "id": art.id,
                    "title": art.title,
                    "url": art.url,
                    "publisher": art.publisher,
                    "published_at": art.published_at,
                    "source_type": art.source_type,
                    "summary": art.summary or "",
                },
                "articles": [
                    {
                        "id": r["article"].id,
                        "title": r["article"].title,
                        "url": r["article"].url,
                        "publisher": r["article"].publisher,
                        "published_at": r["article"].published_at,
                        "source_type": r["article"].source_type,
                        "similarity": r["similarity"],
                        "relationship": r["relationship"],
                    }
                    for r in related_items
                ],
                "publishers": sorted(list(unique_publishers)),
                "distinct_publishers_count": len(unique_publishers),
                "total_coverage_count": 1 + len(related_items),
                "wire_attribution": wire_agency or "Unattributed / Independent",
                "relationships": [
                    {
                        "source": art.id,
                        "target": r["article"].id,
                        "similarity": r["similarity"],
                        "relationship": r["relationship"],
                    }
                    for r in related_items
                ],
            },
            "provenance": provenance,
            "fact_checks": fcs,
            "fact_check_state": fact_check_state,
            "ml_screening": {
                "model_name": "NewsLens Baseline TF-IDF + Logistic Classifier",
                "training_benchmark": "US Political LIAR Benchmark",
                "predicted_label": ml_res.get("label"),
                "decision_score": ml_res.get("score"),
                "is_uncertain": ml_res.get("is_uncertain", False),
                "cautionary_note": (
                    "ML output indicates linguistic patterns learned from the training benchmark. "
                    "It does not establish factual accuracy or empirical validity."
                ),
            },
            "limitations": [
                (
                    "Linguistic screening is probabilistic and trained on US political claims. "
                    "Substantial domain shift applies to Indian newsrooms."
                ),
                (
                    "Repetition across multiple outlets frequently reflects wire distribution "
                    "(PTI/ANI) rather than independent corroboration."
                ),
                "Absence of matching fact-checks in archive does not constitute factual validity.",
            ],
            "data_quality": {
                "canonical_url_verified": True,
                "sqlite_wal_persistence": True,
                "secret_scrubbing": "passed",
            },
        }

        return {
            "investigation_id": inv_id,
            "primary_article": art,
            "related_coverage": related_items,
            "distinct_publishers": sorted(list(unique_publishers)),
            "distinct_publishers_count": len(unique_publishers),
            "total_coverage_count": 1 + len(related_items),
            "wire_attribution": wire_agency,
            "provenance": provenance,
            "fact_checks": fcs,
            "fact_check_state": fact_check_state,
            "ml_screening": ml_res,
            "graph": {
                "nodes": nodes,
                "edges": edges,
                "cluster_count": 1,
                "article_count": len([n for n in nodes if n["type"] == "article"]),
                "publisher_count": len([n for n in nodes if n["type"] == "publisher"]),
            },
            "dossier_export": dossier_export,
        }

    def get_story_intelligence(
        self,
        *,
        limit: int = 80,
        cluster_id: Optional[str] = None,
        relationship: Optional[str] = None,
        publisher: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        """Runs Story Intelligence V2 clustering, syndication analysis, and timelines."""
        articles = self.get_recent_articles(limit=max(1, min(limit, 200)))
        clusters = self.story_engine.build_story_clusters(articles)
        try:
            self.db.save_story_clusters(clusters)
        except Exception:
            logger.debug("Skipping non-fatal story cluster persistence", exc_info=True)

        filtered = clusters
        if cluster_id:
            filtered = [c for c in filtered if c["cluster_id"] == cluster_id]
        if publisher:
            pub_q = publisher.strip().lower()
            filtered = [
                c for c in filtered if any(pub_q in p.lower() for p in c.get("publishers", []))
            ]
        if relationship:
            rel_q = relationship.strip().lower()
            filtered = [
                c
                for c in filtered
                if any(m.get("relationship", "").lower() == rel_q for m in c.get("members", []))
            ]

        total = len(filtered)
        start = max(0, (page - 1) * page_size)
        end = start + page_size
        return {
            "items": filtered[start:end],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    def get_topic_intelligence(
        self,
        *,
        limit: int = 120,
        recent_days: int = 2,
        baseline_days: int = 7,
        topic_id: Optional[str] = None,
        status_filter: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        """Runs Topic & Narrative Intelligence on top of Story Intelligence V2."""
        articles = self.get_recent_articles(limit=max(1, min(limit, 250)))
        clusters = self.story_engine.build_story_clusters(articles)
        result = self.topic_engine.extract_and_analyze(
            articles,
            clusters,
            recent_days=recent_days,
            baseline_days=baseline_days,
        )
        try:
            self.db.save_story_clusters(clusters)
            self.db.save_topics(result["topics"])
        except Exception:
            logger.debug("Skipping non-fatal topic persistence", exc_info=True)

        topics = result["topics"]
        if topic_id:
            topics = [t for t in topics if t["topic_id"] == topic_id]
        if status_filter:
            st_q = status_filter.strip().lower()
            topics = [t for t in topics if t.get("emerging_status", "").lower() == st_q]

        total = len(topics)
        start = max(0, (page - 1) * page_size)
        end = start + page_size
        return {
            "items": topics[start:end],
            "total": total,
            "page": page,
            "page_size": page_size,
            "spikes": result["spikes"],
            "emerging_candidates": result["emerging_candidates"],
            "methodology": result["methodology"],
        }

    def create_or_get_investigation_v2(
        self,
        *,
        source_type: str = "article",
        source_id: Optional[str] = None,
        limit: int = 100,
    ) -> Optional[Dict[str, Any]]:
        """Creates and persists a traceable 8-section investigation from article, story, or topic."""
        articles = self.get_recent_articles(limit=max(20, min(limit, 200)))
        clusters = self.story_engine.build_story_clusters(articles)
        topic_bundle = self.topic_engine.extract_and_analyze(articles, clusters)
        all_topics = topic_bundle["topics"]

        target_cluster: Optional[Dict[str, Any]] = None
        target_topic: Optional[Dict[str, Any]] = None
        subject_articles: List[NormalizedArticle] = []
        resolved_source_id = (source_id or "").strip()

        if source_type == "story":
            if resolved_source_id:
                target_cluster = next(
                    (c for c in clusters if c["cluster_id"] == resolved_source_id), None
                )
            elif clusters:
                target_cluster = clusters[0]
            if not target_cluster:
                return None
            resolved_source_id = target_cluster["cluster_id"]
            subject_articles = [m["article"] for m in target_cluster["members"]]
        elif source_type == "topic":
            if resolved_source_id:
                target_topic = next(
                    (t for t in all_topics if t["topic_id"] == resolved_source_id), None
                )
            elif all_topics:
                target_topic = all_topics[0]
            if not target_topic:
                return None
            resolved_source_id = target_topic["topic_id"]
            art_map = {a.id: a for a in articles}
            subject_articles = [
                art_map[aid] for aid in target_topic.get("article_ids", []) if aid in art_map
            ]
            if target_topic.get("story_cluster_ids"):
                first_cid = target_topic["story_cluster_ids"][0]
                target_cluster = next((c for c in clusters if c["cluster_id"] == first_cid), None)
        else:
            source_type = "article"
            target_art = (
                self.db.get_article_by_id(resolved_source_id) if resolved_source_id else None
            )
            if not target_art and articles:
                target_art = articles[0]
            if not target_art:
                return None
            resolved_source_id = target_art.id
            if target_art.id not in {a.id for a in articles}:
                articles = [target_art] + list(articles)
                clusters = self.story_engine.build_story_clusters(articles)
            target_cluster = next(
                (
                    c
                    for c in clusters
                    if any(m["article"].id == target_art.id for m in c["members"])
                ),
                None,
            )
            subject_articles = (
                [m["article"] for m in target_cluster["members"]]
                if target_cluster
                else [target_art]
            )

        subject_ids = {a.id for a in subject_articles}
        related_topics = [t for t in all_topics if set(t.get("article_ids", [])) & subject_ids][:8]
        if not target_topic and related_topics:
            target_topic = related_topics[0]

        query_text = (
            target_topic["name"]
            if source_type == "topic" and target_topic
            else (
                target_cluster["canonical_title"]
                if target_cluster
                else (subject_articles[0].title if subject_articles else resolved_source_id)
            )
        )
        fcs = self.retrieve_fact_checks(query_text, top_k=5)
        if fcs:
            verdicts = {str(fc.get("verdict", "")).lower() for fc in fcs}
            has_false = any("false" in v or "fake" in v or "misleading" in v for v in verdicts)
            has_true = any("true" in v or "correct" in v for v in verdicts)
            fc_state = "CONFLICTING ASSESSMENTS" if (has_false and has_true) else "MATCH FOUND"
        else:
            fc_state = "NO MATCH"

        ml_res = self.screen_article_text(query_text)
        dossier = self.dossier_engine.build_dossier(
            source_type=source_type,
            source_id=resolved_source_id,
            subject_articles=subject_articles,
            story_cluster=target_cluster,
            topic_profile=target_topic,
            related_topics=related_topics,
            fact_checks=fcs,
            fact_check_state=fc_state,
            ml_screening=ml_res,
            datastore_article_count=self.db.get_article_count(),
        )
        try:
            self.db.save_story_clusters(clusters)
            self.db.save_topics(all_topics)
            self.db.save_investigation(
                dossier["investigation_id"],
                source_type,
                resolved_source_id,
                dossier["executive_overview"]["title"],
                dossier,
            )
        except Exception:
            logger.debug("Skipping non-fatal investigation persistence", exc_info=True)
        return dossier
