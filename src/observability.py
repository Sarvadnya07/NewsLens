"""Observability and System Telemetry Engine for NewsLens India.

Provides:
1. Thread-safe in-memory metrics collection (SLI/SLO tracking, latency percentiles).
2. Request correlation context integration.
3. Provider health, failure taxonomy, and operational budget telemetry.
4. Structured operational diagnostics for benchmarks and health reporting.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import defaultdict, deque
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class MetricsCollector:
    """Thread-safe metric aggregator for operational SLIs and performance monitoring."""

    def __init__(self, max_samples: int = 2000):
        self._max_samples = max(max_samples, 100)
        self._lock = threading.Lock()
        self._latencies_by_route: Dict[str, deque[float]] = defaultdict(
            lambda: deque(maxlen=self._max_samples)
        )
        self._status_counts_by_route: Dict[str, Dict[int, int]] = defaultdict(
            lambda: defaultdict(int)
        )
        self._provider_metrics: Dict[str, Dict[str, Any]] = defaultdict(
            lambda: {
                "total_calls": 0,
                "success_count": 0,
                "error_count": 0,
                "errors_by_category": defaultdict(int),
                "latencies_ms": deque(maxlen=200),
            }
        )
        self._start_time = time.monotonic()

    def record_request(
        self,
        method: str,
        route_template: str,
        status_code: int,
        duration_ms: float,
    ) -> None:
        """Records an HTTP request outcome and latency sample."""
        key = f"{method.upper()} {route_template}"
        with self._lock:
            self._latencies_by_route[key].append(duration_ms)
            self._status_counts_by_route[key][status_code] += 1

    def record_provider_event(
        self,
        provider_id: str,
        outcome: str,
        duration_ms: float,
        error_category: Optional[str] = None,
    ) -> None:
        """Records an ingestion provider fetch event and failure taxonomy."""
        with self._lock:
            stats = self._provider_metrics[provider_id]
            stats["total_calls"] += 1
            stats["latencies_ms"].append(duration_ms)
            if outcome == "success":
                stats["success_count"] += 1
            else:
                stats["error_count"] += 1
                cat = error_category or "unknown_error"
                stats["errors_by_category"][cat] += 1

    @staticmethod
    def _percentile(sorted_data: List[float], p: float) -> float:
        if not sorted_data:
            return 0.0
        k = (len(sorted_data) - 1) * p
        f = math.floor(k)
        c = math.ceil(k)
        if f == c:
            return sorted_data[int(k)]
        d0 = sorted_data[int(f)] * (c - k)
        d1 = sorted_data[int(c)] * (k - f)
        return round(d0 + d1, 2)

    def get_route_sli(self, route_key: str) -> Dict[str, Any]:
        """Calculates latency percentiles and error budget burn for a route."""
        with self._lock:
            samples = list(self._latencies_by_route.get(route_key, []))
            status_map = dict(self._status_counts_by_route.get(route_key, {}))

        total_requests = sum(status_map.values())
        errors_5xx = sum(count for status, count in status_map.items() if status >= 500)
        availability_pct = (
            round((1.0 - (errors_5xx / total_requests)) * 100.0, 3) if total_requests > 0 else 100.0
        )

        sorted_samples = sorted(samples)
        p50 = self._percentile(sorted_samples, 0.50)
        p90 = self._percentile(sorted_samples, 0.90)
        p95 = self._percentile(sorted_samples, 0.95)
        p99 = self._percentile(sorted_samples, 0.99)

        return {
            "route": route_key,
            "total_requests": total_requests,
            "availability_pct": availability_pct,
            "error_5xx_count": errors_5xx,
            "status_distribution": status_map,
            "latency_ms": {
                "samples_count": len(sorted_samples),
                "p50": p50,
                "p90": p90,
                "p95": p95,
                "p99": p99,
                "min": round(sorted_samples[0], 2) if sorted_samples else 0.0,
                "max": round(sorted_samples[-1], 2) if sorted_samples else 0.0,
            },
        }

    def get_summary(self) -> Dict[str, Any]:
        """Returns comprehensive SLI/SLO system health summary."""
        with self._lock:
            all_routes = list(self._latencies_by_route.keys())
            providers = {
                pid: {
                    "total_calls": pdata["total_calls"],
                    "success_count": pdata["success_count"],
                    "error_count": pdata["error_count"],
                    "success_rate_pct": (
                        round(pdata["success_count"] / pdata["total_calls"] * 100.0, 2)
                        if pdata["total_calls"] > 0
                        else 100.0
                    ),
                    "errors_by_category": dict(pdata["errors_by_category"]),
                    "avg_latency_ms": (
                        round(sum(pdata["latencies_ms"]) / len(pdata["latencies_ms"]), 2)
                        if pdata["latencies_ms"]
                        else 0.0
                    ),
                }
                for pid, pdata in self._provider_metrics.items()
            }

        route_slis = {r: self.get_route_sli(r) for r in all_routes}
        total_http_requests = sum(sli["total_requests"] for sli in route_slis.values())
        total_5xx = sum(sli["error_5xx_count"] for sli in route_slis.values())
        overall_availability = (
            round((1.0 - (total_5xx / total_http_requests)) * 100.0, 3)
            if total_http_requests > 0
            else 100.0
        )

        uptime_seconds = round(time.monotonic() - self._start_time, 1)

        return {
            "uptime_seconds": uptime_seconds,
            "total_requests": total_http_requests,
            "overall_availability_pct": overall_availability,
            "routes": route_slis,
            "providers": providers,
        }

    def reset(self) -> None:
        """Resets all metrics counters (for deterministic test isolation)."""
        with self._lock:
            self._latencies_by_route.clear()
            self._status_counts_by_route.clear()
            self._provider_metrics.clear()
            self._start_time = time.monotonic()


# Global telemetry instance
global_metrics = MetricsCollector()
