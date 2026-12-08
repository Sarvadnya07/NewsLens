"""Unit tests for the Observability and Metrics Subsystem."""

from __future__ import annotations

import concurrent.futures

from src.observability import MetricsCollector


def test_metrics_collector_route_sli_and_percentiles():
    collector = MetricsCollector()
    collector.reset()

    route = "/api/v1/articles"
    latencies = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0]

    for lat in latencies:
        collector.record_request("GET", route, 200, lat)

    sli = collector.get_route_sli("GET /api/v1/articles")
    assert sli["total_requests"] == 10
    assert sli["availability_pct"] == 100.0
    assert sli["error_5xx_count"] == 0

    latency_stats = sli["latency_ms"]
    assert latency_stats["p50"] == 55.0
    assert latency_stats["p90"] == 91.0
    assert latency_stats["min"] == 10.0
    assert latency_stats["max"] == 100.0


def test_metrics_collector_availability_and_5xx_budget():
    collector = MetricsCollector()
    collector.reset()

    route = "/api/v1/analysis"
    for _ in range(95):
        collector.record_request("POST", route, 200, 25.0)
    for _ in range(5):
        collector.record_request("POST", route, 503, 10.0)

    sli = collector.get_route_sli("POST /api/v1/analysis")
    assert sli["total_requests"] == 100
    assert sli["error_5xx_count"] == 5
    assert sli["availability_pct"] == 95.0


def test_provider_telemetry_and_failure_taxonomy():
    collector = MetricsCollector()
    collector.reset()

    collector.record_provider_event("gdelt", "success", 120.0)
    collector.record_provider_event("gdelt", "success", 140.0)
    collector.record_provider_event("gdelt", "failure", 5000.0, error_category="upstream_timeout")
    collector.record_provider_event("newsdata", "failure", 80.0, error_category="quota_exhausted")

    summary = collector.get_summary()
    gdelt_stats = summary["providers"]["gdelt"]
    assert gdelt_stats["total_calls"] == 3
    assert gdelt_stats["success_count"] == 2
    assert gdelt_stats["error_count"] == 1
    assert gdelt_stats["errors_by_category"]["upstream_timeout"] == 1

    newsdata_stats = summary["providers"]["newsdata"]
    assert newsdata_stats["errors_by_category"]["quota_exhausted"] == 1


def test_metrics_collector_concurrent_safety():
    collector = MetricsCollector()
    collector.reset()

    def record_batch(thread_id: int):
        for i in range(100):
            collector.record_request("GET", f"/api/v1/route_{thread_id}", 200, float(i + 1))

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(record_batch, tid) for tid in range(8)]
        for f in concurrent.futures.as_completed(futures):
            f.result()

    summary = collector.get_summary()
    assert summary["total_requests"] == 800
    assert len(summary["routes"]) == 8
