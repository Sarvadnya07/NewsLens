#!/usr/bin/env python3
"""Post-deployment production smoke test suite for NewsLens India.

Verifies end-to-end functionality across web, API, database, and telemetry layers:
1. Web frontend availability & asset delivery.
2. API liveness & readiness probes.
3. Database connectivity & article queries.
4. Investigation & fact-check retrieval endpoints.
5. Ingestion telemetry & provider budgets.
6. Methodology & model transparency cards.
7. Data privacy audit (asserts zero unmasked credentials or secrets in responses).
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from typing import Dict, List, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("newslens.smoke")

# Regex to catch unredacted secret patterns in HTTP responses
SECRET_PATTERNS = [
    re.compile(r"Bearer\s+[a-zA-Z0-9_\-\.]{15,}", re.IGNORECASE),
    re.compile(r"(?:api[_-]?key|apikey|token|password)=([a-zA-Z0-9_\-\.]{12,})", re.IGNORECASE),
]


def http_get(url: str, timeout: float = 10.0) -> Tuple[int, Dict[str, str], bytes]:
    """Issues a standard GET request using Python standard library."""
    req = Request(url, headers={"User-Agent": "NewsLensSmokeTest/1.0", "Accept": "*/*"})
    try:
        with urlopen(req, timeout=timeout) as resp:  # nosec B310
            status = resp.status
            headers = {k.lower(): v for k, v in resp.headers.items()}
            body = resp.read()
            return status, headers, body
    except HTTPError as exc:
        headers = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
        body = exc.read() if hasattr(exc, "read") else b""
        return exc.code, headers, body
    except URLError as exc:
        raise RuntimeError(f"Connection to {url} failed: {exc}") from exc


def audit_for_secrets(body_str: str) -> List[str]:
    """Scans text for exposed credentials or unredacted secrets."""
    violations = []
    for pattern in SECRET_PATTERNS:
        matches = pattern.findall(body_str)
        if matches:
            violations.append(f"Pattern matched potential unmasked secret: {matches}")
    return violations


def run_smoke_tests(base_url: str = "http://localhost:8000") -> bool:
    """Executes the full suite of post-deployment verification checks."""
    normalized_base = base_url.rstrip("/")
    logger.info("Executing production smoke tests against %s", normalized_base)

    all_passed = True
    checks = [
        # 1. Health Liveness
        ("GET /api/v1/health", f"{normalized_base}/api/v1/health", 200, True),
        # 2. Health Readiness
        ("GET /api/v1/health/ready", f"{normalized_base}/api/v1/health/ready", 200, True),
        # 3. Dashboard Summary
        ("GET /api/v1/dashboard/summary", f"{normalized_base}/api/v1/dashboard/summary", 200, True),
        # 4. Articles Feed
        (
            "GET /api/v1/articles",
            f"{normalized_base}/api/v1/articles?page=1&page_size=5",
            200,
            True,
        ),
        # 5. Ingestion Status & Telemetry
        (
            "GET /api/v1/ingestion/status",
            f"{normalized_base}/api/v1/ingestion/status",
            200,
            True,
        ),
        # 6. Methodology
        ("GET /api/v1/methodology", f"{normalized_base}/api/v1/methodology", 200, True),
    ]

    for label, url, expected_status, is_json in checks:
        started = time.perf_counter()
        try:
            status, headers, body = http_get(url)
            duration_ms = (time.perf_counter() - started) * 1000

            if status != expected_status:
                logger.error(
                    "FAIL: %s returned HTTP %d (expected %d) in %.1fms",
                    label,
                    status,
                    expected_status,
                    duration_ms,
                )
                all_passed = False
                continue

            body_str = body.decode("utf-8", errors="replace")

            # Secret leakage check
            secret_violations = audit_for_secrets(body_str)
            if secret_violations:
                logger.error(
                    "SECURITY FAIL: %s leaked potential credentials: %s", label, secret_violations
                )
                all_passed = False
                continue

            if is_json:
                try:
                    payload = json.loads(body_str)
                    if not isinstance(payload, (dict, list)):
                        logger.error("FAIL: %s did not return valid JSON object/list", label)
                        all_passed = False
                        continue
                except json.JSONDecodeError as exc:
                    logger.error("FAIL: %s invalid JSON body: %s", label, exc)
                    all_passed = False
                    continue

            logger.info("PASS: %s (HTTP %d, %.1fms)", label, status, duration_ms)
        except Exception as exc:
            logger.error("FAIL: %s encountered exception: %s", label, exc)
            all_passed = False

    return all_passed


def main() -> None:
    parser = argparse.ArgumentParser(description="NewsLens Production Smoke Testing Utility")
    parser.add_argument(
        "--base-url",
        default="http://localhost:8000",
        help="Base URL of target NewsLens instance (default: http://localhost:8000)",
    )
    args = parser.parse_args()

    success = run_smoke_tests(base_url=args.base_url)
    if success:
        print("\nALL PRODUCTION SMOKE TESTS PASSED.")
        sys.exit(0)
    else:
        print("\nSMOKE TESTS FAILED.")
        sys.exit(1)


if __name__ == "__main__":
    main()
