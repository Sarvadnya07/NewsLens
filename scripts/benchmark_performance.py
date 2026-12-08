#!/usr/bin/env python3
"""Automated Performance & Latency Benchmarking for NewsLens India API.

Measures p50, p90, p95, p99 latencies and throughput across critical API endpoints.
Runs in-process via FastAPI TestClient (or over HTTP against a running server).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

# Ensure repository root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fastapi.testclient import TestClient

from backend.main import app

BENCHMARK_ENDPOINTS = [
    ("GET", "/api/v1/health", None, "Liveness Probe"),
    ("GET", "/api/v1/dashboard/summary", None, "Dashboard Overview Summary"),
    ("GET", "/api/v1/articles?page=1&page_size=20", None, "Paginated Articles (Page 1)"),
    ("GET", "/api/v1/coverage/graph?limit=50", None, "Cytoscape Coverage Graph"),
    ("GET", "/api/v1/ingestion/status", None, "Ingestion Status & Telemetry"),
]


def run_benchmark(
    iterations: int = 50,
    concurrency: int = 4,
) -> Dict[str, Any]:
    client = TestClient(app)
    results: Dict[str, Any] = {}

    for method, path, payload, description in BENCHMARK_ENDPOINTS:
        latencies_ms: List[float] = []

        # Warm-up request to establish steady-state execution (avoiding cold JIT/dispatch artifacts)
        for _ in range(2):
            if method == "GET":
                client.get(path)
            elif method == "POST":
                client.post(path, json=payload or {})

        def make_request() -> float:
            start = time.perf_counter()
            if method == "GET":
                resp = client.get(path)
            elif method == "POST":
                resp = client.post(path, json=payload or {})
            else:
                raise ValueError(f"Unsupported method {method}")
            duration_ms = (time.perf_counter() - start) * 1000.0
            if resp.status_code >= 500:
                print(f"Warning: {method} {path} returned {resp.status_code}")
            return duration_ms

        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
            futures = [executor.submit(make_request) for _ in range(iterations)]
            for f in concurrent.futures.as_completed(futures):
                latencies_ms.append(f.result())

        sorted_lats = sorted(latencies_ms)
        p50 = statistics.median(sorted_lats)
        p90 = sorted_lats[int(len(sorted_lats) * 0.90)]
        p95 = sorted_lats[int(len(sorted_lats) * 0.95)]
        p99 = sorted_lats[int(len(sorted_lats) * 0.99)]
        mean = statistics.mean(sorted_lats)

        results[f"{method} {path}"] = {
            "description": description,
            "samples": iterations,
            "concurrency": concurrency,
            "min_ms": round(min(sorted_lats), 2),
            "max_ms": round(max(sorted_lats), 2),
            "mean_ms": round(mean, 2),
            "p50_ms": round(p50, 2),
            "p90_ms": round(p90, 2),
            "p95_ms": round(p95, 2),
            "p99_ms": round(p99, 2),
        }

    return results


def print_report(results: Dict[str, Any]):
    print("=" * 85)
    print("NEWSLENS INDIA — API PERFORMANCE BENCHMARK REPORT")
    print("=" * 85)
    print(
        f"{'Endpoint':<35} | {'p50 (ms)':<9} | {'p95 (ms)':<9} | {'p99 (ms)':<9} | {'Max (ms)':<9}"
    )
    print("-" * 85)
    for endpoint, data in results.items():
        print(
            f"{endpoint[:35]:<35} | "
            f"{data['p50_ms']:<9.2f} | "
            f"{data['p95_ms']:<9.2f} | "
            f"{data['p99_ms']:<9.2f} | "
            f"{data['max_ms']:<9.2f}"
        )
    print("=" * 85)


def main():
    parser = argparse.ArgumentParser(description="NewsLens Performance Benchmarking")
    parser.add_argument("--iterations", type=int, default=30, help="Requests per endpoint")
    parser.add_argument("--concurrency", type=int, default=4, help="Concurrent client threads")
    parser.add_argument("--json", action="store_true", help="Output JSON only")
    args = parser.parse_args()

    results = run_benchmark(iterations=args.iterations, concurrency=args.concurrency)
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print_report(results)


if __name__ == "__main__":
    main()
