"""Repeatable cross-origin verification script for Vercel frontend + Render backend.

Usage:
    python scripts/verify_public_deployment.py \
        --frontend-url https://news-lens-sarvadnya07s-projects.vercel.app \
        --backend-url https://newslens-api-w81u.onrender.com
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Any, Dict, Tuple

import requests


def _request(
    url: str,
    method: str = "GET",
    headers: Dict[str, str] | None = None,
    timeout: float = 75.0,
) -> Tuple[int, Dict[str, str], str, float]:
    if not url.startswith(("https://", "http://")):
        raise ValueError(f"Unsupported URL scheme for {url!r}")
    t0 = time.perf_counter()
    resp = requests.request(
        method, url, headers=headers or {}, timeout=timeout, allow_redirects=False
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    hdrs = {k.lower(): v for k, v in resp.headers.items()}
    return resp.status_code, hdrs, resp.text, elapsed_ms


def verify_deployment(frontend_url: str, backend_url: str) -> int:
    frontend = frontend_url.strip().rstrip("/")
    backend = backend_url.strip().rstrip("/")
    failures: list[str] = []

    print(f"Frontend URL: {frontend}")
    print(f"Backend URL:  {backend}")

    if frontend:
        status, hdrs, _, ms = _request(frontend + "/", timeout=20.0)
        print(f"[Frontend] GET / -> HTTP {status} ({ms}ms) ct={hdrs.get('content-type')}")
        if status >= 400 and status != 302:
            failures.append(f"Frontend returned unexpected HTTP {status}")

    for path in (
        "/api/v1/health",
        "/api/v1/health/ready",
        "/api/v1/articles?page=1&page_size=2",
        "/api/v1/dashboard/summary",
    ):
        headers = {"Origin": frontend} if frontend else {}
        status, hdrs, body, ms = _request(backend + path, headers=headers, timeout=75.0)
        ct = hdrs.get("content-type", "")
        acao = hdrs.get("access-control-allow-origin")
        req_id = hdrs.get("x-request-id")
        print(f"[Backend] GET {path} -> HTTP {status} ({ms}ms) ct={ct} acao={acao} req_id={req_id}")

        if status != 200:
            failures.append(f"GET {path} returned HTTP {status}")
            continue
        if "application/json" not in ct.lower():
            failures.append(f"GET {path} returned non-JSON content-type: {ct}")
            continue
        try:
            payload: Dict[str, Any] = json.loads(body)
        except json.JSONDecodeError as exc:
            failures.append(f"GET {path} invalid JSON: {exc}")
            continue

        if not payload.get("success"):
            failures.append(f"GET {path} returned success=false")

        if path == "/api/v1/health/ready":
            data = payload.get("data", {})
            if not (
                data.get("ready") is True
                and data.get("database") == "connected"
                and data.get("ml_model") == "loaded"
                and int(data.get("fact_checks_indexed", 0)) > 0
            ):
                failures.append(f"Readiness check incomplete: {data}")

    if frontend:
        status, hdrs, _, ms = _request(
            backend + "/api/v1/health/ready",
            method="OPTIONS",
            headers={
                "Origin": frontend,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "content-type,x-api-key",
            },
            timeout=30.0,
        )
        acao = hdrs.get("access-control-allow-origin")
        print(f"[CORS] OPTIONS /api/v1/health/ready -> HTTP {status} ({ms}ms) acao={acao}")
        if status != 200 or acao != frontend:
            failures.append(
                f"CORS preflight failed for {frontend}: HTTP {status}, Access-Control-Allow-Origin={acao!r}"
            )

    if failures:
        print("\nFAILURES:")
        for item in failures:
            print(f" - {item}")
        return 1

    print("\nALL PUBLIC DEPLOYMENT CHECKS PASSED.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify NewsLens public Vercel + Render deployment."
    )
    parser.add_argument(
        "--frontend-url",
        default=os.environ.get(
            "FRONTEND_URL", "https://news-lens-sarvadnya07s-projects.vercel.app"
        ),
    )
    parser.add_argument(
        "--backend-url",
        default=os.environ.get("BACKEND_URL", "https://newslens-api-w81u.onrender.com"),
    )
    args = parser.parse_args()
    return verify_deployment(args.frontend_url, args.backend_url)


if __name__ == "__main__":
    sys.exit(main())
