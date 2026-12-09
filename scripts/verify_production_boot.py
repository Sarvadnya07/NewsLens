"""Milestone G live production-mode cold-start, snapshot upgrade, CORS, auth, and readiness verifier."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict

import requests

ROOT = Path(__file__).resolve().parents[1]


def _wait_ready(base_url: str, timeout_s: float = 30.0) -> tuple[float, Dict[str, Any]]:
    start = time.perf_counter()
    last_err = ""
    while (time.perf_counter() - start) < timeout_s:
        try:
            resp = requests.get(f"{base_url}/api/v1/health/ready", timeout=2.0)
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            if resp.status_code == 200:
                return round(elapsed_ms, 2), resp.json()
            last_err = f"status={resp.status_code}"
        except Exception as exc:
            last_err = str(exc)
        time.sleep(0.15)
    raise RuntimeError(f"Server did not become ready within {timeout_s}s: {last_err}")


def main() -> None:
    report: Dict[str, Any] = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_file = Path(tmpdir) / "prod_cold_start.db"
        shutil.copy2(ROOT / "deploy" / "demo_snapshot.db", db_file)
        env = os.environ.copy()
        env["APP_ENV"] = "production"
        env["APP_DEBUG"] = "false"
        env["CORS_ORIGINS"] = '["https://newslens-india.vercel.app"]'
        env["ADMIN_API_KEY"] = "prod-verify-secret-key-2026"
        env["DB_PATH"] = str(db_file)
        env["NEWSLENS_DB_PATH"] = str(db_file)
        env["NEWSDATA_API_KEY"] = ""
        env["CURRENTS_API_KEY"] = ""
        env["GUARDIAN_API_KEY"] = ""
        env["GOOGLE_FACTCHECK_API_KEY"] = ""

        port = 18080
        base_url = f"http://127.0.0.1:{port}"
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            cwd=str(ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            cold_ms, ready_body = _wait_ready(base_url, timeout_s=35.0)
            report["cold_start_ms"] = cold_ms
            report["health_ready"] = ready_body

            # Inspect seeded & upgraded DB schema
            conn = sqlite3.connect(db_file)
            migrations = [
                r[0]
                for r in conn.execute(
                    "SELECT version FROM schema_migrations ORDER BY version"
                ).fetchall()
            ]
            art_count = conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]
            conn.close()
            report["db_after_boot"] = {
                "seeded_exists": db_file.exists(),
                "articles_count": art_count,
                "schema_migrations": migrations,
            }

            # Verify CORS allowed vs disallowed origin
            r_allow = requests.options(
                f"{base_url}/api/v1/articles",
                headers={
                    "Origin": "https://newslens-india.vercel.app",
                    "Access-Control-Request-Method": "GET",
                },
                timeout=5.0,
            )
            r_deny = requests.options(
                f"{base_url}/api/v1/articles",
                headers={
                    "Origin": "https://evil.example.com",
                    "Access-Control-Request-Method": "GET",
                },
                timeout=5.0,
            )
            report["cors"] = {
                "allowed_origin_status": r_allow.status_code,
                "allowed_origin_header": r_allow.headers.get("access-control-allow-origin"),
                "disallowed_origin_status": r_deny.status_code,
                "disallowed_origin_header": r_deny.headers.get("access-control-allow-origin"),
            }

            # Security headers check on GET
            r_health = requests.get(f"{base_url}/api/v1/health", timeout=5.0)
            report["security_headers"] = {
                "status": r_health.status_code,
                "x_content_type_options": r_health.headers.get("x-content-type-options"),
                "x_frame_options": r_health.headers.get("x-frame-options"),
                "referrer_policy": r_health.headers.get("referrer-policy"),
            }

            # Admin auth enforcement + session exchange + diagnose call
            r_unauth = requests.post(
                f"{base_url}/api/v1/integrations/newsdata_io/diagnose",
                timeout=5.0,
            )
            r_sess = requests.post(
                f"{base_url}/api/v1/admin/session",
                headers={"X-Admin-Key": "prod-verify-secret-key-2026"},
                timeout=5.0,
            )
            sess_data = r_sess.json() if r_sess.status_code == 200 else {}
            sess_inner = (
                sess_data.get("data") if isinstance(sess_data.get("data"), dict) else sess_data
            )
            tok = (
                sess_inner.get("access_token")
                or sess_inner.get("session_token")
                or sess_inner.get("token")
                or ""
            )
            r_diag = requests.post(
                f"{base_url}/api/v1/integrations/newsdata_io/diagnose",
                headers={"X-Admin-Session": tok},
                timeout=10.0,
            )
            report["admin_auth"] = {
                "unauth_diagnose_status": r_unauth.status_code,
                "session_exchange_status": r_sess.status_code,
                "token_issued": bool(tok),
                "auth_diagnose_status": r_diag.status_code,
            }

            # Core live workflow checks
            endpoints_ok = {}
            for path in (
                "/api/v1/dashboard/summary",
                "/api/v1/articles?limit=10",
                "/api/v1/articles?q=India&search_mode=fts",
                "/api/v1/articles/search/health",
                "/api/v1/coverage/clusters?limit=5",
                "/api/v1/coverage/stories?limit=10",
                "/api/v1/coverage/topics?limit=10",
                "/api/v1/integrations",
                "/api/v1/methodology",
            ):
                resp = requests.get(f"{base_url}{path}", timeout=10.0)
                endpoints_ok[path] = resp.status_code

            r_ml = requests.post(
                f"{base_url}/api/v1/analysis",
                json={"text": "Reserve Bank of India maintained policy rates at 6.5 percent."},
                timeout=10.0,
            )
            endpoints_ok["POST /api/v1/analysis"] = r_ml.status_code
            report["live_endpoints"] = endpoints_ok
            ml_payload = r_ml.json()
            ml_inner = (
                ml_payload.get("data") if isinstance(ml_payload.get("data"), dict) else ml_payload
            )
            ml_block = (
                ml_inner.get("ml_prediction")
                if isinstance(ml_inner.get("ml_prediction"), dict)
                else ml_inner
            )
            report["ml_sample_status"] = ml_block.get("status")
            report["admin_session_keys"] = sorted(list(sess_data.keys()))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    out = ROOT / "docs" / "deployment" / "live_prod_verification.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
