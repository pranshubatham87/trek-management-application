<#
.SYNOPSIS
    One-time developer environment setup.
    Run from the repo root: .\scripts\setup-dev.ps1

.DESCRIPTION
    1. Installs pre-commit into a local .venv
    2. Installs the git hooks defined in .pre-commit-config.yaml
    3. Creates an initial .secrets.baseline so detect-secrets
       doesn't flag existing test fixtures and example files
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Write-Host "`n=== Trek Together — dev setup ===" -ForegroundColor Cyan

# ── 1. pre-commit ─────────────────────────────────────────────────────────────
Write-Host "`n[1/3] Installing pre-commit..." -ForegroundColor Yellow

$pipOk = $null
try { $pipOk = & pip --version 2>&1 } catch {}

if (-not $pipOk) {
    Write-Error "pip not found. Activate your virtualenv first: cd backend; .venv\Scripts\Activate.ps1"
    exit 1
}

pip install pre-commit detect-secrets

# ── 2. Install hooks ──────────────────────────────────────────────────────────
Write-Host "`n[2/3] Installing git hooks..." -ForegroundColor Yellow
pre-commit install
pre-commit install --hook-type commit-msg

# ── 3. Secrets baseline ───────────────────────────────────────────────────────
Write-Host "`n[3/3] Creating .secrets.baseline..." -ForegroundColor Yellow

if (-not (Test-Path ".secrets.baseline")) {
    detect-secrets scan `
        --exclude-files ".*\.example$" `
        --exclude-files "backend/tests/.*" `
        --exclude-files "frontend/node_modules/.*" `
        > .secrets.baseline
    Write-Host "  Created .secrets.baseline — commit this file." -ForegroundColor Green
} else {
    Write-Host "  .secrets.baseline already exists — updating..." -ForegroundColor Gray
    detect-secrets scan `
        --baseline .secrets.baseline `
        --exclude-files ".*\.example$" `
        --exclude-files "backend/tests/.*" `
        --exclude-files "frontend/node_modules/.*"
}

Write-Host "`nDone! Pre-commit hooks are installed." -ForegroundColor Green
Write-Host "Run 'pre-commit run --all-files' to check the entire codebase."
