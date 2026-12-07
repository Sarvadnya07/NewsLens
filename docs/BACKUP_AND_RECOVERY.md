# NewsLens Database Backup, Restore & WAL Maintenance Runbook

## 1. Backup Strategy Overview

NewsLens uses the official SQLite Online Backup API (`sqlite3.Connection.backup`), guaranteeing point-in-time consistency for live WAL databases without blocking concurrent readers or writers.

### Backup File Naming Convention
```
data/backups/newslens_backup_YYYYMMDD_HHMMSS_microseconds.db
```

---

## 2. Automated & Manual Backup Commands

### Manual Backup Execution
```bash
# Python CLI:
python scripts/backup_db.py --retention-days 7

# PowerShell Helper (Windows):
.\scripts\dev.ps1 -Backup

# Linux Makefile:
make backup
```

### Verification Conducted by `backup_db.py`
Every backup execution automatically runs:
1. `PRAGMA integrity_check` $\to$ must return `ok`.
2. `PRAGMA foreign_key_check` $\to$ must return 0 violations.
3. Schema migration audit $\to$ verifies `schema_migrations` contains latest version.
4. Record count reconciliation $\to$ confirms article and discovery row counts.

---

## 3. Scheduled Automated Backups (Cron / Task Scheduler)

### Linux Crontab (`/etc/cron.d/newslens-backup`)
Execute every 6 hours with 14-day retention:
```cron
0 */6 * * * root cd /var/lib/newslens && /var/lib/newslens/venv/bin/python scripts/backup_db.py --retention-days 14 >> /var/log/newslens/backup.log 2>&1
```

### Windows Scheduled Task (PowerShell)
```powershell
Register-ScheduledTask -TaskName "NewsLens-Backup" `
    -Action (New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-File C:\NewsLens\scripts\dev.ps1 -Backup") `
    -Trigger (New-ScheduledTaskTrigger -Daily -At 2am)
```

---

## 4. Disaster Recovery & Database Restoration

> [!WARNING]
> Never restore directly over an active database while application processes are writing. Always execute the safe restoration tool `scripts/restore_db.py`.

### Safe Restoration Workflow
```mermaid
sequenceDiagram
    autonumber
    actor Admin
    participant Script as scripts/restore_db.py
    participant Backup as Target Backup .db
    participant Active as data/newslens.db

    Admin->>Script: Run restore_database(backup_file)
    Script->>Backup: Run integrity_check & foreign_key_check
    Script->>Active: Create emergency pre-restore safety snapshot
    Script->>Script: Copy backup to temporary intermediate file (newslens.restoring.tmp)
    Script->>Script: Verify intermediate copy
    Script->>Active: Remove stale newslens.db-wal and newslens.db-shm
    Script->>Active: Atomic replace intermediate file -> newslens.db
    Script->>Active: Post-restore verification
    Script-->>Admin: SUCCESS (Article count & schema version verified)
```

### Restoration Command
```bash
# Python:
python scripts/restore_db.py data/backups/newslens_backup_20261114_183529.db

# PowerShell:
.\scripts\dev.ps1 -Restore data/backups/newslens_backup_20261114_183529.db

# Makefile:
make restore FILE=data/backups/newslens_backup_20261114_183529.db
```

---

## 5. WAL Checkpoint Maintenance

NewsLens configures SQLite in Write-Ahead Logging (`WAL`) mode. Over time, heavy ingestion can increase the size of `newslens.db-wal`.

### Checkpoint Modes
1. `PASSIVE` (Default): Moves available frames without waiting or blocking readers.
2. `RESTART`: Waits for active readers to finish, then moves all frames.
3. `TRUNCATE`: Checkpoints all frames and truncates the WAL file to 0 bytes.

### Execution Command
```bash
python scripts/wal_checkpoint.py --mode PASSIVE
```
Recommended schedule: Run `PASSIVE` daily or after large batch ingestion jobs.
