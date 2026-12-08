"""Milestone E quantitative measurement harness across all NewsLens India subsystems."""

from __future__ import annotations

import csv
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from collections import Counter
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
from src.models import canonicalize_url  # noqa: E402
from src.preprocessing.cleaner import clean_text  # noqa: E402
from src.processing.deduplication import NewsDeduplicator  # noqa: E402
from src.retrieval.fact_check import FactCheckRetriever  # noqa: E402
from src.search.fact_check_search import FactCheckSearchEngine  # noqa: E402
from src.services.integration_service import IntegrationManager  # noqa: E402
from src.services.news_service import NewsLensService  # noqa: E402
from src.storage.database import DatabaseManager  # noqa: E402


def _measure_ingestion_and_data_quality(
    conn: sqlite3.Connection, mgr: IntegrationManager
) -> Dict[str, Any]:
    articles_rows = conn.execute(
        "SELECT id, title, url, publisher, published_at, ingested_at, source_type, summary, language, country, origin, raw_metadata "
        "FROM articles"
    ).fetchall()
    total = len(articles_rows)
    null_or_blank: Counter[str] = Counter()
    freshness_lags_hours: List[float] = []
    publishers: Counter[str] = Counter()
    origins: Counter[str] = Counter()
    source_types: Counter[str] = Counter()
    languages: Counter[str] = Counter()
    countries: Counter[str] = Counter()
    canonical_urls: List[str] = []
    normalized_titles: List[str] = []
    canonical_diffs = 0
    invalid_records = 0

    for row in articles_rows:
        _id, title, url, pub, pub_at, ing_at, stype, summ, lang, ctry, origin, _raw = row
        for col, val in (
            ("summary", summ),
            ("published_at", pub_at),
            ("language", lang),
            ("country", ctry),
            ("publisher", pub),
        ):
            if val is None or str(val).strip() == "":
                null_or_blank[col] += 1
        if not title or not url or not pub:
            invalid_records += 1

        publishers[str(pub or "unknown")] += 1
        origins[str(origin or "unknown")] += 1
        source_types[str(stype or "unknown")] += 1
        languages[str(lang or "unknown")] += 1
        countries[str(ctry or "unknown")] += 1

        re_canon = canonicalize_url(str(url or ""))
        canonical_urls.append(re_canon)
        if url and re_canon != str(url):
            canonical_diffs += 1
        normalized_titles.append(clean_text(str(title or "")))

        if pub_at and ing_at:
            try:
                dt_pub = datetime.fromisoformat(str(pub_at).replace("Z", "+00:00"))
                dt_ing = datetime.fromisoformat(str(ing_at).replace("Z", "+00:00"))
                if dt_pub.tzinfo is None:
                    dt_pub = dt_pub.replace(tzinfo=timezone.utc)
                if dt_ing.tzinfo is None:
                    dt_ing = dt_ing.replace(tzinfo=timezone.utc)
                lag_h = (dt_ing - dt_pub).total_seconds() / 3600.0
                if -24.0 <= lag_h <= 24 * 365:
                    freshness_lags_hours.append(lag_h)
            except ValueError:
                pass

    disc_count = conn.execute("SELECT COUNT(*) FROM article_discoveries").fetchone()[0]
    url_dup_extra = len(canonical_urls) - len(set(canonical_urls))
    title_dup_extra = len([t for t in normalized_titles if t]) - len(
        set(t for t in normalized_titles if t)
    )

    statuses = mgr.get_all_provider_statuses()
    status_buckets: Counter[str] = Counter()
    provider_details = []
    for st in statuses:
        enabled = bool(st.get("is_enabled", True))
        req_key = bool(st.get("requires_api_key", False))
        configured = bool(st.get("is_configured", False))
        raw_status = str(st.get("status_label") or "unknown")
        if not enabled:
            bucket = "disabled"
        elif req_key and not configured:
            bucket = "unconfigured"
        elif raw_status in ("failed", "error"):
            bucket = "failed"
        elif raw_status == "rate_limited":
            bucket = "rate_limited"
        else:
            bucket = raw_status
        status_buckets[bucket] += 1
        provider_details.append(
            {
                "id": st.get("id"),
                "name": st.get("name"),
                "enabled": enabled,
                "requires_api_key": req_key,
                "is_configured": configured,
                "status_label": raw_status,
                "bucket": bucket,
                "items_count": st.get("items_count"),
                "last_http_status": st.get("last_http_status"),
                "last_latency_ms": st.get("last_latency_ms"),
                "error_message": st.get("error_message"),
            }
        )

    runs = conn.execute(
        "SELECT execution_id, status, trigger, articles_received, articles_inserted, duration_seconds, detail FROM ingestion_runs"
    ).fetchall()
    req_logs = conn.execute(
        "SELECT provider_id, status_code, latency_ms, outcome, retry_count, quota_remaining_reported FROM provider_request_log"
    ).fetchall()
    source_rows = conn.execute(
        "SELECT source_name, source_type, status, items_fetched, error_message, last_latency_ms FROM source_status"
    ).fetchall()

    source_status_counts = Counter(r[2] for r in source_rows)
    req_codes = Counter(r[1] for r in req_logs)
    req_latencies = [float(r[2]) for r in req_logs if r[2] is not None]
    src_latencies = [float(r[5]) for r in source_rows if r[5] is not None]

    return {
        "total_articles": total,
        "article_discoveries": int(disc_count),
        "discovery_to_unique_article_ratio": float(disc_count / total) if total else 0.0,
        "dedup_collisions_absorbed_in_discoveries": int(max(0, disc_count - total)),
        "invalid_required_field_records": invalid_records,
        "metadata_completeness": {
            col: {
                "missing_count": int(null_or_blank[col]),
                "completeness_rate": float(1.0 - (null_or_blank[col] / total)) if total else 0.0,
            }
            for col in ("summary", "published_at", "language", "country", "publisher")
        },
        "canonical_url_consistency_rate": float(1.0 - (canonical_diffs / total)) if total else 1.0,
        "duplicate_canonical_url_articles_in_db": int(url_dup_extra),
        "duplicate_normalized_title_articles_in_db": int(title_dup_extra),
        "unique_publishers": len(publishers),
        "top_10_publishers": publishers.most_common(10),
        "source_type_distribution": dict(source_types),
        "origin_distribution": dict(origins),
        "language_distribution": dict(languages.most_common(10)),
        "country_distribution": dict(countries.most_common(10)),
        "freshness_lag_hours": {
            "sample_size": len(freshness_lags_hours),
            "p10": float(np.percentile(freshness_lags_hours, 10)) if freshness_lags_hours else None,
            "median": float(np.median(freshness_lags_hours)) if freshness_lags_hours else None,
            "mean": float(np.mean(freshness_lags_hours)) if freshness_lags_hours else None,
            "p90": float(np.percentile(freshness_lags_hours, 90)) if freshness_lags_hours else None,
            "p95": float(np.percentile(freshness_lags_hours, 95)) if freshness_lags_hours else None,
        },
        "provider_registry_breakdown": {
            "total_providers": len(statuses),
            "buckets": dict(status_buckets),
            "providers": provider_details,
        },
        "source_status_table_counts": dict(source_status_counts),
        "source_status_total_items_sum": int(sum(int(r[3] or 0) for r in source_rows)),
        "source_status_latency_ms": {
            "sample_size": len(src_latencies),
            "mean": float(np.mean(src_latencies)) if src_latencies else None,
            "p50": float(np.median(src_latencies)) if src_latencies else None,
            "p95": float(np.percentile(src_latencies, 95)) if src_latencies else None,
        },
        "ingestion_runs_recorded": [
            {
                "execution_id": r[0],
                "status": r[1],
                "trigger": r[2],
                "received": r[3],
                "inserted": r[4],
                "duration_seconds": r[5],
            }
            for r in runs
        ],
        "provider_request_log_summary": {
            "total_logged_requests": len(req_logs),
            "status_code_counts": {str(k): v for k, v in req_codes.items()},
            "http_429_count": int(req_codes.get(429, 0)),
            "timeout_count": sum(1 for r in req_logs if "timeout" in str(r[3] or "").lower()),
            "mean_latency_ms": float(np.mean(req_latencies)) if req_latencies else None,
        },
    }


def _measure_dedup_story_and_topic(temp_db_path: Path) -> Dict[str, Any]:
    db = DatabaseManager(db_path=str(temp_db_path))
    recent = db.get_articles(limit=250)

    dedup = NewsDeduplicator(similar_threshold=0.55)
    t0 = time.perf_counter()
    clusters_res = dedup.find_related_and_duplicates(recent)
    dedup_ms = (time.perf_counter() - t0) * 1000.0

    multi_clusters = [c for c in clusters_res if c.get("related_articles")]
    rel_types: Counter[str] = Counter()
    sim_scores: List[float] = []
    for c in clusters_res:
        for rel in c.get("related_articles", []):
            rel_types[str(rel.get("relationship", "unknown"))] += 1
            if rel.get("similarity_score") is not None:
                sim_scores.append(float(rel["similarity_score"]))

    story_engine = StoryIntelligenceEngine()
    t0 = time.perf_counter()
    stories = story_engine.build_story_clusters(recent)
    story_ms = (time.perf_counter() - t0) * 1000.0

    story_sizes = [int(s.get("total_article_count", len(s.get("members", [])))) for s in stories]
    story_pubs = [int(s.get("distinct_publisher_count", 0)) for s in stories]
    multi_pub_stories = sum(1 for c in story_pubs if c >= 2)
    multi_article_stories = [s for s in stories if int(s.get("total_article_count", 0)) >= 2]
    story_rel_types: Counter[str] = Counter()
    story_confs: List[float] = []
    for s in stories:
        for mem in s.get("members", []):
            if not mem.get("is_primary"):
                story_rel_types[str(mem.get("relationship", "unknown"))] += 1
                if mem.get("relationship_confidence") is not None:
                    story_confs.append(float(mem["relationship_confidence"]))

    topic_engine = TopicIntelligenceEngine()
    t0 = time.perf_counter()
    topics_out = topic_engine.extract_and_analyze(recent, stories)
    topic_ms = (time.perf_counter() - t0) * 1000.0

    topic_items = topics_out.get("topics", [])
    topic_art_counts = [int(t.get("total_articles", 0)) for t in topic_items]
    spike_ratios = [
        float(t.get("spike_analysis", {}).get("spike_ratio", 0.0))
        for t in topic_items
        if isinstance(t.get("spike_analysis"), dict)
        and t["spike_analysis"].get("spike_ratio") is not None
    ]
    topic_covered_ids = set()
    for t in topic_items:
        topic_covered_ids.update(t.get("article_ids", []))

    return {
        "window_size": len(recent),
        "deduplication_threshold_0_55": {
            "latency_ms": round(dedup_ms, 2),
            "cluster_groups": len(clusters_res),
            "multi_article_clusters": len(multi_clusters),
            "articles_grouped_into_multi_clusters": sum(
                1 + len(c.get("related_articles", [])) for c in multi_clusters
            ),
            "relationship_counts": dict(rel_types),
            "similarity_score_stats": {
                "count": len(sim_scores),
                "min": float(min(sim_scores)) if sim_scores else None,
                "median": float(np.median(sim_scores)) if sim_scores else None,
                "mean": float(np.mean(sim_scores)) if sim_scores else None,
                "max": float(max(sim_scores)) if sim_scores else None,
            },
        },
        "story_intelligence_v2": {
            "latency_ms": round(story_ms, 2),
            "story_clusters_count": len(stories),
            "multi_article_stories_count": len(multi_article_stories),
            "multi_publisher_stories_count": multi_pub_stories,
            "articles_in_multi_article_stories": sum(
                int(s.get("total_article_count", 0)) for s in multi_article_stories
            ),
            "story_size_stats": {
                "min": int(min(story_sizes)) if story_sizes else 0,
                "median": float(np.median(story_sizes)) if story_sizes else 0.0,
                "mean": float(np.mean(story_sizes)) if story_sizes else 0.0,
                "p90": float(np.percentile(story_sizes, 90)) if story_sizes else 0.0,
                "max": int(max(story_sizes)) if story_sizes else 0,
            },
            "non_primary_relationship_counts": dict(story_rel_types),
            "relationship_confidence_stats": {
                "count": len(story_confs),
                "min": float(min(story_confs)) if story_confs else None,
                "median": float(np.median(story_confs)) if story_confs else None,
                "mean": float(np.mean(story_confs)) if story_confs else None,
                "max": float(max(story_confs)) if story_confs else None,
            },
        },
        "topic_intelligence": {
            "latency_ms": round(topic_ms, 2),
            "topics_extracted": len(topic_items),
            "spikes_flagged": len(topics_out.get("spikes", [])),
            "emerging_candidates": len(topics_out.get("emerging_candidates", [])),
            "article_coverage_count": len(topic_covered_ids),
            "article_coverage_rate": float(len(topic_covered_ids) / len(recent)) if recent else 0.0,
            "topic_article_count_mean": float(np.mean(topic_art_counts))
            if topic_art_counts
            else 0.0,
            "spike_ratio_median": float(np.median(spike_ratios)) if spike_ratios else 0.0,
            "spike_ratio_max": float(max(spike_ratios)) if spike_ratios else 0.0,
        },
    }


def _measure_evidence_api_and_dossier(temp_db_path: Path) -> Dict[str, Any]:
    fc_data = json.loads((ROOT / "data" / "fact_checks.json").read_text(encoding="utf-8"))
    db_inst = DatabaseManager(db_path=str(temp_db_path))
    retriever = FactCheckRetriever(data_path=str(ROOT / "data" / "fact_checks.json"))
    fc_engine = FactCheckSearchEngine(db_inst, retriever)

    bm25_rrs: List[float] = []
    fts_rrs: List[float] = []
    bm25_lats: List[float] = []
    fts_lats: List[float] = []
    bm25_scores: List[float] = []

    for rec in fc_data:
        target_id = rec["claim_id"]
        claim_text = rec["claim"]

        t0 = time.perf_counter()
        res_bm25 = retriever.retrieve(claim_text, top_k=3)
        bm25_lats.append((time.perf_counter() - t0) * 1000.0)
        if res_bm25:
            bm25_scores.append(float(res_bm25[0].get("similarity_score", 0.0)))
        ids_bm25 = [r.get("claim_id") for r in res_bm25]
        bm25_rrs.append(1.0 / (ids_bm25.index(target_id) + 1) if target_id in ids_bm25 else 0.0)

        t0 = time.perf_counter()
        res_fts = fc_engine.search_fact_checks(claim_text, top_k=3)
        fts_lats.append((time.perf_counter() - t0) * 1000.0)
        fts_items = res_fts.get("matches", res_fts.get("results", []))
        ids_fts = [
            r.get("claim_id") if isinstance(r, dict) else getattr(r, "claim_id", None)
            for r in fts_items
        ]
        fts_rrs.append(1.0 / (ids_fts.index(target_id) + 1) if target_id in ids_fts else 0.0)

    unrelated = [
        "quantum superconducting qubits in cryogenic dilution refrigerators",
        "Saturn ring ice particles Cassini spectrometry orbit",
        "PostgreSQL MVCC vacuum freeze transaction wraparound",
    ]
    bm25_false_match = sum(1 for q in unrelated if len(retriever.retrieve(q, top_k=3)) > 0)
    fts_false_match = sum(
        1
        for q in unrelated
        if len((fc_engine.search_fact_checks(q, top_k=3)).get("matches", [])) > 0
    )

    sample_id = db_inst.get_articles(limit=1)[0].id

    prev_db = os.environ.get("NEWSLENS_DB_PATH")
    os.environ["NEWSLENS_DB_PATH"] = str(temp_db_path)
    from backend.main import app

    app.state.newslens_service = NewsLensService(db_path=str(temp_db_path))

    endpoints = [
        ("GET", "/api/v1/health", None, 200),
        ("GET", "/api/v1/health/ready", None, 200),
        ("GET", "/api/v1/dashboard/summary", None, 200),
        ("GET", "/api/v1/articles?limit=20", None, 200),
        ("GET", "/api/v1/articles?q=India&search_mode=fts", None, 200),
        ("GET", "/api/v1/articles/search/health", None, 200),
        ("GET", "/api/v1/coverage/clusters?limit=5", None, 200),
        ("GET", "/api/v1/coverage/stories?limit=20", None, 200),
        ("GET", "/api/v1/coverage/topics?limit=20", None, 200),
        ("GET", "/api/v1/methodology", None, 200),
        ("GET", "/api/v1/integrations", None, 200),
        ("GET", "/api/v1/ingestion/status", None, 200),
        (
            "POST",
            "/api/v1/analysis",
            {"text": "The Reserve Bank of India announced repo rate continuity today."},
            200,
        ),
        (
            "POST",
            "/api/v1/evidence/search",
            {"query": "RBI has withdrawn Rs 500 currency notes", "top_k": 3},
            200,
        ),
        ("GET", "/api/v1/coverage/clusters?limit=4", None, 422),
        ("POST", "/api/v1/analysis", {"text": ""}, 422),
    ]

    api_timings: Dict[str, Any] = {}
    rfc7807_valid = True
    dossier_metrics: Dict[str, Any] = {}

    with TestClient(app) as client:
        for method, path, payload, expected_code in endpoints:
            lats = []
            last_code = 0
            for _ in range(5):
                t0 = time.perf_counter()
                resp = client.get(path) if method == "GET" else client.post(path, json=payload)
                lats.append((time.perf_counter() - t0) * 1000.0)
                last_code = resp.status_code
                if expected_code == 422:
                    ct = resp.headers.get("content-type", "")
                    body = resp.json()
                    if not (
                        ct.startswith("application/problem+json")
                        and "code" in body
                        and "detail" in body
                    ):
                        rfc7807_valid = False
            key = f"{method} {path} [{expected_code}]"
            api_timings[key] = {
                "expected_status": expected_code,
                "observed_status": last_code,
                "p50_ms": round(float(np.median(lats)), 2),
                "p95_ms": round(float(np.percentile(lats, 95)), 2),
            }

        # Dossier generation + JSON / CSV / PDF export check
        t0 = time.perf_counter()
        inv_resp = client.post(
            "/api/v1/coverage/investigations",
            json={"source_type": "article", "source_id": sample_id},
        )
        inv_ms = (time.perf_counter() - t0) * 1000.0
        inv_json = inv_resp.json()
        inv_data = inv_json.get("data") if isinstance(inv_json.get("data"), dict) else inv_json
        inv_id = inv_data.get("investigation_id") if isinstance(inv_data, dict) else None
        export_stats: Dict[str, Any] = {}
        if inv_id:
            for fmt in ("json", "csv", "pdf"):
                t0 = time.perf_counter()
                ex_r = client.get(f"/api/v1/coverage/investigations/{inv_id}/export?format={fmt}")
                ex_ms = (time.perf_counter() - t0) * 1000.0
                entry: Dict[str, Any] = {
                    "status_code": ex_r.status_code,
                    "bytes": len(ex_r.content),
                    "latency_ms": round(ex_ms, 2),
                }
                if fmt == "json" and ex_r.status_code == 200:
                    parsed = ex_r.json()
                    entry["sections_count"] = len(parsed.keys())
                elif fmt == "csv" and ex_r.status_code == 200:
                    rows = list(csv.reader(io.StringIO(ex_r.text)))
                    entry["csv_rows"] = len(rows)
                elif fmt == "pdf" and ex_r.status_code == 200:
                    entry["valid_pdf_header"] = ex_r.content.startswith(b"%PDF")
                export_stats[fmt] = entry

        dossier_metrics = {
            "create_status": inv_resp.status_code,
            "create_latency_ms": round(inv_ms, 2),
            "investigation_id": inv_id,
            "dossier_data_keys": sorted(list(inv_data.keys()))
            if isinstance(inv_data, dict)
            else [],
            "exports": export_stats,
        }

    if prev_db is None:
        os.environ.pop("NEWSLENS_DB_PATH", None)
    else:
        os.environ["NEWSLENS_DB_PATH"] = prev_db

    return {
        "evidence_retrieval_8claims": {
            "bm25plus_mrr": float(np.mean(bm25_rrs)),
            "bm25plus_top1_recall": float(np.mean([1.0 if r == 1.0 else 0.0 for r in bm25_rrs])),
            "bm25plus_p95_ms": round(float(np.percentile(bm25_lats, 95)), 2),
            "bm25plus_mean_top1_similarity": round(float(np.mean(bm25_scores)), 4)
            if bm25_scores
            else 0.0,
            "fts5_mrr": float(np.mean(fts_rrs)),
            "fts5_top1_recall": float(np.mean([1.0 if r == 1.0 else 0.0 for r in fts_rrs])),
            "fts5_p95_ms": round(float(np.percentile(fts_lats, 95)), 2),
            "unrelated_false_match_rate_bm25": float(bm25_false_match / len(unrelated)),
            "unrelated_false_match_rate_fts5": float(fts_false_match / len(unrelated)),
        },
        "api_contract_and_latency": {
            "rfc7807_validation_errors_valid": rfc7807_valid,
            "endpoints": api_timings,
        },
        "dossier_export_verification": dossier_metrics,
    }


def main() -> None:
    src_db = ROOT / "data" / "newslens.db"
    demo_db = ROOT / "deploy" / "demo_snapshot.db"

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        tmp_path = Path(tmpdir) / "newslens_copy.db"
        shutil.copy2(src_db, tmp_path)

        conn = sqlite3.connect(tmp_path)
        db_mgr = DatabaseManager(db_path=str(tmp_path))
        integ_mgr = IntegrationManager(db_mgr)

        ingestion_and_data = _measure_ingestion_and_data_quality(conn, integ_mgr)
        conn.close()

        intelligence = _measure_dedup_story_and_topic(tmp_path)
        evidence_and_api = _measure_evidence_api_and_dossier(tmp_path)

    demo_conn = sqlite3.connect(demo_db)
    demo_stats = {
        "articles": demo_conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0],
        "discoveries": demo_conn.execute("SELECT COUNT(*) FROM article_discoveries").fetchone()[0],
        "schema_migrations_applied": [
            r[0]
            for r in demo_conn.execute(
                "SELECT version FROM schema_migrations ORDER BY version"
            ).fetchall()
        ],
    }
    demo_conn.close()

    payload = {
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "primary_db_path": "data/newslens.db",
        "demo_snapshot_db_stats": demo_stats,
        "ingestion_and_data_quality": ingestion_and_data,
        "intelligence": intelligence,
        "evidence_and_api": evidence_and_api,
    }

    out = ROOT / "docs" / "quality" / "subsystem_metrics.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote subsystem metrics to {out}")


if __name__ == "__main__":
    main()
