"""Milestone F deterministic before/after performance benchmark harness."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.intelligence.story_engine import StoryIntelligenceEngine  # noqa: E402
from src.intelligence.topic_engine import TopicIntelligenceEngine  # noqa: E402
from src.ml.predict import FakeNewsScreeningModel  # noqa: E402
from src.services.integration_service import IntegrationManager  # noqa: E402
from src.services.news_service import NewsLensService  # noqa: E402
from src.storage.database import DatabaseManager  # noqa: E402


def _stats(samples_ms: List[float]) -> Dict[str, float]:
    arr = np.asarray(samples_ms, dtype=float)
    return {
        "n": int(len(arr)),
        "p50_ms": round(float(np.percentile(arr, 50)), 2),
        "p95_ms": round(float(np.percentile(arr, 95)), 2),
        "p99_ms": round(float(np.percentile(arr, 99)), 2),
        "mean_ms": round(float(np.mean(arr)), 2),
        "max_ms": round(float(np.max(arr)), 2),
    }


def _collect_frontend_bundle_sizes() -> Dict[str, Any]:
    assets_dir = ROOT / "frontend" / "dist" / "assets"
    if not assets_dir.exists():
        return {"present": False, "assets": []}
    files = []
    for p in sorted(assets_dir.iterdir(), key=lambda x: -x.stat().st_size):
        if p.is_file():
            files.append(
                {
                    "name": p.name,
                    "bytes": p.stat().st_size,
                    "kb": round(p.stat().st_size / 1024.0, 2),
                }
            )
    return {
        "present": True,
        "total_bytes": sum(f["bytes"] for f in files),
        "assets": files[:10],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("before", "after"), required=True)
    args = parser.parse_args()

    src_db = ROOT / "data" / "newslens.db"
    results: Dict[str, Any] = {
        "phase": args.phase,
        "measured_at": datetime.now(timezone.utc).isoformat(),
    }

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        tmp_db = Path(tmpdir) / "bench.db"
        shutil.copy2(src_db, tmp_db)

        db = DatabaseManager(db_path=str(tmp_db))
        mgr = IntegrationManager(db)
        recent_250 = db.get_articles(limit=250)

        # Component microbenchmarks
        fts_times = []
        for _ in range(10):
            t0 = time.perf_counter()
            db.check_fts_integrity()
            fts_times.append((time.perf_counter() - t0) * 1000.0)

        integ_times = []
        for _ in range(20):
            t0 = time.perf_counter()
            mgr.get_all_provider_statuses()
            integ_times.append((time.perf_counter() - t0) * 1000.0)

        se = StoryIntelligenceEngine()
        story_times = []
        stories = []
        for _ in range(5):
            t0 = time.perf_counter()
            stories = se.build_story_clusters(recent_250)
            story_times.append((time.perf_counter() - t0) * 1000.0)

        te = TopicIntelligenceEngine()
        topic_times = []
        for _ in range(5):
            t0 = time.perf_counter()
            te.extract_and_analyze(recent_250, stories)
            topic_times.append((time.perf_counter() - t0) * 1000.0)

        # ML cold load & warm inference
        tracemalloc.start()
        t0 = time.perf_counter()
        ml_model = FakeNewsScreeningModel()
        ml_cold_ms = (time.perf_counter() - t0) * 1000.0
        _, ml_peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        sample_text = "Reserve Bank of India keeps policy repo rate unchanged at 6.5 percent amid stable inflation."
        ml_warm_times = []
        for _ in range(50):
            t0 = time.perf_counter()
            ml_model.predict(sample_text)
            ml_warm_times.append((time.perf_counter() - t0) * 1000.0)

        results["components"] = {
            "check_fts_integrity": _stats(fts_times),
            "get_all_provider_statuses": _stats(integ_times),
            "story_engine_250_articles": _stats(story_times),
            "topic_engine_250_articles": _stats(topic_times),
            "ml_cold_load_ms": round(ml_cold_ms, 2),
            "ml_load_traced_peak_kb": round(ml_peak_bytes / 1024.0, 2),
            "ml_warm_predict": _stats(ml_warm_times),
        }

        # API benchmarks (20 iterations + 2 warmup)
        prev_db = os.environ.get("NEWSLENS_DB_PATH")
        os.environ["NEWSLENS_DB_PATH"] = str(tmp_db)
        from backend.main import app

        app.state.newslens_service = NewsLensService(db_path=str(tmp_db))

        vectors = [
            ("GET", "/api/v1/health", None),
            ("GET", "/api/v1/health/ready", None),
            ("GET", "/api/v1/dashboard/summary", None),
            ("GET", "/api/v1/articles?limit=20", None),
            ("GET", "/api/v1/articles?q=India&search_mode=fts", None),
            ("GET", "/api/v1/articles/search/health", None),
            ("GET", "/api/v1/coverage/clusters?limit=5", None),
            ("GET", "/api/v1/coverage/stories?limit=20", None),
            ("GET", "/api/v1/coverage/topics?limit=20", None),
            ("GET", "/api/v1/integrations", None),
            ("GET", "/api/v1/ingestion/status", None),
            ("POST", "/api/v1/analysis", {"text": sample_text}),
            (
                "POST",
                "/api/v1/evidence/search",
                {"query": "RBI has withdrawn Rs 500 currency notes", "top_k": 3},
            ),
        ]

        api_res: Dict[str, Any] = {}
        with TestClient(app) as client:
            for method, path, body in vectors:
                for _ in range(2):
                    _ = client.get(path) if method == "GET" else client.post(path, json=body)
                times = []
                for _ in range(20):
                    t0 = time.perf_counter()
                    r = client.get(path) if method == "GET" else client.post(path, json=body)
                    assert r.status_code == 200, f"{path} failed: {r.status_code}"
                    times.append((time.perf_counter() - t0) * 1000.0)
                api_res[f"{method} {path}"] = _stats(times)

        if prev_db is None:
            os.environ.pop("NEWSLENS_DB_PATH", None)
        else:
            os.environ["NEWSLENS_DB_PATH"] = prev_db

        results["api_endpoints"] = api_res

        # SQLite EXPLAIN QUERY PLAN check
        conn = sqlite3.connect(tmp_db)
        plans = {}
        for qname, sql in (
            (
                "articles_effective_date",
                "SELECT * FROM articles ORDER BY COALESCE(NULLIF(published_at, ''), ingested_at) DESC, id ASC LIMIT 20",
            ),
            (
                "articles_source_type",
                "SELECT * FROM articles WHERE source_type = 'rss' ORDER BY COALESCE(NULLIF(published_at, ''), ingested_at) DESC, id ASC LIMIT 20",
            ),
            (
                "articles_publisher",
                "SELECT * FROM articles WHERE publisher = 'The Hindu (National)' ORDER BY COALESCE(NULLIF(published_at, ''), ingested_at) DESC, id ASC LIMIT 20",
            ),
            (
                "discoveries_article_id",
                "SELECT COUNT(*) FROM article_discoveries WHERE article_id = 'rss_123'",
            ),
        ):
            plans[qname] = [r[3] for r in conn.execute(f"EXPLAIN QUERY PLAN {sql}").fetchall()]
        conn.close()
        results["sqlite_query_plans"] = plans

    results["frontend_bundle"] = _collect_frontend_bundle_sizes()

    out_path = ROOT / "docs" / "quality" / f"perf_benchmark_{args.phase}.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
