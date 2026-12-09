"""SQLite database persistence for NewsLens India.

Stores normalized articles and per-source ingestion-status snapshots.
Provides idempotent batch upserts, literal LIKE search escaping, pagination,
WAL mode, busy-timeout handling, and transaction boundaries.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterator, List, Optional

from src.ingestion.models import VALID_PROVIDER_STATUSES
from src.models import FactCheckClaimRecord, NormalizedArticle, normalize_published_at
from src.storage.migrations import run_migrations

logger = logging.getLogger(__name__)

# Publication timestamps are normalized on write, but older rows may still hold
# raw feed text. Filtering and ordering therefore use a single effective date:
# the publication date when it is present, otherwise the ingestion date.
EFFECTIVE_DATE_SQL = "COALESCE(NULLIF(published_at, ''), ingested_at)"

# Base statements are constants so the only dynamic part is a fixed set of generated
# filter fragments; every value is still bound as a SQL parameter.
SELECT_ARTICLES_SQL = "SELECT * FROM articles WHERE 1=1"
COUNT_ARTICLES_SQL = "SELECT COUNT(*) FROM articles WHERE 1=1"

ORDER_COLUMNS = {
    "ingested_at": "ingested_at",
    "published_at": EFFECTIVE_DATE_SQL,
    "title": "title",
}


def escape_like_literal(s: str, escape_char: str = "\\") -> str:
    """Escapes SQLite LIKE wildcards (% and _) and the escape character itself."""
    if not s:
        return ""
    s = s.replace(escape_char, escape_char + escape_char)
    s = s.replace("%", escape_char + "%")
    s = s.replace("_", escape_char + "_")
    return s


class DatabaseManager:
    """Thread-safe SQLite manager for normalized news articles and source health."""

    def __init__(self, db_path: str = "data/newslens.db"):
        self.db_path = db_path
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Opens a connection and guarantees commit/rollback and closure.

        ``with sqlite3.connect(...)`` only manages the transaction; the handle
        itself stays open until garbage collection. Repeated ingestion runs
        leaked file handles, which is visible on Windows, so every call site
        uses this context manager instead.
        """
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            # Order matters: busy_timeout must be set before any statement that can
            # contend for a write lock.
            conn.execute("PRAGMA busy_timeout=5000")
            # Declared cascades/links are inert unless enforcement is enabled
            # per connection; SQLite defaults to OFF.
            conn.execute("PRAGMA foreign_keys=ON")
            try:
                conn.execute("PRAGMA journal_mode=WAL")
            except sqlite3.OperationalError:
                # A concurrent connection can briefly hold the lock. WAL is a
                # persistent database property, so a failure here is not fatal.
                pass
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS articles (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL,
                    publisher TEXT NOT NULL,
                    published_at TEXT,
                    ingested_at TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    summary TEXT,
                    language TEXT,
                    country TEXT,
                    query TEXT,
                    raw_metadata TEXT,
                    origin TEXT NOT NULL DEFAULT 'unknown'
                )
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_articles_published
                ON articles(published_at DESC)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_articles_source
                ON articles(source_type)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_articles_query
                ON articles(query)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_articles_ingested
                ON articles(ingested_at DESC, id ASC)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_articles_url
                ON articles(url)
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS source_status (
                    source_name TEXT PRIMARY KEY,
                    source_type TEXT NOT NULL,
                    last_refresh_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    items_fetched INTEGER DEFAULT 0,
                    error_message TEXT,
                    last_attempt_at TEXT,
                    last_attempt_status TEXT,
                    last_successful_refresh_at TEXT,
                    last_http_status INTEGER,
                    last_latency_ms REAL,
                    new_items_inserted INTEGER DEFAULT 0,
                    is_active INTEGER DEFAULT 1
                )
            """)
            conn.commit()
            # Execute versioned additive migrations
            run_migrations(conn)

    def ping(self) -> bool:
        """Cheap datastore liveness probe used by the readiness check."""
        try:
            with self._connect() as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            logger.warning("Database readiness probe failed: %s", exc)
            return False

    _PROVIDER_ID_MAP = {
        "newsdata": "newsdata_io",
        "gdelt": "gdelt_doc_api",
        "currents": "currents",
        "guardian": "guardian_open_platform",
    }

    @classmethod
    def _article_insert_params(
        cls, article: NormalizedArticle
    ) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
        """Builds SQL parameter tuples for ``articles`` and ``article_discoveries`` upserts."""
        raw_meta_json = json.dumps(article.raw_metadata or {})
        origin_val = (
            article.origin
            if article.origin in ("rss", "gdelt", "newsdata", "manual", "unknown")
            else (
                article.source_type
                if article.source_type in ("rss", "gdelt", "newsdata", "manual")
                else "unknown"
            )
        )
        article_params = (
            article.id,
            article.title.strip() or "Untitled",
            article.url or "",
            article.publisher.strip() or "Unknown",
            article.published_at or "",
            article.ingested_at,
            article.source_type,
            article.summary or "",
            article.language or "en",
            article.country or "IN",
            article.query or "",
            raw_meta_json,
            origin_val,
        )
        if article.source_type == "rss":
            prov_id = str(article.raw_metadata.get("feed_id", "rss_syndicate"))
        else:
            prov_id = cls._PROVIDER_ID_MAP.get(article.source_type, "manual_submission")
        prof = str(article.raw_metadata.get("discovery_profile", "default"))
        p_art_id = str(article.raw_metadata.get("article_id") or "")
        discovery_params = (
            article.id,
            prov_id,
            p_art_id,
            prof,
            datetime.now(timezone.utc).isoformat(),
            raw_meta_json,
        )
        return article_params, discovery_params

    @classmethod
    def _insert_article_row(cls, cursor: sqlite3.Cursor, article: NormalizedArticle) -> bool:
        """Upserts one article and its discovery record using an open cursor; returns True if inserted."""
        cursor.execute("SELECT id FROM articles WHERE id = ?", (article.id,))
        exists = cursor.fetchone() is not None
        article_params, discovery_params = cls._article_insert_params(article)
        cursor.execute(
            """
            INSERT INTO articles (
                id, title, url, publisher, published_at, ingested_at,
                source_type, summary, language, country, query, raw_metadata, origin
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title,
                url=excluded.url,
                publisher=excluded.publisher,
                published_at=excluded.published_at,
                summary=excluded.summary,
                query=excluded.query,
                raw_metadata=excluded.raw_metadata,
                origin=excluded.origin
            """,
            article_params,
        )
        cursor.execute(
            """
            INSERT INTO article_discoveries (
                article_id, provider_id, provider_article_id, discovery_profile, discovered_at, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(article_id, provider_id, discovery_profile) DO UPDATE SET
                provider_article_id = COALESCE(NULLIF(excluded.provider_article_id, ''), article_discoveries.provider_article_id),
                metadata_json = excluded.metadata_json
            """,
            discovery_params,
        )
        return not exists

    def upsert_article(self, article: NormalizedArticle) -> bool:
        """Inserts or updates a normalized article.

        Returns True if a new row was inserted, False if an existing row was updated.
        """
        max_attempts = 3
        for attempt in range(max_attempts):
            try:
                with self._connect() as conn:
                    inserted = self._insert_article_row(conn.cursor(), article)
                    conn.commit()
                    return inserted
            except sqlite3.OperationalError as e:
                if "locked" in str(e).lower() or "busy" in str(e).lower():
                    if attempt < max_attempts - 1:
                        time.sleep(0.05 * (2**attempt))
                        continue
                raise

        return False

    def upsert_articles(
        self,
        articles: List[NormalizedArticle],
        status_rows: Optional[List[Dict[str, Any]]] = None,
    ) -> int:
        """Batch upserts normalized articles inside a single transaction.

        Args:
            articles: Normalized articles to insert or update.
            status_rows: Optional provider telemetry rows written in the SAME
                transaction, so a crash cannot leave stored articles with a
                stale health snapshot. A row that omits ``new_items_inserted``
                receives this batch's inserted count.

        Returns:
            The count of newly inserted articles (ignoring updates).
        """
        if not articles and not status_rows:
            return 0

        inserted_count = 0
        max_attempts = 3

        for attempt in range(max_attempts):
            try:
                with self._connect() as conn:
                    cursor = conn.cursor()
                    for article in articles:
                        if self._insert_article_row(cursor, article):
                            inserted_count += 1
                    for status_row in status_rows or ():
                        payload = dict(status_row)
                        payload.setdefault("new_items_inserted", inserted_count)
                        self._write_source_status(cursor, **payload)
                    conn.commit()
                return inserted_count
            except sqlite3.OperationalError as e:
                if "locked" in str(e).lower() or "busy" in str(e).lower():
                    if attempt < max_attempts - 1:
                        time.sleep(0.05 * (2**attempt))
                        continue
                raise

        return inserted_count

    @staticmethod
    def _build_filters(
        query: Optional[str] = None,
        source_type: Optional[str] = None,
        publisher: Optional[str] = None,
        since_iso: Optional[str] = None,
        discovery_profile: Optional[str] = None,
    ) -> tuple[str, List[Any]]:
        """Builds the shared WHERE clause used by listing and counting queries."""
        clause = ""
        params: List[Any] = []

        if source_type:
            clause += " AND source_type = ?"
            params.append(source_type)

        if discovery_profile:
            clause += " AND id IN (SELECT article_id FROM article_discoveries WHERE discovery_profile = ?)"
            params.append(discovery_profile)

        if publisher:
            clause += " AND publisher = ?"
            params.append(publisher)

        if since_iso:
            clause += f" AND {EFFECTIVE_DATE_SQL} >= ?"
            params.append(since_iso)

        if query and query.strip():
            escaped = escape_like_literal(query.strip())
            wildcard = f"%{escaped}%"
            clause += (
                " AND (title LIKE ? ESCAPE '\\' OR summary LIKE ? ESCAPE '\\'"
                " OR query LIKE ? ESCAPE '\\' OR publisher LIKE ? ESCAPE '\\')"
            )
            params.extend([wildcard, wildcard, wildcard, wildcard])

        return clause, params

    def get_articles(
        self,
        query: Optional[str] = None,
        source_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        order_by: str = "ingested_at",
        ascending: bool = False,
        publisher: Optional[str] = None,
        since_iso: Optional[str] = None,
        discovery_profile: Optional[str] = None,
    ) -> List[NormalizedArticle]:
        """Retrieves articles with parameterized filtering, safe LIKE wildcards, and pagination."""
        with self._connect() as conn:
            cursor = conn.cursor()
            clause, params = self._build_filters(
                query, source_type, publisher, since_iso, discovery_profile
            )
            sql = SELECT_ARTICLES_SQL + clause

            direction = "ASC" if ascending else "DESC"
            col = ORDER_COLUMNS.get(order_by, "ingested_at")
            sql += f" ORDER BY {col} {direction}, id ASC LIMIT ? OFFSET ?"
            params.extend([max(limit, 1), max(offset, 0)])

            cursor.execute(sql, params)
            rows = cursor.fetchall()

            result: List[NormalizedArticle] = []
            for r in rows:
                raw_meta = {}
                if r["raw_metadata"]:
                    try:
                        raw_meta = json.loads(r["raw_metadata"])
                    except Exception as e:
                        logger.debug("Failed to decode raw_metadata for article %s: %s", r["id"], e)
                result.append(
                    NormalizedArticle(
                        id=r["id"],
                        title=r["title"],
                        url=r["url"],
                        publisher=r["publisher"],
                        published_at=r["published_at"] or "",
                        ingested_at=r["ingested_at"],
                        source_type=r["source_type"],
                        summary=r["summary"] or "",
                        language=r["language"] or "en",
                        country=r["country"] or "IN",
                        query=r["query"] or "",
                        raw_metadata=raw_meta,
                        origin=r["origin"]
                        if "origin" in r.keys() and r["origin"]
                        else (
                            r["source_type"]
                            if r["source_type"] in ("rss", "gdelt", "newsdata", "manual")
                            else "unknown"
                        ),
                    )
                )
            return result

    def count_matching_articles(
        self,
        query: Optional[str] = None,
        source_type: Optional[str] = None,
        publisher: Optional[str] = None,
        since_iso: Optional[str] = None,
        discovery_profile: Optional[str] = None,
    ) -> int:
        """Total matching records, independent of the page size in use."""
        with self._connect() as conn:
            cursor = conn.cursor()
            clause, params = self._build_filters(
                query, source_type, publisher, since_iso, discovery_profile
            )
            cursor.execute(COUNT_ARTICLES_SQL + clause, params)
            row = cursor.fetchone()
            return int(row[0]) if row else 0

    def get_distinct_publishers(self) -> List[str]:
        """Returns the publishers actually present in the datastore, most common first."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT publisher, COUNT(*) AS n FROM articles
                WHERE publisher IS NOT NULL AND TRIM(publisher) != ''
                GROUP BY publisher ORDER BY n DESC, publisher ASC
                """
            )
            return [row["publisher"] for row in cursor.fetchall()]

    def normalize_published_timestamps(self) -> Dict[str, int]:
        """Rewrites legacy non-normalized publication timestamps in place.

        Idempotent maintenance step: rows already stored as ISO-8601 UTC are
        left untouched. Returns counts so the caller can report the migration.
        """
        updated = 0
        cleared = 0
        with self._connect() as conn:
            cursor = conn.cursor()
            rows = cursor.execute("SELECT id, published_at FROM articles").fetchall()
            for row in rows:
                stored = row["published_at"] or ""
                normalized = normalize_published_at(stored)
                if normalized == stored:
                    continue
                cursor.execute(
                    "UPDATE articles SET published_at = ? WHERE id = ?", (normalized, row["id"])
                )
                updated += 1
                if stored and not normalized:
                    cleared += 1
        if updated:
            logger.info(
                "Normalized %d publication timestamp(s); %d unparseable value(s) cleared",
                updated,
                cleared,
            )
        return {"updated": updated, "cleared": cleared, "scanned": len(rows)}

    def get_article_count(self) -> int:
        """Returns the total number of articles in the datastore."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM articles")
            row = cursor.fetchone()
            return int(row[0]) if row else 0

    def get_article_by_id(self, article_id: str) -> Optional[NormalizedArticle]:
        """Retrieves a single article by its unique ID."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM articles WHERE id = ?", (article_id,))
            r = cursor.fetchone()
            if not r:
                return None
            raw_meta = {}
            if r["raw_metadata"]:
                try:
                    raw_meta = json.loads(r["raw_metadata"])
                except Exception as e:
                    logger.debug("Failed to decode raw_metadata for article %s: %s", r["id"], e)
            return NormalizedArticle(
                id=r["id"],
                title=r["title"],
                url=r["url"],
                publisher=r["publisher"],
                published_at=r["published_at"] or "",
                ingested_at=r["ingested_at"],
                source_type=r["source_type"],
                summary=r["summary"] or "",
                language=r["language"] or "en",
                country=r["country"] or "IN",
                query=r["query"] or "",
                raw_metadata=raw_meta,
                origin=r["origin"] if "origin" in r.keys() and r["origin"] else "ingested",
            )

    def _write_source_status(
        self,
        cursor: sqlite3.Cursor,
        *,
        source_name: str,
        source_type: str,
        status: str,
        items_fetched: int = 0,
        error_message: Optional[str] = None,
        http_status: Optional[int] = None,
        latency_ms: Optional[float] = None,
        new_items_inserted: int = 0,
        is_active: Optional[int] = None,
        is_ingestion: bool = True,
    ) -> None:
        """Writes one source_status row inside the caller's transaction.

        Kept private so article writes and their telemetry can commit atomically.
        Only actual ingestion attempts (``is_ingestion=True``) advance
        ``last_successful_refresh_at``; reachability probes leave any existing
        ingestion timestamp intact (or ``None`` when never ingested).
        """
        now = datetime.now(timezone.utc).isoformat()
        clean_status = status if status in VALID_PROVIDER_STATUSES else "provider_unavailable"
        last_successful = (
            now if (is_ingestion and clean_status in ("success", "no_results")) else None
        )

        # Retired sources remain inactive
        active_val = 0 if "Deccan" in source_name else (1 if is_active is None else int(is_active))

        cursor.execute(
            """
            INSERT INTO source_status (
                source_name, source_type, last_refresh_at, status, items_fetched, error_message,
                last_attempt_at, last_attempt_status, last_successful_refresh_at,
                last_http_status, last_latency_ms, new_items_inserted, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_name) DO UPDATE SET
                source_type=excluded.source_type,
                last_refresh_at=excluded.last_refresh_at,
                status=excluded.status,
                items_fetched=excluded.items_fetched,
                error_message=excluded.error_message,
                last_attempt_at=excluded.last_attempt_at,
                last_attempt_status=excluded.last_attempt_status,
                last_successful_refresh_at=COALESCE(excluded.last_successful_refresh_at, source_status.last_successful_refresh_at),
                last_http_status=excluded.last_http_status,
                last_latency_ms=excluded.last_latency_ms,
                new_items_inserted=excluded.new_items_inserted,
                is_active=excluded.is_active
            """,
            (
                source_name,
                source_type,
                now,
                clean_status,
                items_fetched,
                error_message,
                now,
                clean_status,
                last_successful,
                http_status,
                latency_ms,
                new_items_inserted,
                active_val,
            ),
        )

    def record_source_status(
        self,
        source_name: str,
        source_type: str,
        status: str,
        items_fetched: int = 0,
        error_message: Optional[str] = None,
        http_status: Optional[int] = None,
        latency_ms: Optional[float] = None,
        new_items_inserted: int = 0,
        is_active: Optional[int] = None,
        is_ingestion: bool = True,
    ) -> None:
        """Records or updates the last known outcome and operational telemetry for a source.

        Preserves existing last_successful_refresh_at if current attempt did not succeed
        or was a non-ingestion reachability probe (``is_ingestion=False``).
        """
        with self._connect() as conn:
            self._write_source_status(
                conn.cursor(),
                source_name=source_name,
                source_type=source_type,
                status=status,
                items_fetched=items_fetched,
                error_message=error_message,
                http_status=http_status,
                latency_ms=latency_ms,
                new_items_inserted=new_items_inserted,
                is_active=is_active,
                is_ingestion=is_ingestion,
            )
            conn.commit()

    def get_source_status(self, source_name: str) -> Optional[Dict[str, Any]]:
        """Returns recorded status and telemetry for a specific source."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM source_status WHERE source_name = ?", (source_name,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_provider_recent_history(self, provider_id: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Returns recent execution history records for a provider."""
        try:
            with self._connect() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT requested_at as timestamp, outcome as status, status_code as http_status, latency_ms FROM provider_request_log WHERE provider_id = ? ORDER BY requested_at DESC LIMIT ?",
                    (provider_id, limit),
                )
                rows = cursor.fetchall()
                return [dict(r) for r in rows]
        except Exception:
            return []

    def acquire_provider_slot(
        self,
        provider_id: str,
        min_interval_seconds: float = 0.0,
        failure_threshold: int = 3,
        cooldown_seconds: float = 60.0,
    ) -> Dict[str, Any]:
        """Acquire a provider slot under the durable rate gate."""
        with self._connect() as conn:
            cursor = conn.cursor()
            row = self.get_provider_runtime_state(provider_id)
            circuit_state = str(row.get("circuit_state") or "closed") if row else "closed"
            cooldown_remaining = 0.0
            if row and row.get("circuit_until"):
                try:
                    until = datetime.fromisoformat(row["circuit_until"].replace("Z", "+00:00"))
                    cooldown_remaining = max(
                        (until - datetime.now(timezone.utc)).total_seconds(), 0.0
                    )
                except Exception:
                    pass
            if circuit_state == "open" and cooldown_remaining > 0:
                return {
                    "allowed": False,
                    "circuit_state": "open",
                    "cooldown_remaining_seconds": round(cooldown_remaining, 1),
                    "wait_seconds": round(cooldown_remaining, 1),
                    "reason": f"{provider_id} cooldown active",
                }
            if min_interval_seconds > 0 and row and row.get("last_request_at"):
                try:
                    last_req = datetime.fromisoformat(row["last_request_at"].replace("Z", "+00:00"))
                    if (
                        datetime.now(timezone.utc) - last_req
                    ).total_seconds() < min_interval_seconds:
                        wait = (
                            min_interval_seconds
                            - (datetime.now(timezone.utc) - last_req).total_seconds()
                        )
                        return {
                            "allowed": False,
                            "circuit_state": circuit_state,
                            "cooldown_remaining_seconds": round(wait, 1),
                            "wait_seconds": round(wait, 1),
                            "reason": f"pacing {provider_id}",
                        }
                except Exception:
                    pass
            now_iso = datetime.now(timezone.utc).isoformat()
            cursor.execute(
                "UPDATE provider_runtime_state SET circuit_state = CASE WHEN circuit_state = 'open' THEN 'half_open' ELSE circuit_state END, last_request_at = ?, last_outcome = NULL WHERE provider_id = ?",
                (now_iso, provider_id),
            )
            conn.commit()
            return {
                "allowed": True,
                "circuit_state": circuit_state,
                "cooldown_remaining_seconds": 0.0,
                "reason": None,
            }

    def record_provider_outcome(
        self, provider_id: str, status: str, failure_threshold: int, cooldown_seconds: float
    ) -> None:
        """Record provider outcome and update circuit state."""
        now_iso = datetime.now(timezone.utc).isoformat()
        now = datetime.now(timezone.utc)
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT circuit_state, consecutive_failures, circuit_until FROM provider_runtime_state WHERE provider_id = ?",
                (provider_id,),
            )
            row = cursor.fetchone()
            if row:
                current_state, consecutive_failures, circuit_until = row[0], row[1], row[2]
            else:
                current_state, consecutive_failures, circuit_until = "closed", 0, None
            is_failure = status not in ("success", "no_results")
            if is_failure:
                consecutive_failures += 1
                if consecutive_failures >= failure_threshold and current_state != "open":
                    current_state = "open"
                    circuit_until = (now + timedelta(seconds=cooldown_seconds)).isoformat()
            else:
                current_state, consecutive_failures, circuit_until = "closed", 0, None
            cursor.execute("PRAGMA table_info(provider_runtime_state)")
            cols = [col[1] for col in cursor.fetchall()]
            if "updated_at" in cols:
                cursor.execute(
                    "INSERT INTO provider_runtime_state (provider_id, circuit_state, consecutive_failures, circuit_until, last_request_at, last_outcome, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(provider_id) DO UPDATE SET circuit_state = excluded.circuit_state, consecutive_failures = excluded.consecutive_failures, circuit_until = excluded.circuit_until, last_request_at = excluded.last_request_at, last_outcome = excluded.last_outcome, updated_at = excluded.updated_at",
                    (
                        provider_id,
                        current_state,
                        consecutive_failures,
                        circuit_until,
                        now_iso,
                        status,
                        now_iso,
                    ),
                )
            else:
                cursor.execute(
                    "INSERT INTO provider_runtime_state (provider_id, circuit_state, consecutive_failures, circuit_until, last_request_at, last_outcome) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(provider_id) DO UPDATE SET circuit_state = excluded.circuit_state, consecutive_failures = excluded.consecutive_failures, circuit_until = excluded.circuit_until, last_request_at = excluded.last_request_at, last_outcome = excluded.last_outcome",
                    (
                        provider_id,
                        current_state,
                        consecutive_failures,
                        circuit_until,
                        now_iso,
                        status,
                    ),
                )
            conn.commit()

    def reset_provider_runtime_state(self, provider_id: str) -> None:
        """Reset provider runtime state."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE provider_runtime_state SET circuit_state = 'closed', consecutive_failures = 0, circuit_until = NULL, last_request_at = NULL, last_outcome = NULL WHERE provider_id = ?",
                (provider_id,),
            )
            conn.commit()

    def get_provider_runtime_state(self, provider_id: str) -> Optional[Dict[str, Any]]:
        """Get provider runtime state."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM provider_runtime_state WHERE provider_id = ?", (provider_id,)
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_all_provider_telemetry_snapshot(
        self,
        quota_budgets: Dict[str, tuple[int, int]],
        history_limit: int = 5,
    ) -> Dict[str, Any]:
        """Batch-loads source_status, runtime_state, request history, and quota stats in one connection."""
        now = datetime.now(timezone.utc)
        iso_24h = (now - timedelta(days=1)).isoformat()
        iso_15m = (now - timedelta(minutes=15)).isoformat()
        iso_stale_cutoff = (now - timedelta(seconds=300)).isoformat()

        source_statuses: Dict[str, Dict[str, Any]] = {}
        runtime_states: Dict[str, Dict[str, Any]] = {}
        recent_history: Dict[str, List[Dict[str, Any]]] = {}
        quota_telemetry: Dict[str, Dict[str, Any]] = {}

        with self._connect() as conn:
            cursor = conn.cursor()

            cursor.execute("SELECT * FROM source_status")
            for row in cursor.fetchall():
                d = dict(row)
                source_statuses[str(d["source_name"])] = d

            try:
                cursor.execute("SELECT * FROM provider_runtime_state")
                for row in cursor.fetchall():
                    d = dict(row)
                    runtime_states[str(d["provider_id"])] = d
            except sqlite3.Error:
                pass

            try:
                cursor.execute(
                    """
                    SELECT provider_id, requested_at as timestamp, outcome as status, status_code as http_status, latency_ms
                    FROM (
                        SELECT provider_id, requested_at, outcome, status_code, latency_ms,
                               ROW_NUMBER() OVER (PARTITION BY provider_id ORDER BY requested_at DESC) AS rn
                        FROM provider_request_log
                    )
                    WHERE rn <= ?
                    ORDER BY provider_id, timestamp DESC
                    """,
                    (history_limit,),
                )
                for row in cursor.fetchall():
                    d = dict(row)
                    pid = str(d.pop("provider_id"))
                    recent_history.setdefault(pid, []).append(d)
            except sqlite3.Error:
                pass

            if quota_budgets:
                try:
                    cursor.execute(
                        """
                        SELECT provider_id,
                               COUNT(*) AS daily_requests,
                               COALESCE(SUM(credits_consumed), 0) AS daily_credits
                        FROM provider_request_log
                        WHERE requested_at >= ?
                          AND (
                            (outcome NOT IN ('reserved', 'canceled') AND credits_consumed > 0)
                            OR (outcome = 'reserved' AND requested_at >= ?)
                          )
                        GROUP BY provider_id
                        """,
                        (iso_24h, iso_stale_cutoff),
                    )
                    daily_map = {str(r[0]): (int(r[1]), int(r[2])) for r in cursor.fetchall()}

                    cursor.execute(
                        """
                        SELECT provider_id, COALESCE(SUM(credits_consumed), 0) AS used_15m
                        FROM provider_request_log
                        WHERE requested_at >= ?
                          AND (
                            (outcome NOT IN ('reserved', 'canceled') AND credits_consumed > 0)
                            OR (outcome = 'reserved' AND requested_at >= ?)
                          )
                        GROUP BY provider_id
                        """,
                        (iso_15m, iso_stale_cutoff),
                    )
                    used15_map = {str(r[0]): int(r[1]) for r in cursor.fetchall()}
                except sqlite3.Error:
                    daily_map = {}
                    used15_map = {}

                for pid, (daily_budget, rolling_15m_budget) in quota_budgets.items():
                    daily_requests, daily_credits = daily_map.get(pid, (0, 0))
                    used_15m = used15_map.get(pid, 0)
                    hist = recent_history.get(pid, [])
                    last_entry = hist[0] if hist else None
                    quota_telemetry[pid] = {
                        "provider_id": pid,
                        "daily_requests_used": daily_requests,
                        "daily_requests_budget": daily_budget,
                        "daily_credits_estimated": daily_credits,
                        "rolling_15m_used": used_15m,
                        "rolling_15m_budget": rolling_15m_budget,
                        "is_exhausted": (
                            (daily_requests >= daily_budget) or (used_15m >= rolling_15m_budget)
                        ),
                        "last_request_at": last_entry["timestamp"] if last_entry else None,
                        "last_outcome": last_entry["status"] if last_entry else None,
                    }

        return {
            "source_statuses": source_statuses,
            "runtime_states": runtime_states,
            "recent_history": recent_history,
            "quota_telemetry": quota_telemetry,
        }

    def set_feed_cache(
        self,
        url: str,
        etag: Optional[str] = None,
        status: str = "200",
        last_modified: Optional[str] = None,
    ) -> None:
        """Store feed caching metadata."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT OR REPLACE INTO feed_cache (url, etag, status, last_modified, fetched_at) VALUES (?, ?, ?, ?, ?)",
                (url, etag, status, last_modified, datetime.now(timezone.utc).isoformat()),
            )
            conn.commit()

    def get_feed_cache(self, url: str) -> Optional[Dict[str, Any]]:
        """Get feed caching metadata."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT url, etag, status, last_modified, fetched_at FROM feed_cache WHERE url = ?",
                (url,),
            )
            row = cursor.fetchone()
            return (
                {
                    "url": row[0],
                    "etag": row[1],
                    "status": row[2],
                    "last_modified": row[3],
                    "fetched_at": row[4],
                }
                if row
                else None
            )

    def claim_ingestion_run(
        self,
        execution_id: str,
        scope: str = "all",
        trigger: str = "manual",
        stale_after_seconds: float = 3600.0,
    ) -> bool:
        """Claim an ingestion run."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT status, stale_after_at FROM ingestion_runs WHERE scope = ? AND status IN ('running', 'abandoned')",
                (scope,),
            )
            row = cursor.fetchone()
            if row:
                if row[1]:
                    try:
                        if datetime.now(timezone.utc) > datetime.fromisoformat(
                            row[1].replace("Z", "+00:00")
                        ):
                            return True
                    except Exception:
                        pass
                return False
            cursor.execute(
                "INSERT INTO ingestion_runs (execution_id, scope, trigger, status, started_at, stale_after_at) VALUES (?, ?, ?, 'running', ?, ?)",
                (
                    execution_id,
                    scope,
                    trigger,
                    datetime.now(timezone.utc).isoformat(),
                    (
                        datetime.now(timezone.utc) + timedelta(seconds=stale_after_seconds)
                    ).isoformat(),
                ),
            )
            conn.commit()
            return True

    def finish_ingestion_run(self, execution: Any) -> None:
        """Finish an ingestion run."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE ingestion_runs SET status = ?, duration_seconds = (strftime('%s', 'now') - strftime('%s', started_at)), detail = ?, articles_inserted = ?, articles_received = ? WHERE execution_id = ?",
                (
                    execution.status.value,
                    json.dumps(execution.to_dict()),
                    execution.total_inserted,
                    execution.total_received,
                    execution.execution_id,
                ),
            )
            conn.commit()

    def mark_interrupted_runs(self) -> int:
        """Mark abandoned/running ingestion runs as interrupted."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE ingestion_runs SET status = 'interrupted' WHERE status IN ('running', 'abandoned')"
            )
            affected = cursor.rowcount
            conn.commit()
            return affected

    def list_ingestion_runs(
        self, limit: Optional[int] = None, scope: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List ingestion runs with optional scope filter and limit."""
        with self._connect() as conn:
            cursor = conn.cursor()
            query = "SELECT * FROM ingestion_runs"
            params: List[Any] = []
            if scope:
                query += " WHERE scope = ?"
                params.append(scope)
            query += " ORDER BY started_at DESC"
            if limit is not None:
                query += " LIMIT ?"
                params.append(int(limit))
            cursor.execute(query, params)
            return [dict(r) for r in cursor.fetchall()]

    def get_ingestion_run(self, execution_id: str) -> Optional[Dict[str, Any]]:
        """Get a specific ingestion run."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM ingestion_runs WHERE execution_id = ?", (execution_id,))
            row = cursor.fetchone()
            if not row:
                return None
            result = dict(row)
            if result.get("detail") and isinstance(result["detail"], str):
                try:
                    result["detail"] = json.loads(result["detail"])
                except Exception:
                    pass
            return result

    def upsert_articles_detailed(
        self,
        articles: List[NormalizedArticle],
        execution_id: Optional[str] = None,
        status_rows: Optional[List[Dict[str, Any]]] = None,
    ) -> Any:
        """Persist a provider batch."""
        from src.ingestion.contracts import PersistenceResult

        result = PersistenceResult(execution_id=execution_id)
        if not articles:
            return result
        for attempt in range(3):
            try:
                with self._connect() as conn:
                    cursor = conn.cursor()
                    result = self._persist_batch(cursor, articles)
                    if status_rows:
                        for row in status_rows:
                            now_iso = datetime.now(timezone.utc).isoformat()
                            cursor.execute(
                                "INSERT INTO source_status (source_name, source_type, status, items_fetched, error_message, last_http_status, last_latency_ms, is_active, last_attempt_at, last_refresh_at, last_successful_refresh_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(source_name) DO UPDATE SET status=excluded.status, items_fetched=excluded.items_fetched, error_message=excluded.error_message, last_http_status=excluded.last_http_status, last_latency_ms=excluded.last_latency_ms, is_active=excluded.is_active, last_attempt_at=excluded.last_attempt_at, last_refresh_at=excluded.last_refresh_at",
                                (
                                    row.get("source_name", ""),
                                    row.get("source_type", "rss"),
                                    row.get("status", "pending"),
                                    row.get("items_fetched", 0),
                                    row.get("error_message"),
                                    row.get("http_status"),
                                    row.get("latency_ms"),
                                    row.get("is_active", 1),
                                    now_iso,
                                    now_iso,
                                    now_iso if row.get("status") == "success" else None,
                                ),
                            )
                    conn.commit()
                return result
            except sqlite3.OperationalError as e:
                if "locked" in str(e).lower() and attempt < 2:
                    time.sleep(0.05 * (2**attempt))
                    continue
                raise
        return result

    def _persist_batch(
        self,
        cursor: sqlite3.Cursor,
        articles: List[NormalizedArticle],
        result: Optional[Any] = None,
    ) -> Any:
        """Write batch in transaction."""
        from src.ingestion.contracts import PersistenceResult

        stats = result or PersistenceResult()
        stats.received += len(articles)
        for article in articles:
            try:
                self._persist_article(cursor, article, stats)
            except Exception:
                stats.invalid += 1
        return stats

    def _persist_article(
        self, cursor: sqlite3.Cursor, article: NormalizedArticle, stats: Any
    ) -> None:
        """Persist single article."""
        title_val = article.title.strip() if isinstance(article.title, str) else "Untitled"
        publisher_val = (
            article.publisher.strip() if isinstance(article.publisher, str) else "Unknown"
        )
        raw_meta_json = json.dumps(article.raw_metadata or {})
        origin_val = (
            article.origin
            if article.origin in ("rss", "gdelt", "newsdata", "manual", "unknown")
            else (
                article.source_type
                if article.source_type in ("rss", "gdelt", "newsdata", "manual")
                else "unknown"
            )
        )
        existing = self._resolve_article_identity(
            cursor, article.id, article.url or "", article.language or "en"
        )
        exists = existing is not None
        target_id = str(existing["id"]) if existing else article.id
        cursor.execute(
            "INSERT INTO articles (id, title, url, publisher, published_at, ingested_at, source_type, summary, language, country, query, raw_metadata, origin) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET title=excluded.title, url=excluded.url, publisher=excluded.publisher, published_at=excluded.published_at, summary=excluded.summary, query=excluded.query, raw_metadata=excluded.raw_metadata, origin=excluded.origin",
            (
                target_id,
                title_val,
                article.url or "",
                publisher_val,
                article.published_at or "",
                article.ingested_at,
                article.source_type,
                article.summary or "",
                article.language or "en",
                article.country or "IN",
                article.query or "",
                raw_meta_json,
                origin_val,
            ),
        )
        prov_id = self._provider_id_for(article)
        prof = str(article.raw_metadata.get("discovery_profile", "default"))
        cursor.execute(
            "INSERT INTO article_discoveries (article_id, provider_id, provider_article_id, discovery_profile, discovered_at, metadata_json) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(article_id, provider_id, discovery_profile) DO UPDATE SET provider_article_id = COALESCE(NULLIF(excluded.provider_article_id, ''), article_discoveries.provider_article_id), metadata_json = excluded.metadata_json",
            (
                target_id,
                prov_id,
                str(article.raw_metadata.get("article_id") or ""),
                prof,
                datetime.now(timezone.utc).isoformat(),
                raw_meta_json,
            ),
        )
        if not exists:
            stats.inserted += 1
        elif existing and (
            (existing.get("title") or "") != (article.title.strip() or "Untitled")
            or (existing.get("summary") or "") != (article.summary or "")
            or (existing.get("publisher") or "") != (article.publisher.strip() or "Unknown")
            or (existing.get("published_at") or "") != (article.published_at or "")
        ):
            stats.updated += 1
        else:
            stats.duplicates += 1

    def _resolve_article_identity(
        self, cursor: sqlite3.Cursor, article_id: str, url: str, language: str
    ) -> Optional[Dict[str, Any]]:
        """Find existing article row."""
        cursor.execute(
            "SELECT id, title, summary, publisher, published_at FROM articles WHERE id = ?",
            (article_id,),
        )
        row = cursor.fetchone()
        if not row and url:
            cursor.execute(
                "SELECT id, title, summary, publisher, published_at FROM articles WHERE url = ? AND COALESCE(language, 'en') = ? LIMIT 1",
                (url, language or "en"),
            )
            row = cursor.fetchone()
        return dict(row) if row else None

    @staticmethod
    def _provider_id_for(article: NormalizedArticle) -> str:
        """Map article to provider."""
        source = article.source_type
        if source == "newsdata":
            return "newsdata_io"
        if source == "gdelt":
            return "gdelt_doc_api"
        if source == "rss":
            return str(article.raw_metadata.get("feed_id", "rss_syndicate"))
        return "manual_submission"

    def get_all_source_status(self) -> List[Dict[str, Any]]:
        """Returns all recorded source statuses ordered by most recent refresh."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM source_status ORDER BY last_refresh_at DESC")
            return [dict(r) for r in cursor.fetchall()]

    def get_sources_distribution(self) -> Dict[str, int]:
        """Returns article count grouped by source_type computed directly in SQLite."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT COALESCE(NULLIF(source_type, ''), 'unknown') AS src, COUNT(*) AS cnt
                FROM articles
                GROUP BY src
                ORDER BY cnt DESC
                """
            )
            return {row["src"]: int(row["cnt"]) for row in cursor.fetchall()}

    def get_publishers_distribution(self, limit: int = 10) -> Dict[str, int]:
        """Returns top publisher distribution computed directly in SQLite."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT publisher, COUNT(*) AS cnt
                FROM articles
                WHERE publisher IS NOT NULL AND TRIM(publisher) != ''
                GROUP BY publisher
                ORDER BY cnt DESC, publisher ASC
                LIMIT ?
                """,
                (max(int(limit), 1),),
            )
            return {row["publisher"]: int(row["cnt"]) for row in cursor.fetchall()}

    def get_active_source_count(self) -> int:
        """Returns count of active configured sources whose last attempt was successful."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT COUNT(*) FROM source_status WHERE is_active = 1 AND status = 'success'"
            )
            row = cursor.fetchone()
            return int(row[0]) if row else 0

    def get_total_configured_sources_count(self) -> int:
        """Returns count of active configured sources (excluding retired sources)."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM source_status WHERE is_active = 1")
            row = cursor.fetchone()
            return int(row[0]) if row else 0

    # --- Multi-Provider Provenance & Discovery Tracking ---

    def record_discovery(
        self,
        article_id: str,
        provider_id: str,
        provider_article_id: Optional[str] = None,
        discovery_profile: str = "default",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Records an individual discovery event for an article in an idempotent manner."""
        meta_json = json.dumps(metadata or {})
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO article_discoveries (
                    article_id, provider_id, provider_article_id, discovery_profile, discovered_at, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(article_id, provider_id, discovery_profile) DO UPDATE SET
                    provider_article_id = COALESCE(NULLIF(excluded.provider_article_id, ''), article_discoveries.provider_article_id),
                    metadata_json = excluded.metadata_json
                """,
                (
                    article_id,
                    provider_id,
                    provider_article_id or "",
                    discovery_profile,
                    now_iso,
                    meta_json,
                ),
            )
            conn.commit()

    def get_article_discoveries(self, article_id: str) -> List[Dict[str, Any]]:
        """Retrieves all recorded discovery events for a specific article."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT article_id, provider_id, provider_article_id, discovery_profile, discovered_at, metadata_json
                FROM article_discoveries
                WHERE article_id = ?
                ORDER BY discovered_at ASC
                """,
                (article_id,),
            )
            rows = cursor.fetchall()
            result = []
            for r in rows:
                meta = {}
                if r["metadata_json"]:
                    try:
                        meta = json.loads(r["metadata_json"])
                    except Exception:
                        pass
                result.append(
                    {
                        "id": r["article_id"],
                        "article_id": r["article_id"],
                        "provider_id": r["provider_id"],
                        "provider_article_id": r["provider_article_id"],
                        "discovery_profile": r["discovery_profile"],
                        "discovered_at": r["discovered_at"],
                        "metadata": meta,
                    }
                )
            return result

    # --- Quota Governance & Request Budgeting ---

    def record_provider_request(
        self,
        provider_id: str,
        profile: str,
        status_code: Optional[int],
        outcome: str,
        credits_consumed: int = 1,
        latency_ms: Optional[float] = None,
    ) -> None:
        """Logs an outgoing API provider request into persistent SQLite audit table."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO provider_request_log (
                    provider_id, profile, requested_at, status_code, outcome, credits_consumed, latency_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    provider_id,
                    profile,
                    now_iso,
                    status_code,
                    outcome,
                    credits_consumed,
                    latency_ms or 0.0,
                ),
            )
            conn.commit()

    def check_provider_budget(
        self,
        provider_id: str = "newsdata_io",
        profile: str = "default",
        daily_budget: int = 50,
        rolling_15m_budget: int = 10,
        min_interval_seconds: float = 60.0,
    ) -> tuple[bool, Optional[str]]:
        """Verifies whether an outgoing provider request complies with persistent quota budgets.

        Read-only verification without making a reservation.
        """
        now = datetime.now(timezone.utc)
        iso_24h = (now - timedelta(days=1)).isoformat()
        iso_15m = (now - timedelta(minutes=15)).isoformat()
        # Safe reservation lease (300s / 5 minutes) bounding maximum HTTP request and retry durations
        iso_stale_cutoff = (now - timedelta(seconds=300)).isoformat()

        with self._connect() as conn:
            cursor = conn.cursor()

            # 1. Daily budget check (completed dispatched calls + active unexpired reservations)
            cursor.execute(
                """
                SELECT COALESCE(SUM(credits_consumed), 0)
                FROM provider_request_log
                WHERE provider_id = ? AND requested_at >= ?
                  AND (
                    (outcome NOT IN ('reserved', 'canceled') AND credits_consumed > 0)
                    OR (outcome = 'reserved' AND requested_at >= ?)
                  )
                """,
                (provider_id, iso_24h, iso_stale_cutoff),
            )
            daily_used = cursor.fetchone()[0]
            if daily_used >= daily_budget:
                return (
                    False,
                    f"Daily request budget reached ({daily_used}/{daily_budget}). Request blocked.",
                )

            # 2. Rolling 15-minute budget check
            cursor.execute(
                """
                SELECT COALESCE(SUM(credits_consumed), 0)
                FROM provider_request_log
                WHERE provider_id = ? AND requested_at >= ?
                  AND (
                    (outcome NOT IN ('reserved', 'canceled') AND credits_consumed > 0)
                    OR (outcome = 'reserved' AND requested_at >= ?)
                  )
                """,
                (provider_id, iso_15m, iso_stale_cutoff),
            )
            used_15m = cursor.fetchone()[0]
            if used_15m >= rolling_15m_budget:
                return (
                    False,
                    f"Rolling 15-minute budget reached ({used_15m}/{rolling_15m_budget}). Please wait.",
                )

            # 3. Minimum refresh interval for this profile
            if min_interval_seconds > 0:
                cursor.execute(
                    """
                    SELECT requested_at FROM provider_request_log
                    WHERE provider_id = ? AND profile = ?
                      AND outcome != 'canceled'
                    ORDER BY requested_at DESC LIMIT 1
                    """,
                    (provider_id, profile),
                )
                last_row = cursor.fetchone()
                if last_row and last_row[0]:
                    try:
                        last_time = datetime.fromisoformat(last_row[0])
                        if last_time.tzinfo is None:
                            last_time = last_time.replace(tzinfo=timezone.utc)
                        elapsed = (now - last_time).total_seconds()
                        if elapsed < min_interval_seconds:
                            return (
                                False,
                                f"Minimum interval between {profile} refreshes not elapsed ({elapsed:.1f}s < {min_interval_seconds:.0f}s).",
                            )
                    except Exception:
                        pass

        return True, None

    def reserve_provider_budget(
        self,
        provider_id: str = "newsdata_io",
        profile: str = "default",
        daily_budget: int = 50,
        rolling_15m_budget: int = 10,
        min_interval_seconds: float = 60.0,
        credits: int = 1,
    ) -> tuple[bool, Optional[str], Optional[int]]:
        """Atomically checks quota budgets and reserves a request row across processes.

        Guarantees that simultaneous requests across multiple Uvicorn workers or
        separate processes cannot exceed daily or 15-minute quota limits.

        Returns:
            (allowed: bool, reason_if_blocked: Optional[str], reservation_id: Optional[int])
        """
        now = datetime.now(timezone.utc)
        iso_24h = (now - timedelta(days=1)).isoformat()
        iso_15m = (now - timedelta(minutes=15)).isoformat()
        # Safe reservation lease (300s / 5 minutes) bounding maximum HTTP request and retry durations
        iso_stale_cutoff = (now - timedelta(seconds=300)).isoformat()

        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("BEGIN IMMEDIATE")

            # 1. Daily budget check (completed calls + active unexpired reservations)
            cursor.execute(
                """
                SELECT COALESCE(SUM(credits_consumed), 0)
                FROM provider_request_log
                WHERE provider_id = ? AND requested_at >= ?
                  AND (
                    (outcome NOT IN ('reserved', 'canceled') AND credits_consumed > 0)
                    OR (outcome = 'reserved' AND requested_at >= ?)
                  )
                """,
                (provider_id, iso_24h, iso_stale_cutoff),
            )
            daily_used = cursor.fetchone()[0]
            if daily_used + credits > daily_budget:
                conn.rollback()
                return (
                    False,
                    f"Daily request budget reached ({daily_used}/{daily_budget}). Request blocked.",
                    None,
                )

            # 2. Rolling 15-minute budget check
            cursor.execute(
                """
                SELECT COALESCE(SUM(credits_consumed), 0)
                FROM provider_request_log
                WHERE provider_id = ? AND requested_at >= ?
                  AND (
                    (outcome NOT IN ('reserved', 'canceled') AND credits_consumed > 0)
                    OR (outcome = 'reserved' AND requested_at >= ?)
                  )
                """,
                (provider_id, iso_15m, iso_stale_cutoff),
            )
            used_15m = cursor.fetchone()[0]
            if used_15m + credits > rolling_15m_budget:
                conn.rollback()
                return (
                    False,
                    f"Rolling 15-minute budget reached ({used_15m}/{rolling_15m_budget}). Please wait.",
                    None,
                )

            # 3. Minimum refresh interval for this profile
            if min_interval_seconds > 0:
                cursor.execute(
                    """
                    SELECT requested_at FROM provider_request_log
                    WHERE provider_id = ? AND profile = ?
                      AND outcome != 'canceled'
                    ORDER BY requested_at DESC LIMIT 1
                    """,
                    (provider_id, profile),
                )
                last_row = cursor.fetchone()
                if last_row and last_row[0]:
                    try:
                        last_time = datetime.fromisoformat(last_row[0])
                        if last_time.tzinfo is None:
                            last_time = last_time.replace(tzinfo=timezone.utc)
                        elapsed = (now - last_time).total_seconds()
                        if elapsed < min_interval_seconds:
                            conn.rollback()
                            return (
                                False,
                                f"Minimum interval between {profile} refreshes not elapsed ({elapsed:.1f}s < {min_interval_seconds:.0f}s).",
                                None,
                            )
                    except Exception:
                        pass

            # Atomically insert reservation row
            cursor.execute(
                """
                INSERT INTO provider_request_log (
                    provider_id, profile, requested_at, status_code, outcome, credits_consumed, latency_ms
                ) VALUES (?, ?, ?, NULL, 'reserved', ?, 0.0)
                """,
                (provider_id, profile, now.isoformat(), credits),
            )
            reservation_id = cursor.lastrowid
            conn.commit()
            return True, None, reservation_id

    def finalize_provider_request(
        self,
        reservation_id: int,
        status_code: Optional[int],
        outcome: str,
        latency_ms: float = 0.0,
        credits_consumed: Optional[int] = None,
    ) -> None:
        """Updates a reserved provider request with its final outcome and consumed credits.

        Conservative quota accounting:
        Ambiguous outcomes (timeouts, connection resets, 5xx) are conservatively billed as consumed
        (1 credit). Only demonstrably undispatched requests (outcome == 'canceled') are refunded with 0 credits.
        """
        if credits_consumed is None:
            if outcome == "canceled":
                actual_credits = 0
            else:
                actual_credits = 1
        else:
            actual_credits = credits_consumed

        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE provider_request_log
                SET status_code = ?,
                    outcome = ?,
                    credits_consumed = ?,
                    latency_ms = ?
                WHERE id = ?
                """,
                (status_code, outcome, actual_credits, latency_ms, reservation_id),
            )
            conn.commit()

    def get_provider_quota_telemetry(
        self,
        provider_id: str = "newsdata_io",
        daily_budget: int = 50,
        rolling_15m_budget: int = 10,
    ) -> Dict[str, Any]:
        """Returns real-time usage metrics from the persistent request log."""
        now = datetime.now(timezone.utc)
        iso_24h = (now - timedelta(days=1)).isoformat()
        iso_15m = (now - timedelta(minutes=15)).isoformat()
        iso_stale_cutoff = (now - timedelta(seconds=300)).isoformat()

        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT COUNT(*), COALESCE(SUM(credits_consumed), 0)
                FROM provider_request_log
                WHERE provider_id = ? AND requested_at >= ?
                  AND (
                    (outcome NOT IN ('reserved', 'canceled') AND credits_consumed > 0)
                    OR (outcome = 'reserved' AND requested_at >= ?)
                  )
                """,
                (provider_id, iso_24h, iso_stale_cutoff),
            )
            d_row = cursor.fetchone()
            daily_requests = d_row[0] if d_row else 0
            daily_credits = d_row[1] if d_row else 0

            cursor.execute(
                """
                SELECT COALESCE(SUM(credits_consumed), 0)
                FROM provider_request_log
                WHERE provider_id = ? AND requested_at >= ?
                  AND (
                    (outcome NOT IN ('reserved', 'canceled') AND credits_consumed > 0)
                    OR (outcome = 'reserved' AND requested_at >= ?)
                  )
                """,
                (provider_id, iso_15m, iso_stale_cutoff),
            )
            r_15m = cursor.fetchone()
            used_15m = r_15m[0] if r_15m else 0

            cursor.execute(
                "SELECT requested_at, outcome FROM provider_request_log WHERE provider_id = ? ORDER BY requested_at DESC LIMIT 1",
                (provider_id,),
            )
            last_req = cursor.fetchone()

        return {
            "provider_id": provider_id,
            "daily_requests_used": daily_requests,
            "daily_requests_budget": daily_budget,
            "daily_credits_estimated": daily_credits,
            "rolling_15m_used": used_15m,
            "rolling_15m_budget": rolling_15m_budget,
            "is_exhausted": (daily_requests >= daily_budget) or (used_15m >= rolling_15m_budget),
            "last_request_at": last_req[0] if last_req else None,
            "last_outcome": last_req[1] if last_req else None,
        }

    # --- Full-Text Search (FTS5) Maintenance & Integrity ---

    def rebuild_fts_indexes(self) -> Dict[str, Any]:
        """Rebuilds FTS5 indexes from the underlying tables.

        Guarantees that index corruption or drift can be safely healed
        without data loss.
        """
        with self._connect() as conn:
            cursor = conn.cursor()
            articles_rebuilt = False
            fact_checks_rebuilt = False

            # Check if articles_fts exists
            cursor.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='articles_fts'")
            if cursor.fetchone():
                # For standalone FTS5 tables, repopulating from canonical tables guarantees
                # all missing/orphaned/stale records are completely synchronized.
                cursor.execute("DELETE FROM articles_fts")
                cursor.execute(
                    """
                    INSERT INTO articles_fts(id, title, summary, publisher)
                    SELECT id, title, COALESCE(summary, ''), COALESCE(publisher, '')
                    FROM articles
                    """
                )
                cursor.execute("INSERT INTO articles_fts(articles_fts) VALUES('optimize')")
                articles_rebuilt = True

            # Check if fact_check_claims_fts exists
            cursor.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='fact_check_claims_fts'"
            )
            if cursor.fetchone():
                cursor.execute("DELETE FROM fact_check_claims_fts")
                cursor.execute(
                    """
                    INSERT INTO fact_check_claims_fts(id, claim_text, claimant, explanation, publisher_name)
                    SELECT id, claim_text, COALESCE(claimant, ''),
                           COALESCE(json_extract(raw_metadata, '$.explanation'), ''),
                           COALESCE(publisher_name, '')
                    FROM fact_check_claims
                    """
                )
                cursor.execute(
                    "INSERT INTO fact_check_claims_fts(fact_check_claims_fts) VALUES('optimize')"
                )
                fact_checks_rebuilt = True

        return {
            "success": True,
            "articles_fts_rebuilt": articles_rebuilt,
            "fact_check_claims_fts_rebuilt": fact_checks_rebuilt,
        }

    def check_fts_integrity(self, detailed: bool = False) -> Dict[str, Any]:
        """Runs integrity-check on FTS5 virtual tables and compares relational vs FTS identities."""
        with self._connect() as conn:
            cursor = conn.cursor()
            articles_fts_ok = False
            fc_fts_ok = False
            articles_indexed = 0
            articles_relational = 0
            missing_articles = 0
            orphaned_articles = 0

            fc_indexed = 0
            fc_relational = 0
            missing_fc = 0
            orphaned_fc = 0

            cursor.execute("SELECT id FROM articles")
            article_rel_ids = {r[0] for r in cursor.fetchall()}
            articles_relational = len(article_rel_ids)

            cursor.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='articles_fts'")
            if cursor.fetchone():
                try:
                    cursor.execute(
                        "INSERT INTO articles_fts(articles_fts) VALUES('integrity-check')"
                    )
                    articles_fts_ok = True
                except Exception as exc:
                    logger.warning("articles_fts integrity check failed: %s", exc)
                cursor.execute("SELECT id FROM articles_fts")
                article_fts_ids = {r[0] for r in cursor.fetchall()}
                articles_indexed = len(article_fts_ids)
                missing_articles = len(article_rel_ids - article_fts_ids)
                orphaned_articles = len(article_fts_ids - article_rel_ids)

            fc_rel_ids: set[str] = set()
            cursor.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='fact_check_claims'"
            )
            if cursor.fetchone():
                cursor.execute("SELECT id FROM fact_check_claims")
                fc_rel_ids = {r[0] for r in cursor.fetchall()}
                fc_relational = len(fc_rel_ids)

            cursor.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='fact_check_claims_fts'"
            )
            if cursor.fetchone():
                try:
                    cursor.execute(
                        "INSERT INTO fact_check_claims_fts(fact_check_claims_fts) VALUES('integrity-check')"
                    )
                    fc_fts_ok = True
                except Exception as exc:
                    logger.warning("fact_check_claims_fts integrity check failed: %s", exc)
                cursor.execute("SELECT id FROM fact_check_claims_fts")
                fc_fts_ids = {r[0] for r in cursor.fetchall()}
                fc_indexed = len(fc_fts_ids)
                missing_fc = len(fc_rel_ids - fc_fts_ids)
                orphaned_fc = len(fc_fts_ids - fc_rel_ids)

        is_consistent = (
            articles_fts_ok
            and fc_fts_ok
            and missing_articles == 0
            and orphaned_articles == 0
            and missing_fc == 0
            and orphaned_fc == 0
        )

        return {
            "articles_fts_healthy": articles_fts_ok,
            "articles_indexed_count": articles_indexed,
            "articles_relational_count": articles_relational,
            "articles_missing_count": missing_articles,
            "articles_orphaned_count": orphaned_articles,
            "fact_checks_fts_healthy": fc_fts_ok,
            "fact_checks_indexed_count": fc_indexed,
            "fact_checks_relational_count": fc_relational,
            "fact_checks_missing_count": missing_fc,
            "fact_checks_orphaned_count": orphaned_fc,
            "all_healthy": is_consistent,
        }

    # --- Fact-Check Claims Storage Methods ---

    def insert_fact_check_claim(self, claim: FactCheckClaimRecord) -> bool:
        """Inserts a single fact-check claim record."""
        return self.upsert_fact_check_claims([claim]) > 0

    def upsert_fact_check_claims(self, claims: List[FactCheckClaimRecord]) -> int:
        """Upserts a batch of fact check claims with conflict handling."""
        if not claims:
            return 0
        inserted = 0
        with self._connect() as conn:
            cursor = conn.cursor()
            for c in claims:
                raw_meta = json.dumps(c.raw_metadata or {})
                cursor.execute(
                    """
                    INSERT INTO fact_check_claims (
                        id, claim_text, claimant, claim_date, rating_text,
                        rating_standardized, publisher_name, publisher_site,
                        fact_check_url, review_date, language_code,
                        matched_article_id, retrieved_at, raw_metadata
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        claim_text=excluded.claim_text,
                        claimant=excluded.claimant,
                        claim_date=excluded.claim_date,
                        rating_text=excluded.rating_text,
                        rating_standardized=excluded.rating_standardized,
                        publisher_name=excluded.publisher_name,
                        publisher_site=excluded.publisher_site,
                        fact_check_url=excluded.fact_check_url,
                        review_date=excluded.review_date,
                        language_code=excluded.language_code,
                        raw_metadata=excluded.raw_metadata
                    """,
                    (
                        c.id,
                        c.claim_text,
                        c.claimant,
                        c.claim_date,
                        c.rating_text,
                        c.rating_standardized,
                        c.publisher_name,
                        c.publisher_site,
                        c.fact_check_url,
                        c.review_date,
                        c.language_code or "en",
                        c.matched_article_id,
                        c.retrieved_at,
                        raw_meta,
                    ),
                )
                if cursor.rowcount > 0:
                    inserted += 1
        return inserted

    def get_fact_check_claims(self, limit: int = 50, offset: int = 0) -> List[FactCheckClaimRecord]:
        """Retrieves paginated fact-check claims."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT
                    id, claim_text, claimant, claim_date, rating_text,
                    rating_standardized, publisher_name, publisher_site,
                    fact_check_url, review_date, language_code,
                    matched_article_id, retrieved_at, raw_metadata
                FROM fact_check_claims
                ORDER BY review_date DESC, retrieved_at DESC, id ASC
                LIMIT ? OFFSET ?
                """,
                (max(limit, 1), max(offset, 0)),
            )
            rows = cursor.fetchall()
            results = []
            for r in rows:
                meta = {}
                if r["raw_metadata"]:
                    try:
                        meta = json.loads(r["raw_metadata"])
                    except Exception:
                        meta = {}
                results.append(
                    FactCheckClaimRecord(
                        id=r["id"],
                        claim_text=r["claim_text"],
                        claimant=r["claimant"],
                        claim_date=r["claim_date"],
                        rating_text=r["rating_text"],
                        rating_standardized=r["rating_standardized"],
                        publisher_name=r["publisher_name"],
                        publisher_site=r["publisher_site"],
                        fact_check_url=r["fact_check_url"],
                        review_date=r["review_date"],
                        language_code=r["language_code"],
                        matched_article_id=r["matched_article_id"],
                        retrieved_at=r["retrieved_at"],
                        raw_metadata=meta,
                    )
                )
            return results

    def count_fact_check_claims(self) -> int:
        """Returns total number of stored fact-check claims."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM fact_check_claims")
            row = cursor.fetchone()
            return int(row[0]) if row else 0

    def save_story_clusters(self, clusters: List[Dict[str, Any]]) -> None:
        """Transactionally persists story clusters and member article relationships."""
        if not clusters:
            return
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cursor = conn.cursor()
            for c in clusters:
                pa = c["primary_article"]
                cursor.execute(
                    """
                    INSERT INTO story_clusters (
                        cluster_id, canonical_title, summary, primary_article_id,
                        article_count, distinct_publisher_count, estimated_origin_count,
                        first_observed_at, latest_observed_at, explanation, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(cluster_id) DO UPDATE SET
                        canonical_title = excluded.canonical_title,
                        summary = excluded.summary,
                        primary_article_id = excluded.primary_article_id,
                        article_count = excluded.article_count,
                        distinct_publisher_count = excluded.distinct_publisher_count,
                        estimated_origin_count = excluded.estimated_origin_count,
                        first_observed_at = excluded.first_observed_at,
                        latest_observed_at = excluded.latest_observed_at,
                        explanation = excluded.explanation,
                        updated_at = excluded.updated_at
                    """,
                    (
                        c["cluster_id"],
                        c["canonical_title"],
                        c.get("summary", ""),
                        pa.id if pa else None,
                        c["total_article_count"],
                        c["distinct_publisher_count"],
                        c["identifiable_origin_count"],
                        c.get("first_observed_at"),
                        c.get("latest_observed_at"),
                        c.get("explanation", ""),
                        now_iso,
                    ),
                )
                cursor.execute(
                    "DELETE FROM story_cluster_articles WHERE cluster_id = ?",
                    (c["cluster_id"],),
                )
                for m in c.get("members", []):
                    art = m["article"]
                    cursor.execute(
                        """
                        INSERT INTO story_cluster_articles (
                            cluster_id, article_id, is_primary, similarity_score,
                            title_similarity, description_similarity, keyword_overlap,
                            relationship_type, relationship_confidence, evidence_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            c["cluster_id"],
                            art.id,
                            1 if m.get("is_primary") else 0,
                            float(m.get("similarity", 0.0)),
                            float(m.get("title_similarity", 0.0)),
                            float(m["description_similarity"])
                            if m.get("description_similarity") is not None
                            else 0.0,
                            float(m.get("keyword_overlap", 0.0)),
                            m.get("relationship", "unknown_relationship"),
                            float(m.get("relationship_confidence", 0.0)),
                            json.dumps(
                                {
                                    "evidence": m.get("evidence", []),
                                    "wire_agency": m.get("wire_agency"),
                                    "is_deterministic_fact": bool(m.get("is_deterministic_fact")),
                                }
                            ),
                        ),
                    )
            conn.commit()

    def save_topics(self, topics: List[Dict[str, Any]]) -> None:
        """Transactionally persists normalized topics and article/story associations."""
        if not topics:
            return
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cursor = conn.cursor()
            for t in topics:
                cursor.execute(
                    """
                    INSERT INTO topics (
                        topic_id, name, normalized_slug, keywords_json, entities_json,
                        first_observed_at, latest_observed_at, total_articles,
                        distinct_publishers, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(topic_id) DO UPDATE SET
                        name = excluded.name,
                        keywords_json = excluded.keywords_json,
                        entities_json = excluded.entities_json,
                        first_observed_at = excluded.first_observed_at,
                        latest_observed_at = excluded.latest_observed_at,
                        total_articles = excluded.total_articles,
                        distinct_publishers = excluded.distinct_publishers,
                        updated_at = excluded.updated_at
                    """,
                    (
                        t["topic_id"],
                        t["name"],
                        t["normalized_slug"],
                        json.dumps(t.get("keywords", [])),
                        json.dumps(t.get("entities", [])),
                        t.get("first_observed_at"),
                        t.get("latest_observed_at"),
                        int(t.get("total_articles", 0)),
                        int(t.get("distinct_publishers", 0)),
                        now_iso,
                    ),
                )
                cursor.execute("DELETE FROM topic_articles WHERE topic_id = ?", (t["topic_id"],))
                for link in t.get("article_links", []):
                    cursor.execute(
                        """
                        INSERT INTO topic_articles (
                            topic_id, article_id, relevance_score, matched_terms_json
                        ) VALUES (?, ?, ?, ?)
                        """,
                        (
                            t["topic_id"],
                            link["article_id"],
                            float(link.get("relevance_score", 0.0)),
                            json.dumps(link.get("matched_terms", [])),
                        ),
                    )
                cursor.execute(
                    "DELETE FROM topic_story_clusters WHERE topic_id = ?", (t["topic_id"],)
                )
                for cid in t.get("story_cluster_ids", []):
                    cursor.execute(
                        """
                        INSERT OR IGNORE INTO topic_story_clusters (
                            topic_id, cluster_id, relevance_score
                        ) VALUES (?, ?, ?)
                        """,
                        (t["topic_id"], cid, 1.0),
                    )
            conn.commit()

    def save_investigation(
        self,
        investigation_id: str,
        source_type: str,
        source_id: str,
        title: str,
        dossier: Dict[str, Any],
    ) -> None:
        """Persists a generated investigation dossier."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO investigations (
                    investigation_id, source_type, source_id, title,
                    dossier_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(investigation_id) DO UPDATE SET
                    title = excluded.title,
                    dossier_json = excluded.dossier_json,
                    updated_at = excluded.updated_at
                """,
                (
                    investigation_id,
                    source_type,
                    source_id,
                    title,
                    json.dumps(dossier, default=str),
                    dossier.get("created_at", now_iso),
                    now_iso,
                ),
            )
            conn.commit()

    def get_investigation(self, investigation_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a persisted investigation dossier by ID."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT investigation_id, source_type, source_id, title, dossier_json, created_at, updated_at
                FROM investigations WHERE investigation_id = ?
                """,
                (investigation_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return {
                "investigation_id": row["investigation_id"],
                "source_type": row["source_type"],
                "source_id": row["source_id"],
                "title": row["title"],
                "dossier": json.loads(row["dossier_json"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }

    def list_investigations(self, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
        """Lists stored investigations ordered by most recently updated."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT investigation_id, source_type, source_id, title, created_at, updated_at
                FROM investigations
                ORDER BY updated_at DESC
                LIMIT ? OFFSET ?
                """,
                (max(1, limit), max(0, offset)),
            )
            return [dict(r) for r in cursor.fetchall()]
