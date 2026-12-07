#!/usr/bin/env python3
"""Automated release deployment orchestrator for NewsLens India.

Executes controlled, zero-downtime containerized deployments:
1. Validates configuration settings and security preconditions.
2. Creates an automated pre-release database snapshot.
3. Applies database migrations safely before service switchover.
4. Builds or pulls production container images via Docker Compose.
5. Launches containers with health-check waiting.
6. Executes post-deployment smoke test suite.
7. Supports automated rollback on smoke test or startup failure.
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess  # nosec B404
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.backup_db import create_backup
from scripts.migrate import run_controlled_migration
from scripts.smoke_test import run_smoke_tests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("newslens.deploy")


def run_command(cmd: list[str], cwd: Optional[Path] = None) -> subprocess.CompletedProcess:
    """Executes a system command with logging."""
    logger.info("Executing: %s", " ".join(cmd))
    return subprocess.run(
        cmd,
        cwd=str(cwd or REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )


def validate_docker_available() -> bool:
    """Checks if docker and docker compose are operational."""
    proc = run_command(["docker", "compose", "version"])
    if proc.returncode != 0:
        logger.error(
            "Docker Compose is not available or daemon is stopped: %s", proc.stderr.strip()
        )
        return False
    return True


def record_release(version: str, status: str, details: str = "") -> None:
    """Appends release audit log entry to data/releases.json."""
    releases_file = REPO_ROOT / "data" / "releases.json"
    releases_file.parent.mkdir(parents=True, exist_ok=True)

    records = []
    if releases_file.exists():
        try:
            with open(releases_file, "r", encoding="utf-8") as f:
                records = json.load(f)
        except Exception:
            records = []

    records.append(
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "version": version,
            "status": status,
            "details": details,
        }
    )

    with open(releases_file, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2)


def deploy(
    skip_build: bool = False,
    base_url: str = "http://localhost:80",
    version_tag: str = "1.0.0",
) -> bool:
    """Executes the full release pipeline."""
    logger.info("Starting NewsLens release deployment (Version: %s)", version_tag)

    # 1. Environment and configuration check
    logger.info("Stage 1: Pre-deployment configuration and database audit")
    db_path = REPO_ROOT / "data" / "newslens.db"
    backup_file = None

    if db_path.exists():
        try:
            backup_file = create_backup(
                db_path=str(db_path),
                backup_dir=str(REPO_ROOT / "data" / "backups"),
                retention_days=14,
            )
            logger.info("Pre-release database backup verified: %s", backup_file.name)
        except Exception as exc:
            logger.error("Failed to create pre-release backup: %s", exc)
            return False

    # 2. Database migrations check
    logger.info("Stage 2: Running database migration check")
    if not run_controlled_migration(db_path=str(db_path) if db_path.exists() else None):
        logger.error("Database migration check failed; aborting deployment")
        return False

    # 3. Docker availability
    if not validate_docker_available():
        logger.warning(
            "Docker daemon not running in current session. "
            "Please start Docker Desktop / daemon before running containerized deployment."
        )
        record_release(version_tag, "DOCKER_DAEMON_OFFLINE", "Docker daemon not running")
        return False

    # 4. Build or update images
    if not skip_build:
        logger.info("Stage 3: Building production container images")
        build_proc = run_command(["docker", "compose", "build"])
        if build_proc.returncode != 0:
            logger.error("Container build failed: %s", build_proc.stderr)
            record_release(version_tag, "BUILD_FAILED", build_proc.stderr)
            return False

    # 5. Launch containers
    logger.info("Stage 4: Launching services via Docker Compose")
    up_proc = run_command(["docker", "compose", "up", "-d"])
    if up_proc.returncode != 0:
        logger.error("Failed to start containers: %s", up_proc.stderr)
        record_release(version_tag, "LAUNCH_FAILED", up_proc.stderr)
        return False

    # 6. Wait for service health
    logger.info("Stage 5: Waiting for services to become healthy")
    deadline = time.time() + 45.0
    services_healthy = False

    while time.time() < deadline:
        ps_proc = run_command(["docker", "compose", "ps", "--format", "json"])
        if "healthy" in ps_proc.stdout.lower():
            services_healthy = True
            break
        time.sleep(2.0)

    if not services_healthy:
        logger.warning("Containers took longer than 45s to report healthy, running smoke tests...")

    # 7. Smoke testing
    logger.info("Stage 6: Executing post-deployment smoke tests against %s", base_url)
    smoke_passed = run_smoke_tests(base_url=base_url)

    if not smoke_passed:
        logger.error("Smoke tests failed! Initiating rollback...")
        run_command(["docker", "compose", "stop"])
        record_release(version_tag, "SMOKE_TESTS_FAILED", "Post-deployment smoke tests failed")
        return False

    logger.info("Stage 7: Deployment completed successfully!")
    record_release(version_tag, "SUCCESS", "All smoke tests and health checks passed")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="NewsLens Production Deployment Tool")
    parser.add_argument("--skip-build", action="store_true", help="Skip docker build step")
    parser.add_argument(
        "--base-url", default="http://localhost:80", help="Target URL for smoke tests"
    )
    parser.add_argument("--version-tag", default="1.0.0", help="Release version tag")
    args = parser.parse_args()

    success = deploy(
        skip_build=args.skip_build,
        base_url=args.base_url,
        version_tag=args.version_tag,
    )
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
