# ==============================================================================
# NewsLens India — Developer & Operations Helper (PowerShell)
# Unified management CLI for Windows environments
# ==============================================================================

[CmdletBinding()]
param (
    [switch]$Test,
    [switch]$Build,
    [switch]$Up,
    [switch]$Down,
    [switch]$Logs,
    [switch]$Backup,
    [string]$Restore = "",
    [switch]$Smoke,
    [switch]$Help
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

function Show-Help {
    Write-Host @"
NewsLens India — Operations Helper
Usage:
    .\scripts\dev.ps1 -Test          Run backend and frontend test suites
    .\scripts\dev.ps1 -Build         Compile frontend production assets
    .\scripts\dev.ps1 -Up            Start Docker Compose services
    .\scripts\dev.ps1 -Down          Stop Docker Compose services
    .\scripts\dev.ps1 -Logs          Follow Docker Compose logs
    .\scripts\dev.ps1 -Backup        Perform online SQLite database backup
    .\scripts\dev.ps1 -Restore <p>   Restore database from backup archive
    .\scripts\dev.ps1 -Smoke         Execute production smoke test suite
    .\scripts\dev.ps1 -Help          Display this help message
"@
}

if ($Help -or ($PSBoundParameters.Count -eq 0)) {
    Show-Help
    exit 0
}

if ($Test) {
    Write-Host "[+] Running backend quality & invariant tests..." -ForegroundColor Cyan
    python -m pytest tests/test_observability.py tests/test_cross_layer_consistency.py tests/test_invariants.py tests/test_database_performance.py -q
    
    Write-Host "[+] Running frontend tests and linter..." -ForegroundColor Cyan
    Set-Location (Join-Path $RepoRoot "frontend")
    pnpm test
    npx oxlint
    Set-Location $RepoRoot
    Write-Host "[✓] All tests passed." -ForegroundColor Green
    exit 0
}

if ($Build) {
    Write-Host "[+] Building frontend production assets..." -ForegroundColor Cyan
    Set-Location (Join-Path $RepoRoot "frontend")
    pnpm run build
    Set-Location $RepoRoot
    Write-Host "[✓] Frontend built successfully." -ForegroundColor Green
    exit 0
}

if ($Backup) {
    Write-Host "[+] Triggering SQLite online backup..." -ForegroundColor Cyan
    python (Join-Path $RepoRoot "scripts\backup_db.py")
    exit 0
}

if ($Restore -ne "") {
    Write-Host "[+] Triggering SQLite database restoration from $Restore..." -ForegroundColor Cyan
    python (Join-Path $RepoRoot "scripts\restore_db.py") $Restore
    exit 0
}

if ($Smoke) {
    Write-Host "[+] Running production smoke tests..." -ForegroundColor Cyan
    python (Join-Path $RepoRoot "scripts\smoke_test.py")
    exit 0
}

if ($Up) {
    Write-Host "[+] Starting NewsLens Docker services..." -ForegroundColor Cyan
    docker compose up -d
    exit 0
}

if ($Down) {
    Write-Host "[+] Stopping NewsLens Docker services..." -ForegroundColor Cyan
    docker compose down
    exit 0
}

if ($Logs) {
    docker compose logs -f
    exit 0
}
