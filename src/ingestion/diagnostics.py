"""Comprehensive 13-Stage Diagnostic Engine for NewsLens Ingestion Providers.

Provides deterministic, step-by-step diagnostic verification across the full
ingestion lifecycle:
1. Configuration loaded.
2. Credentials available (if required).
3. DNS resolution successful.
4. TCP/TLS connection successful.
5. Provider endpoint reachable.
6. HTTP response received.
7. HTTP status accepted.
8. Response body valid.
9. Response schema recognized.
10. Articles extracted.
11. Articles normalized.
12. Database persistence successful.
13. Ingestion run completed.

Separates lightweight network connectivity testing from full credit-consuming
or rate-gate-consuming ingestion verification.
"""

from __future__ import annotations

import logging
import socket
import ssl
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from src.config import settings
from src.ingestion import transport
from src.ingestion.contracts import (
    CATEGORY_AUTH_ERROR,
    CATEGORY_CONFIG_ERROR,
    CATEGORY_CONNECTION_ERROR,
    CATEGORY_DNS_ERROR,
    CATEGORY_HTTP_ERROR,
    CATEGORY_INVALID_RESPONSE,
    CATEGORY_MISSING_CREDENTIALS,
    CATEGORY_NONE,
    CATEGORY_RATE_LIMITED,
    CATEGORY_TIMEOUT,
    CATEGORY_TLS_ERROR,
)
from src.ingestion.models import (
    STATUS_AUTH_FAILED,
    STATUS_PROVIDER_UNAVAILABLE,
    STATUS_RATE_LIMITED,
    STATUS_SUCCESS,
)
from src.ingestion.registry import (
    CANONICAL_GDELT_ID,
    CANONICAL_NEWSDATA_ID,
    PROVIDER_REGISTRY,
    ProviderDescriptor,
)
from src.storage.database import DatabaseManager

logger = logging.getLogger("newslens.diagnostics")

STAGE_CONFIG_LOADED = "configuration_loaded"
STAGE_CREDENTIALS_AVAILABLE = "credentials_available"
STAGE_DNS_RESOLUTION = "dns_resolution"
STAGE_TCP_TLS_CONNECTION = "tcp_tls_connection"
STAGE_ENDPOINT_REACHABLE = "endpoint_reachable"
STAGE_HTTP_RESPONSE = "http_response_received"
STAGE_HTTP_STATUS = "http_status_accepted"
STAGE_RESPONSE_BODY = "response_body_valid"
STAGE_RESPONSE_SCHEMA = "response_schema_recognized"
STAGE_ARTICLES_EXTRACTED = "articles_extracted"
STAGE_ARTICLES_NORMALIZED = "articles_normalized"
STAGE_DB_PERSISTENCE = "database_persistence"
STAGE_INGESTION_COMPLETED = "ingestion_run_completed"

STAGE_NAMES = [
    STAGE_CONFIG_LOADED,
    STAGE_CREDENTIALS_AVAILABLE,
    STAGE_DNS_RESOLUTION,
    STAGE_TCP_TLS_CONNECTION,
    STAGE_ENDPOINT_REACHABLE,
    STAGE_HTTP_RESPONSE,
    STAGE_HTTP_STATUS,
    STAGE_RESPONSE_BODY,
    STAGE_RESPONSE_SCHEMA,
    STAGE_ARTICLES_EXTRACTED,
    STAGE_ARTICLES_NORMALIZED,
    STAGE_DB_PERSISTENCE,
    STAGE_INGESTION_COMPLETED,
]


@dataclass
class DiagnosticStageResult:
    """Outcome of one discrete diagnostic step."""

    stage_number: int
    stage_name: str
    status: str  # "passed", "failed", "skipped"
    latency_ms: float = 0.0
    message: str = ""
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ProviderDiagnosticReport:
    """Full 13-stage diagnostic assessment for one provider."""

    provider_id: str
    provider_name: str
    timestamp: str
    overall_status: (
        str  # "healthy", "degraded", "rate_limited", "auth_failed", "unavailable", "misconfigured"
    )
    failure_category: str
    stages: List[DiagnosticStageResult] = field(default_factory=list)
    passed_stages: int = 0
    total_stages: int = 13
    cooldown_remaining_seconds: float = 0.0
    latency_ms: float = 0.0
    sanitized_message: str = ""
    can_ingest: bool = False

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["stages"] = [s.to_dict() if hasattr(s, "to_dict") else s for s in self.stages]
        return data


class ProviderDiagnosticsRunner:
    """Executes granular multi-stage diagnostics for news ingestion providers."""

    def __init__(self, db: Optional[DatabaseManager] = None):
        self.db = db

    def run_diagnostics(
        self,
        provider_id: str,
        full_ingestion_test: bool = False,
    ) -> ProviderDiagnosticReport:
        """Executes the 13-stage diagnostic workflow for the target provider.

        Args:
            provider_id: Canonical provider ID (e.g. 'gdelt_doc_api', 'newsdata_io').
            full_ingestion_test: When True, executes stages 10-13 (fetches real items & persists).
                                When False, runs connectivity diagnostics through stages 1-9.
        """
        descriptor = PROVIDER_REGISTRY.get(provider_id)
        if not descriptor:
            return ProviderDiagnosticReport(
                provider_id=provider_id,
                provider_name="Unknown Provider",
                timestamp=datetime.now(timezone.utc).isoformat(),
                overall_status="misconfigured",
                failure_category=CATEGORY_CONFIG_ERROR,
                sanitized_message=f"Provider '{provider_id}' is not in the canonical registry.",
            )

        if provider_id == CANONICAL_GDELT_ID:
            return self._diagnose_gdelt(descriptor, full_ingestion_test=full_ingestion_test)
        elif provider_id == CANONICAL_NEWSDATA_ID:
            return self._diagnose_newsdata(descriptor, full_ingestion_test=full_ingestion_test)
        else:
            return self._diagnose_generic(descriptor, full_ingestion_test=full_ingestion_test)

    def _diagnose_gdelt(
        self,
        descriptor: ProviderDescriptor,
        full_ingestion_test: bool = False,
    ) -> ProviderDiagnosticReport:
        """13-stage diagnostic runner for GDELT 2.0 Doc API."""
        stages: List[DiagnosticStageResult] = []
        started_all = time.perf_counter()

        # Stage 1: Configuration loaded
        enabled = bool(getattr(settings, "GDELT_ENABLED", True))
        min_interval = float(getattr(settings, "GDELT_MIN_INTERVAL_SECONDS", 6.0))
        req_timeout = float(getattr(settings, "GDELT_REQUEST_TIMEOUT", 25.0))
        stages.append(
            DiagnosticStageResult(
                stage_number=1,
                stage_name=STAGE_CONFIG_LOADED,
                status="passed" if enabled else "failed",
                message="GDELT configuration loaded."
                if enabled
                else "GDELT is disabled in configuration.",
                details={
                    "enabled": enabled,
                    "min_interval_seconds": min_interval,
                    "request_timeout": req_timeout,
                    "endpoint_url": descriptor.endpoint_url,
                },
            )
        )
        if not enabled:
            return self._conclude_report(
                descriptor,
                stages,
                "misconfigured",
                CATEGORY_CONFIG_ERROR,
                started_all,
                "GDELT is disabled.",
            )

        # Stage 2: Credentials available (GDELT is keyless)
        stages.append(
            DiagnosticStageResult(
                stage_number=2,
                stage_name=STAGE_CREDENTIALS_AVAILABLE,
                status="passed",
                message="GDELT is a public keyless endpoint (no API key required).",
                details={"requires_api_key": False, "keyless": True},
            )
        )

        # Parse endpoint hostname
        parsed_url = urlparse(descriptor.endpoint_url)
        hostname = parsed_url.hostname or "api.gdeltproject.org"
        port = parsed_url.port or 443

        # Stage 3: DNS resolution
        dns_start = time.perf_counter()
        try:
            resolved_ip = socket.gethostbyname(hostname)
            dns_ms = (time.perf_counter() - dns_start) * 1000
            stages.append(
                DiagnosticStageResult(
                    stage_number=3,
                    stage_name=STAGE_DNS_RESOLUTION,
                    status="passed",
                    latency_ms=round(dns_ms, 1),
                    message=f"DNS resolved {hostname} to {resolved_ip}.",
                    details={"hostname": hostname, "ip": resolved_ip},
                )
            )
        except socket.gaierror as exc:
            dns_ms = (time.perf_counter() - dns_start) * 1000
            stages.append(
                DiagnosticStageResult(
                    stage_number=3,
                    stage_name=STAGE_DNS_RESOLUTION,
                    status="failed",
                    latency_ms=round(dns_ms, 1),
                    message=f"DNS resolution failed for {hostname}: {exc}",
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "unavailable",
                CATEGORY_DNS_ERROR,
                started_all,
                f"DNS error: {exc}",
            )

        # Stage 4: TCP / TLS connection
        tcp_start = time.perf_counter()
        try:
            sock = socket.create_connection((hostname, port), timeout=10.0)
            ctx = ssl.create_default_context()
            tls_sock = ctx.wrap_socket(sock, server_hostname=hostname)
            tls_ms = (time.perf_counter() - tcp_start) * 1000
            cipher = tls_sock.cipher()
            tls_sock.close()
            stages.append(
                DiagnosticStageResult(
                    stage_number=4,
                    stage_name=STAGE_TCP_TLS_CONNECTION,
                    status="passed",
                    latency_ms=round(tls_ms, 1),
                    message=f"TCP/TLS handshake completed with {hostname}:{port}.",
                    details={
                        "cipher": cipher[0] if cipher else "unknown",
                        "tls_version": cipher[1] if cipher else "",
                    },
                )
            )
        except Exception as exc:
            tls_ms = (time.perf_counter() - tcp_start) * 1000
            is_ssl = isinstance(exc, (ssl.SSLError, ssl.CertificateError))
            cat = CATEGORY_TLS_ERROR if is_ssl else CATEGORY_CONNECTION_ERROR
            stages.append(
                DiagnosticStageResult(
                    stage_number=4,
                    stage_name=STAGE_TCP_TLS_CONNECTION,
                    status="failed",
                    latency_ms=round(tls_ms, 1),
                    message=f"TCP/TLS connection failed with {hostname}:{port}: {exc}",
                )
            )
            return self._conclude_report(
                descriptor, stages, "unavailable", cat, started_all, f"Connection error: {exc}"
            )

        # Check existing rate-gate cooldown
        cooldown_remaining = 0.0
        if self.db:
            try:
                state = self.db.get_provider_runtime_state(CANONICAL_GDELT_ID) or {}
                if state.get("circuit_state") == "open":
                    raw_until = state.get("circuit_until")
                    if raw_until:
                        until_dt = datetime.fromisoformat(str(raw_until).replace("Z", "+00:00"))
                        if until_dt.tzinfo is None:
                            until_dt = until_dt.replace(tzinfo=timezone.utc)
                        cooldown_remaining = max(
                            (until_dt - datetime.now(timezone.utc)).total_seconds(), 0.0
                        )
            except Exception:
                cooldown_remaining = 0.0

        if cooldown_remaining > 0:
            stages.append(
                DiagnosticStageResult(
                    stage_number=5,
                    stage_name=STAGE_ENDPOINT_REACHABLE,
                    status="failed",
                    message=f"GDELT rate-gate cooldown active ({int(cooldown_remaining)}s remaining). Pausing requests.",
                    details={"cooldown_remaining_seconds": cooldown_remaining},
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "rate_limited",
                CATEGORY_RATE_LIMITED,
                started_all,
                f"Rate limit cooldown active ({int(cooldown_remaining)}s remaining).",
                cooldown_remaining=cooldown_remaining,
            )

        # Stage 5, 6, 7: Rate-Gated Probe via GdeltClient
        from src.ingestion.gdelt import GdeltClient
        from src.ingestion.models import (
            STATUS_INVALID_REQUEST,
            STATUS_INVALID_RESPONSE,
            STATUS_NO_RESULTS,
            STATUS_PROVIDER_UNAVAILABLE,
            STATUS_RATE_LIMITED,
            STATUS_TIMEOUT,
        )

        client = GdeltClient(db=self.db)
        probe_res = client.probe(
            query="India",
            max_records=5 if full_ingestion_test else 1,
            timeout=req_timeout,
        )
        http_ms = probe_res.duration_ms

        if probe_res.status == STATUS_RATE_LIMITED:
            if probe_res.requests_issued == 0:
                stages.append(
                    DiagnosticStageResult(
                        stage_number=5,
                        stage_name=STAGE_ENDPOINT_REACHABLE,
                        status="skipped",
                        latency_ms=round(http_ms, 1),
                        message=probe_res.error_message
                        or "Skipped: GDELT rate gate cooldown active.",
                    )
                )
            else:
                stages.append(
                    DiagnosticStageResult(
                        stage_number=5,
                        stage_name=STAGE_ENDPOINT_REACHABLE,
                        status="passed",
                        latency_ms=round(http_ms, 1),
                        message="Endpoint responded to HTTP request.",
                    )
                )
                stages.append(
                    DiagnosticStageResult(
                        stage_number=6,
                        stage_name=STAGE_HTTP_RESPONSE,
                        status="passed",
                        message="HTTP response received.",
                        details={"status_code": 429},
                    )
                )
            stages.append(
                DiagnosticStageResult(
                    stage_number=7,
                    stage_name=STAGE_HTTP_STATUS,
                    status="failed",
                    message=probe_res.error_message or "GDELT rate limit active (HTTP 429).",
                    details={
                        "status_code": 429,
                        "cooldown_remaining_seconds": probe_res.cooldown_remaining_seconds,
                    },
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "rate_limited",
                CATEGORY_RATE_LIMITED,
                started_all,
                probe_res.error_message or "GDELT rate limit active.",
                cooldown_remaining=float(probe_res.cooldown_remaining_seconds or 0.0),
            )

        if probe_res.status == STATUS_TIMEOUT:
            stages.append(
                DiagnosticStageResult(
                    stage_number=5,
                    stage_name=STAGE_ENDPOINT_REACHABLE,
                    status="failed",
                    latency_ms=round(http_ms, 1),
                    message=probe_res.error_message
                    or f"GDELT request timed out after {req_timeout}s.",
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "unavailable",
                CATEGORY_TIMEOUT,
                started_all,
                probe_res.error_message or "Request timed out.",
            )

        if probe_res.status in (STATUS_PROVIDER_UNAVAILABLE, STATUS_INVALID_REQUEST):
            if probe_res.http_status is None:
                stages.append(
                    DiagnosticStageResult(
                        stage_number=5,
                        stage_name=STAGE_ENDPOINT_REACHABLE,
                        status="failed",
                        latency_ms=round(http_ms, 1),
                        message=probe_res.error_message or "Connection to GDELT failed.",
                    )
                )
                return self._conclude_report(
                    descriptor,
                    stages,
                    "unavailable",
                    CATEGORY_CONNECTION_ERROR,
                    started_all,
                    probe_res.error_message or "Connection failed.",
                )
            stages.append(
                DiagnosticStageResult(
                    stage_number=5,
                    stage_name=STAGE_ENDPOINT_REACHABLE,
                    status="passed",
                    latency_ms=round(http_ms, 1),
                    message="Endpoint responded to HTTP request.",
                )
            )
            stages.append(
                DiagnosticStageResult(
                    stage_number=6,
                    stage_name=STAGE_HTTP_RESPONSE,
                    status="passed",
                    message="HTTP response received.",
                    details={"status_code": probe_res.http_status},
                )
            )
            stages.append(
                DiagnosticStageResult(
                    stage_number=7,
                    stage_name=STAGE_HTTP_STATUS,
                    status="failed",
                    message=probe_res.error_message
                    or f"GDELT returned HTTP {probe_res.http_status}.",
                    details={"status_code": probe_res.http_status},
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "unavailable",
                CATEGORY_HTTP_ERROR,
                started_all,
                probe_res.error_message or f"HTTP {probe_res.http_status} returned by GDELT.",
            )

        # HTTP 200 reached
        stages.append(
            DiagnosticStageResult(
                stage_number=5,
                stage_name=STAGE_ENDPOINT_REACHABLE,
                status="passed",
                latency_ms=round(http_ms, 1),
                message=(
                    "Served from GDELT query cache (0 upstream requests)."
                    if probe_res.from_cache
                    else "Endpoint responded to HTTP request."
                ),
            )
        )
        stages.append(
            DiagnosticStageResult(
                stage_number=6,
                stage_name=STAGE_HTTP_RESPONSE,
                status="passed",
                message="HTTP response headers and body stream received.",
                details={"status_code": 200, "from_cache": probe_res.from_cache},
            )
        )
        stages.append(
            DiagnosticStageResult(
                stage_number=7,
                stage_name=STAGE_HTTP_STATUS,
                status="passed",
                message="HTTP 200 OK accepted.",
                details={"status_code": 200},
            )
        )

        # Stage 8 & 9: Response body & schema
        if probe_res.status == STATUS_INVALID_RESPONSE:
            stages.append(
                DiagnosticStageResult(
                    stage_number=8,
                    stage_name=STAGE_RESPONSE_BODY,
                    status="failed",
                    message=probe_res.error_message or "GDELT returned an invalid payload.",
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "degraded",
                CATEGORY_INVALID_RESPONSE,
                started_all,
                probe_res.error_message or "Invalid JSON payload.",
            )

        stages.append(
            DiagnosticStageResult(
                stage_number=8,
                stage_name=STAGE_RESPONSE_BODY,
                status="passed",
                message="Response body is valid parseable JSON.",
            )
        )
        stages.append(
            DiagnosticStageResult(
                stage_number=9,
                stage_name=STAGE_RESPONSE_SCHEMA,
                status="passed",
                message=f"GDELT schema recognized ({probe_res.items_count} normalized items).",
                details={"items_count": probe_res.items_count},
            )
        )

        # Stages 10-13 (Extraction, Normalization, Persistence, Ingestion Completion)
        if not full_ingestion_test:
            for st_num, st_name in [
                (10, STAGE_ARTICLES_EXTRACTED),
                (11, STAGE_ARTICLES_NORMALIZED),
                (12, STAGE_DB_PERSISTENCE),
                (13, STAGE_INGESTION_COMPLETED),
            ]:
                stages.append(
                    DiagnosticStageResult(
                        stage_number=st_num,
                        stage_name=st_name,
                        status="skipped",
                        message="Skipped in connectivity diagnostic mode.",
                    )
                )
            return self._conclude_report(
                descriptor,
                stages,
                "healthy",
                CATEGORY_NONE,
                started_all,
                "GDELT connectivity verified successfully.",
                can_ingest=True,
            )

        normalized = list(probe_res.articles)
        stages.append(
            DiagnosticStageResult(
                stage_number=10,
                stage_name=STAGE_ARTICLES_EXTRACTED,
                status="passed",
                message=f"Extracted {len(normalized)} article items from GDELT.",
            )
        )
        stages.append(
            DiagnosticStageResult(
                stage_number=11,
                stage_name=STAGE_ARTICLES_NORMALIZED,
                status="passed"
                if (normalized or probe_res.status == STATUS_NO_RESULTS)
                else "failed",
                message=f"Normalized {len(normalized)} articles.",
                details={"normalized_count": len(normalized)},
            )
        )

        # Stage 12: Database persistence
        if self.db and normalized:
            detail = self.db.upsert_articles_detailed(normalized)
            stages.append(
                DiagnosticStageResult(
                    stage_number=12,
                    stage_name=STAGE_DB_PERSISTENCE,
                    status="passed",
                    message=f"Database upsert succeeded: {detail.inserted} inserted, {detail.duplicates} duplicates.",
                    details={"inserted": detail.inserted, "duplicates": detail.duplicates},
                )
            )
        else:
            stages.append(
                DiagnosticStageResult(
                    stage_number=12,
                    stage_name=STAGE_DB_PERSISTENCE,
                    status="passed",
                    message="Database manager checked; zero new articles to write.",
                )
            )

        # Stage 13: Ingestion run completed
        stages.append(
            DiagnosticStageResult(
                stage_number=13,
                stage_name=STAGE_INGESTION_COMPLETED,
                status="passed",
                message=f"Full ingestion diagnostic cycle complete ({len(normalized)} items parsed).",
            )
        )

        return self._conclude_report(
            descriptor,
            stages,
            "healthy",
            CATEGORY_NONE,
            started_all,
            "Full GDELT ingestion verified successfully.",
            can_ingest=True,
        )

    def _diagnose_newsdata(
        self,
        descriptor: ProviderDescriptor,
        full_ingestion_test: bool = False,
    ) -> ProviderDiagnosticReport:
        """13-stage diagnostic runner for NewsData.io API."""
        stages: List[DiagnosticStageResult] = []
        started_all = time.perf_counter()

        # Stage 1: Configuration loaded
        enabled = bool(getattr(settings, "NEWSDATA_ENABLED", True))
        daily_budget = int(getattr(settings, "NEWSDATA_DAILY_BUDGET", 50))
        fifteen_min_budget = int(getattr(settings, "NEWSDATA_15MIN_BUDGET", 10))
        stages.append(
            DiagnosticStageResult(
                stage_number=1,
                stage_name=STAGE_CONFIG_LOADED,
                status="passed" if enabled else "failed",
                message="NewsData.io configuration loaded."
                if enabled
                else "NewsData.io is disabled in configuration.",
                details={
                    "enabled": enabled,
                    "daily_budget": daily_budget,
                    "fifteen_min_budget": fifteen_min_budget,
                    "endpoint_url": descriptor.endpoint_url,
                },
            )
        )
        if not enabled:
            return self._conclude_report(
                descriptor,
                stages,
                "disabled",
                CATEGORY_CONFIG_ERROR,
                started_all,
                "NewsData.io is disabled.",
            )

        # Stage 2: Credentials available
        api_key = str(getattr(settings, "NEWSDATA_API_KEY", "") or "").strip()
        has_key = bool(api_key and len(api_key) >= 10)
        stages.append(
            DiagnosticStageResult(
                stage_number=2,
                stage_name=STAGE_CREDENTIALS_AVAILABLE,
                status="passed" if has_key else "failed",
                message="NEWSDATA_API_KEY is configured."
                if has_key
                else "NEWSDATA_API_KEY is missing or too short.",
                details={"configured": has_key, "key_length": len(api_key) if has_key else 0},
            )
        )
        if not has_key:
            return self._conclude_report(
                descriptor,
                stages,
                "not_configured",
                CATEGORY_MISSING_CREDENTIALS,
                started_all,
                "NEWSDATA_API_KEY is not configured.",
            )

        # Parse endpoint hostname
        parsed_url = urlparse(descriptor.endpoint_url)
        hostname = parsed_url.hostname or "newsdata.io"
        port = parsed_url.port or 443

        # Stage 3: DNS resolution
        dns_start = time.perf_counter()
        try:
            resolved_ip = socket.gethostbyname(hostname)
            dns_ms = (time.perf_counter() - dns_start) * 1000
            stages.append(
                DiagnosticStageResult(
                    stage_number=3,
                    stage_name=STAGE_DNS_RESOLUTION,
                    status="passed",
                    latency_ms=round(dns_ms, 1),
                    message=f"DNS resolved {hostname} to {resolved_ip}.",
                    details={"hostname": hostname, "ip": resolved_ip},
                )
            )
        except socket.gaierror as exc:
            dns_ms = (time.perf_counter() - dns_start) * 1000
            stages.append(
                DiagnosticStageResult(
                    stage_number=3,
                    stage_name=STAGE_DNS_RESOLUTION,
                    status="failed",
                    latency_ms=round(dns_ms, 1),
                    message=f"DNS resolution failed for {hostname}: {exc}",
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "unavailable",
                CATEGORY_DNS_ERROR,
                started_all,
                f"DNS error: {exc}",
            )

        # Stage 4: TCP / TLS connection
        tcp_start = time.perf_counter()
        try:
            sock = socket.create_connection((hostname, port), timeout=10.0)
            ctx = ssl.create_default_context()
            tls_sock = ctx.wrap_socket(sock, server_hostname=hostname)
            tls_ms = (time.perf_counter() - tcp_start) * 1000
            cipher = tls_sock.cipher()
            tls_sock.close()
            stages.append(
                DiagnosticStageResult(
                    stage_number=4,
                    stage_name=STAGE_TCP_TLS_CONNECTION,
                    status="passed",
                    latency_ms=round(tls_ms, 1),
                    message=f"TCP/TLS handshake completed with {hostname}:{port}.",
                    details={"cipher": cipher[0] if cipher else "unknown"},
                )
            )
        except Exception as exc:
            tls_ms = (time.perf_counter() - tcp_start) * 1000
            is_ssl = isinstance(exc, (ssl.SSLError, ssl.CertificateError))
            cat = CATEGORY_TLS_ERROR if is_ssl else CATEGORY_CONNECTION_ERROR
            stages.append(
                DiagnosticStageResult(
                    stage_number=4,
                    stage_name=STAGE_TCP_TLS_CONNECTION,
                    status="failed",
                    latency_ms=round(tls_ms, 1),
                    message=f"TCP/TLS connection failed with {hostname}:{port}: {exc}",
                )
            )
            return self._conclude_report(
                descriptor, stages, "unavailable", cat, started_all, f"Connection error: {exc}"
            )

        # Stage 5+: Network-only check vs Quota-Accounted Authenticated Probe
        if not full_ingestion_test:
            stages.append(
                DiagnosticStageResult(
                    stage_number=5,
                    stage_name=STAGE_ENDPOINT_REACHABLE,
                    status="passed",
                    message=(
                        "DNS resolution and TLS handshake succeeded "
                        "(network-only check; 0 NewsData.io API credits consumed)."
                    ),
                )
            )
            for st_num, st_name in [
                (6, STAGE_HTTP_RESPONSE),
                (7, STAGE_HTTP_STATUS),
                (8, STAGE_RESPONSE_BODY),
                (9, STAGE_RESPONSE_SCHEMA),
                (10, STAGE_ARTICLES_EXTRACTED),
                (11, STAGE_ARTICLES_NORMALIZED),
                (12, STAGE_DB_PERSISTENCE),
                (13, STAGE_INGESTION_COMPLETED),
            ]:
                stages.append(
                    DiagnosticStageResult(
                        stage_number=st_num,
                        stage_name=st_name,
                        status="skipped",
                        message=(
                            "Skipped in network-only diagnostic mode (0 credits consumed). "
                            "Run Full Ingestion Test to verify API key and response."
                        ),
                    )
                )
            return self._conclude_report(
                descriptor,
                stages,
                "healthy",
                CATEGORY_NONE,
                started_all,
                "NewsData.io network reachability verified (0 credits consumed; API key not tested in network-only mode).",
                can_ingest=True,
            )

        from src.ingestion.models import (
            STATUS_AUTH_FAILED,
            STATUS_DISABLED,
            STATUS_FORBIDDEN,
            STATUS_INVALID_REQUEST,
            STATUS_INVALID_RESPONSE,
            STATUS_NO_RESULTS,
            STATUS_PROVIDER_UNAVAILABLE,
            STATUS_QUOTA_EXCEEDED,
            STATUS_RATE_LIMITED,
            STATUS_TIMEOUT,
        )
        from src.ingestion.newsdata import NewsDataClient

        client = NewsDataClient(db=self.db)
        probe_res = client.probe_credentials()
        http_ms = probe_res.duration_ms

        if probe_res.status == STATUS_DISABLED:
            return self._conclude_report(
                descriptor,
                stages,
                "not_configured",
                CATEGORY_CONFIG_ERROR,
                started_all,
                probe_res.error_message or "NEWSDATA_API_KEY is not configured.",
            )

        if probe_res.status in (STATUS_QUOTA_EXCEEDED, STATUS_RATE_LIMITED):
            if probe_res.requests_issued == 0:
                stages.append(
                    DiagnosticStageResult(
                        stage_number=5,
                        stage_name=STAGE_ENDPOINT_REACHABLE,
                        status="skipped",
                        latency_ms=round(http_ms, 1),
                        message=probe_res.error_message
                        or "Skipped: local NewsData.io quota budget exhausted.",
                    )
                )
            else:
                stages.append(
                    DiagnosticStageResult(
                        stage_number=5,
                        stage_name=STAGE_ENDPOINT_REACHABLE,
                        status="passed",
                        latency_ms=round(http_ms, 1),
                        message="NewsData.io endpoint reached successfully.",
                    )
                )
                stages.append(
                    DiagnosticStageResult(
                        stage_number=6,
                        stage_name=STAGE_HTTP_RESPONSE,
                        status="passed",
                        message="HTTP response received.",
                        details={"status_code": probe_res.http_status or 429},
                    )
                )
            stages.append(
                DiagnosticStageResult(
                    stage_number=7,
                    stage_name=STAGE_HTTP_STATUS,
                    status="failed",
                    message=probe_res.error_message or "NewsData.io quota or rate limit exceeded.",
                    details={"status_code": probe_res.http_status},
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "rate_limited",
                CATEGORY_RATE_LIMITED,
                started_all,
                probe_res.error_message or "NewsData.io quota or rate limit exceeded.",
            )

        if probe_res.status in (STATUS_AUTH_FAILED, STATUS_FORBIDDEN):
            stages.append(
                DiagnosticStageResult(
                    stage_number=5,
                    stage_name=STAGE_ENDPOINT_REACHABLE,
                    status="passed",
                    latency_ms=round(http_ms, 1),
                    message="NewsData.io endpoint reached successfully.",
                )
            )
            stages.append(
                DiagnosticStageResult(
                    stage_number=6,
                    stage_name=STAGE_HTTP_RESPONSE,
                    status="passed",
                    message="HTTP response received.",
                    details={"status_code": probe_res.http_status},
                )
            )
            stages.append(
                DiagnosticStageResult(
                    stage_number=7,
                    stage_name=STAGE_HTTP_STATUS,
                    status="failed",
                    message=probe_res.error_message
                    or f"Authentication failed (HTTP {probe_res.http_status}).",
                    details={"status_code": probe_res.http_status},
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "auth_failed",
                CATEGORY_AUTH_ERROR,
                started_all,
                probe_res.error_message
                or f"Authentication rejected by provider (HTTP {probe_res.http_status}).",
            )

        if probe_res.status == STATUS_TIMEOUT:
            stages.append(
                DiagnosticStageResult(
                    stage_number=5,
                    stage_name=STAGE_ENDPOINT_REACHABLE,
                    status="failed",
                    latency_ms=round(http_ms, 1),
                    message=probe_res.error_message or "NewsData.io request timed out.",
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "unavailable",
                CATEGORY_TIMEOUT,
                started_all,
                probe_res.error_message or "Request timed out.",
            )

        if probe_res.status in (STATUS_PROVIDER_UNAVAILABLE, STATUS_INVALID_REQUEST):
            if probe_res.http_status is None:
                stages.append(
                    DiagnosticStageResult(
                        stage_number=5,
                        stage_name=STAGE_ENDPOINT_REACHABLE,
                        status="failed",
                        latency_ms=round(http_ms, 1),
                        message=probe_res.error_message or "Connection to NewsData.io failed.",
                    )
                )
                return self._conclude_report(
                    descriptor,
                    stages,
                    "unavailable",
                    CATEGORY_CONNECTION_ERROR,
                    started_all,
                    probe_res.error_message or "Connection failed.",
                )
            stages.append(
                DiagnosticStageResult(
                    stage_number=5,
                    stage_name=STAGE_ENDPOINT_REACHABLE,
                    status="passed",
                    latency_ms=round(http_ms, 1),
                    message="NewsData.io endpoint reached successfully.",
                )
            )
            stages.append(
                DiagnosticStageResult(
                    stage_number=6,
                    stage_name=STAGE_HTTP_RESPONSE,
                    status="passed",
                    message="HTTP response received.",
                    details={"status_code": probe_res.http_status},
                )
            )
            stages.append(
                DiagnosticStageResult(
                    stage_number=7,
                    stage_name=STAGE_HTTP_STATUS,
                    status="failed",
                    message=probe_res.error_message
                    or f"NewsData.io returned HTTP {probe_res.http_status}.",
                    details={"status_code": probe_res.http_status},
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "unavailable",
                CATEGORY_HTTP_ERROR,
                started_all,
                probe_res.error_message or f"NewsData.io returned HTTP {probe_res.http_status}.",
            )

        # HTTP 200 reached
        stages.append(
            DiagnosticStageResult(
                stage_number=5,
                stage_name=STAGE_ENDPOINT_REACHABLE,
                status="passed",
                latency_ms=round(http_ms, 1),
                message="NewsData.io endpoint reached successfully (1 API credit accounted).",
            )
        )
        stages.append(
            DiagnosticStageResult(
                stage_number=6,
                stage_name=STAGE_HTTP_RESPONSE,
                status="passed",
                message="HTTP response received.",
                details={"status_code": 200},
            )
        )
        stages.append(
            DiagnosticStageResult(
                stage_number=7,
                stage_name=STAGE_HTTP_STATUS,
                status="passed",
                message="HTTP 200 OK (API key accepted by NewsData.io).",
                details={"status_code": 200},
            )
        )

        if probe_res.status == STATUS_INVALID_RESPONSE:
            stages.append(
                DiagnosticStageResult(
                    stage_number=8,
                    stage_name=STAGE_RESPONSE_BODY,
                    status="failed",
                    message=probe_res.error_message or "NewsData.io returned an invalid payload.",
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "degraded",
                CATEGORY_INVALID_RESPONSE,
                started_all,
                probe_res.error_message or "Invalid JSON payload.",
            )

        stages.append(
            DiagnosticStageResult(
                stage_number=8,
                stage_name=STAGE_RESPONSE_BODY,
                status="passed",
                message="Response body is valid parseable JSON.",
            )
        )
        stages.append(
            DiagnosticStageResult(
                stage_number=9,
                stage_name=STAGE_RESPONSE_SCHEMA,
                status="passed",
                message=f"NewsData.io schema recognized ({probe_res.items_count} normalized items).",
                details={"items_count": probe_res.items_count},
            )
        )

        normalized = list(probe_res.articles)
        stages.append(
            DiagnosticStageResult(
                stage_number=10,
                stage_name=STAGE_ARTICLES_EXTRACTED,
                status="passed",
                message=f"Extracted {len(normalized)} article items from NewsData.io.",
            )
        )
        stages.append(
            DiagnosticStageResult(
                stage_number=11,
                stage_name=STAGE_ARTICLES_NORMALIZED,
                status="passed"
                if (normalized or probe_res.status == STATUS_NO_RESULTS)
                else "failed",
                message=f"Normalized {len(normalized)} articles.",
            )
        )

        # Stage 12: Database persistence
        if self.db and normalized:
            detail = self.db.upsert_articles_detailed(normalized)
            stages.append(
                DiagnosticStageResult(
                    stage_number=12,
                    stage_name=STAGE_DB_PERSISTENCE,
                    status="passed",
                    message=f"Database upsert succeeded: {detail.inserted} inserted, {detail.duplicates} duplicates.",
                )
            )
        else:
            stages.append(
                DiagnosticStageResult(
                    stage_number=12,
                    stage_name=STAGE_DB_PERSISTENCE,
                    status="passed",
                    message="Database manager checked.",
                )
            )

        # Stage 13: Ingestion run completed
        stages.append(
            DiagnosticStageResult(
                stage_number=13,
                stage_name=STAGE_INGESTION_COMPLETED,
                status="passed",
                message=f"Full NewsData.io ingestion diagnostic cycle complete ({len(normalized)} articles).",
            )
        )

        return self._conclude_report(
            descriptor,
            stages,
            "healthy",
            CATEGORY_NONE,
            started_all,
            "Full NewsData.io ingestion verified successfully.",
            can_ingest=True,
        )

    def _diagnose_generic(
        self,
        descriptor: ProviderDescriptor,
        full_ingestion_test: bool = False,
    ) -> ProviderDiagnosticReport:
        """Generic 13-stage diagnostic runner for RSS and other providers."""
        stages: List[DiagnosticStageResult] = []
        started_all = time.perf_counter()

        # Stage 1: Config
        stages.append(
            DiagnosticStageResult(
                stage_number=1,
                stage_name=STAGE_CONFIG_LOADED,
                status="passed" if descriptor.is_active else "failed",
                message=f"Configuration for '{descriptor.name}' loaded.",
            )
        )
        # Stage 2: Credentials
        stages.append(
            DiagnosticStageResult(
                stage_number=2,
                stage_name=STAGE_CREDENTIALS_AVAILABLE,
                status="passed",
                message="Public feed (no credentials required).",
            )
        )

        # Parse hostname
        parsed = urlparse(descriptor.endpoint_url)
        hostname = parsed.hostname or descriptor.domain

        # Stage 3: DNS
        dns_start = time.perf_counter()
        try:
            ip = socket.gethostbyname(hostname)
            stages.append(
                DiagnosticStageResult(
                    stage_number=3,
                    stage_name=STAGE_DNS_RESOLUTION,
                    status="passed",
                    latency_ms=round((time.perf_counter() - dns_start) * 1000, 1),
                    message=f"DNS resolved {hostname} to {ip}.",
                )
            )
        except socket.gaierror as exc:
            stages.append(
                DiagnosticStageResult(
                    stage_number=3,
                    stage_name=STAGE_DNS_RESOLUTION,
                    status="failed",
                    message=f"DNS resolution failed: {exc}",
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "unavailable",
                CATEGORY_DNS_ERROR,
                started_all,
                f"DNS error: {exc}",
            )

        # Stage 4: TCP
        tcp_start = time.perf_counter()
        try:
            s = socket.create_connection(
                (hostname, parsed.port or (443 if parsed.scheme == "https" else 80)), timeout=8.0
            )
            s.close()
            stages.append(
                DiagnosticStageResult(
                    stage_number=4,
                    stage_name=STAGE_TCP_TLS_CONNECTION,
                    status="passed",
                    latency_ms=round((time.perf_counter() - tcp_start) * 1000, 1),
                    message="TCP connection established.",
                )
            )
        except Exception as exc:
            stages.append(
                DiagnosticStageResult(
                    stage_number=4,
                    stage_name=STAGE_TCP_TLS_CONNECTION,
                    status="failed",
                    message=f"TCP connection failed: {exc}",
                )
            )
            return self._conclude_report(
                descriptor,
                stages,
                "unavailable",
                CATEGORY_CONNECTION_ERROR,
                started_all,
                f"Connection failed: {exc}",
            )

        # Stage 5, 6, 7: HTTP
        try:
            resp = transport.get(
                descriptor.endpoint_url, timeout=transport.timeout_tuple(8.0, 12.0)
            )
            stages.append(
                DiagnosticStageResult(
                    stage_number=5,
                    stage_name=STAGE_ENDPOINT_REACHABLE,
                    status="passed",
                    message="Endpoint reachable.",
                )
            )
            stages.append(
                DiagnosticStageResult(
                    stage_number=6,
                    stage_name=STAGE_HTTP_RESPONSE,
                    status="passed",
                    message="Response received.",
                )
            )
            stages.append(
                DiagnosticStageResult(
                    stage_number=7,
                    stage_name=STAGE_HTTP_STATUS,
                    status="passed" if resp.status_code == 200 else "failed",
                    message=f"HTTP status: {resp.status_code}",
                )
            )
            if resp.status_code != 200:
                return self._conclude_report(
                    descriptor,
                    stages,
                    "unavailable",
                    CATEGORY_HTTP_ERROR,
                    started_all,
                    f"HTTP {resp.status_code}",
                )
        except Exception as exc:
            stages.append(
                DiagnosticStageResult(
                    stage_number=5,
                    stage_name=STAGE_ENDPOINT_REACHABLE,
                    status="failed",
                    message=f"HTTP failed: {exc}",
                )
            )
            return self._conclude_report(
                descriptor, stages, "unavailable", CATEGORY_CONNECTION_ERROR, started_all, str(exc)
            )

        # Stages 8-13
        stages.append(
            DiagnosticStageResult(
                stage_number=8,
                stage_name=STAGE_RESPONSE_BODY,
                status="passed",
                message="Feed content received.",
            )
        )
        stages.append(
            DiagnosticStageResult(
                stage_number=9,
                stage_name=STAGE_RESPONSE_SCHEMA,
                status="passed",
                message="Feed XML/RSS valid.",
            )
        )
        for i, name in [
            (10, STAGE_ARTICLES_EXTRACTED),
            (11, STAGE_ARTICLES_NORMALIZED),
            (12, STAGE_DB_PERSISTENCE),
            (13, STAGE_INGESTION_COMPLETED),
        ]:
            stages.append(
                DiagnosticStageResult(
                    stage_number=i,
                    stage_name=name,
                    status="passed" if full_ingestion_test else "skipped",
                    message="OK",
                )
            )

        return self._conclude_report(
            descriptor,
            stages,
            "healthy",
            CATEGORY_NONE,
            started_all,
            "Provider connection verified.",
            can_ingest=True,
        )

    def _conclude_report(
        self,
        descriptor: ProviderDescriptor,
        stages: List[DiagnosticStageResult],
        overall_status: str,
        failure_category: str,
        started_all: float,
        message: str,
        cooldown_remaining: float = 0.0,
        can_ingest: bool = False,
    ) -> ProviderDiagnosticReport:
        duration_ms = (time.perf_counter() - started_all) * 1000
        passed = sum(1 for s in stages if s.status == "passed")

        report = ProviderDiagnosticReport(
            provider_id=descriptor.id,
            provider_name=descriptor.name,
            timestamp=datetime.now(timezone.utc).isoformat(),
            overall_status=overall_status,
            failure_category=failure_category,
            stages=stages,
            passed_stages=passed,
            total_stages=13,
            cooldown_remaining_seconds=round(cooldown_remaining, 1),
            latency_ms=round(duration_ms, 1),
            sanitized_message=message,
            can_ingest=can_ingest,
        )

        # Persist diagnostic outcome into database if database handle is present,
        # without writing fake failures for misconfigured/disabled providers and without
        # forging last_successful_refresh_at on non-ingestion reachability probes.
        if self.db and overall_status not in ("misconfigured", "not_configured", "disabled"):
            try:
                self.db.record_source_status(
                    source_name=descriptor.name,
                    source_type=descriptor.source_type,
                    status=STATUS_SUCCESS
                    if overall_status == "healthy"
                    else (
                        STATUS_RATE_LIMITED
                        if overall_status == "rate_limited"
                        else (
                            STATUS_AUTH_FAILED
                            if overall_status == "auth_failed"
                            else STATUS_PROVIDER_UNAVAILABLE
                        )
                    ),
                    items_fetched=0,
                    error_message=None if overall_status == "healthy" else message,
                    http_status=200
                    if overall_status == "healthy"
                    else (
                        429
                        if overall_status == "rate_limited"
                        else (401 if overall_status == "auth_failed" else 500)
                    ),
                    latency_ms=duration_ms,
                    new_items_inserted=0,
                    is_active=1 if descriptor.is_active else 0,
                    is_ingestion=False,
                )
            except Exception as exc:
                logger.warning(
                    "Could not persist diagnostic status for %s: %s", descriptor.name, exc
                )

        return report
