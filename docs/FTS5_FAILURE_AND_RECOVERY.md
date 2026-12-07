# SQLite FTS5 Failure Taxonomy & Operational Recovery Runbook

## 1. Overview & Objective

This runbook establishes standard operational procedures for identifying, diagnosing, and resolving failures in the SQLite FTS5 search subsystem within the NewsLens monolith.

---

## 2. Failure Mode Taxonomy

| Failure Mode | Trigger / Root Cause | Observable Symptom | Impact | Automatic Mitigation | Recovery Action |
|---|---|---|---|---|---|
| **FTS_SYNTAX_ERROR** | Unsanitized user query (unclosed quote, dangling operator, colon) | `sqlite3.OperationalError: syntax error` | Query failure if unhandled | `parse_search_query` sanitizes and wraps tokens in quotes | Built-in AST parser prevents syntax errors |
| **FTS_INDEX_CORRUPT** | Disk full during write, unclean process kill, or b-tree corruption | `sqlite3.DatabaseError: database disk image is malformed` | Search failures; integrity-check fails | Fallback to relational SQL `LIKE` | Execute `python scripts/rebuild_fts.py` |
| **FTS_TABLE_MISSING** | Migration 006 not applied or accidental virtual table drop | `sqlite3.OperationalError: no such table: articles_fts` | Primary search unavailable | Fallback to relational SQL `LIKE` (`search_degraded: true`) | Run `python scripts/migrate.py` |
| **TRIGGER_SYNC_DRIFT** | Direct manual relational update bypassing triggers | `articles_missing_count > 0` in integrity check | Search results omit recent articles | Detected by `check_fts_integrity()` | Run `python scripts/rebuild_fts.py` |
| **DATABASE_LOCKED** | Concurrent write transactions exceeding WAL busy timeout | `sqlite3.OperationalError: database is locked` | Transient 503 or search failure | SQLite busy handler retries up to 10s | Check long-running ingest jobs; checkpoint WAL |

---

## 3. Degradation & Fallback Behavior

When an operational failure affects FTS5 virtual tables:
1. `ArticleSearchEngine.search_articles()` catches `(sqlite3.OperationalError, sqlite3.DatabaseError)`.
2. It logs a warning with the error details.
3. It transparently executes `_execute_relational_search()` using SQL `LIKE` wildcard matching.
4. It sets `"search_degraded": true` and `"search_mode": "relational_fallback"` in the response dictionary.
5. Frontend clients receive valid articles without a 500 error, ensuring uninterrupted application availability.

---

## 4. Diagnostics & Health Inspection

### 4.1 CLI Diagnostics
```powershell
# Non-destructive integrity and synchronization check
python scripts/rebuild_fts.py --check-only
```
Expected Healthy Output:
```
Connecting to database at: data/newslens.db
Running FTS5 integrity and synchronization checks...
  articles_fts healthy: True | Relational: 1951 | Indexed: 1951 | Missing: 0 | Orphaned: 0
  fact_checks_fts healthy: True | Relational: 8 | Indexed: 8 | Missing: 0 | Orphaned: 0
SUCCESS: All FTS5 indexes are healthy and consistent.
```

### 4.2 Health Endpoint (`GET /api/v1/articles/search/health`)
Returns operational telemetry:
```json
{
  "status": "healthy",
  "engine": "sqlite_fts5",
  "integrity": {
    "articles_fts": "ok",
    "fact_check_claims_fts": "ok"
  },
  "row_counts": {
    "articles_relational": 1951,
    "articles_fts": 1951,
    "fact_check_claims_relational": 8,
    "fact_check_claims_fts": 8
  }
}
```

---

## 5. Recovery Procedures

### 5.1 Standard Index Rebuild
If the integrity check reports missing records, orphaned records, or index corruption:
```powershell
# Execute atomic rebuild
python scripts/rebuild_fts.py
```
This executes:
1. `BEGIN TRANSACTION;`
2. Repopulates `articles_fts` from canonical `articles`.
3. Repopulates `fact_check_claims_fts` from canonical `fact_check_claims`.
4. Runs `INSERT INTO articles_fts(articles_fts) VALUES('optimize');` to merge b-tree segments.
5. `COMMIT;`

### 5.2 Complete Database Restore
If the entire SQLite database file is corrupted beyond FTS rebuilding:
```powershell
# Restore from most recent verified snapshot
python scripts/restore_db.py --backup data/backups/latest.db
# Run migrations and rebuild indexes
python scripts/migrate.py
python scripts/rebuild_fts.py
```
