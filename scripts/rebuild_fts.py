"""CLI script for rebuilding and validating SQLite FTS5 full-text search indexes.

Usage:
    python scripts/rebuild_fts.py
    python scripts/rebuild_fts.py --check-only
    python scripts/rebuild_fts.py --db data/newslens.db
"""

import argparse
import os
import sys

# Ensure repository root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.storage.database import DatabaseManager


def main() -> int:
    parser = argparse.ArgumentParser(description="Rebuild or verify SQLite FTS5 search indexes")
    parser.add_argument("--db", default="data/newslens.db", help="Path to SQLite database")
    parser.add_argument(
        "--check-only", action="store_true", help="Run integrity check without rebuilding"
    )
    args = parser.parse_args()

    print(f"Connecting to database at: {args.db}")
    db = DatabaseManager(db_path=args.db)

    if args.check_only:
        print("Running FTS5 integrity and synchronization checks...")
        report = db.check_fts_integrity()
        print(
            f"  articles_fts healthy: {report['articles_fts_healthy']} | Relational: {report['articles_relational_count']} | Indexed: {report['articles_indexed_count']} | Missing: {report['articles_missing_count']} | Orphaned: {report['articles_orphaned_count']}"
        )
        print(
            f"  fact_checks_fts healthy: {report['fact_checks_fts_healthy']} | Relational: {report['fact_checks_relational_count']} | Indexed: {report['fact_checks_indexed_count']} | Missing: {report['fact_checks_missing_count']} | Orphaned: {report['fact_checks_orphaned_count']}"
        )
        if report["all_healthy"]:
            print("SUCCESS: All FTS5 indexes are healthy and consistent.")
            return 0
        else:
            print(
                "ERROR: One or more FTS5 indexes failed integrity or consistency check.",
                file=sys.stderr,
            )
            return 1

    print("Rebuilding FTS5 indexes from underlying relational tables...")
    rebuild_res = db.rebuild_fts_indexes()
    print(f"  articles_fts rebuilt: {rebuild_res['articles_fts_rebuilt']}")
    print(f"  fact_checks_fts rebuilt: {rebuild_res['fact_check_claims_fts_rebuilt']}")

    print("Verifying integrity of rebuilt indexes...")
    report = db.check_fts_integrity()
    print(
        f"  articles_fts healthy: {report['articles_fts_healthy']} | Relational: {report['articles_relational_count']} | Indexed: {report['articles_indexed_count']} | Missing: {report['articles_missing_count']}"
    )
    print(
        f"  fact_checks_fts healthy: {report['fact_checks_fts_healthy']} | Relational: {report['fact_checks_relational_count']} | Indexed: {report['fact_checks_indexed_count']} | Missing: {report['fact_checks_missing_count']}"
    )

    if report["all_healthy"]:
        print("SUCCESS: Full-text search indexes rebuilt and verified.")
        return 0
    else:
        print("ERROR: Integrity verification failed post-rebuild.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
