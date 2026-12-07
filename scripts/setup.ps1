<#
.SYNOPSIS
    Bootstraps GhostOS dependencies (Python virtual environment + Electron HUD packages) on Windows.
.EXAMPLE
    .\scripts\setup.ps1
#>
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RootDir "backend"
$HudDir = Join-Path $RootDir "desktop-hud"
$VenvDir = Join-Path $BackendDir ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

Write-Host ""
Write-Host "  GHOST OS // Environment Setup" -ForegroundColor Cyan
Write-Host "  ----------------------------------------" -ForegroundColor DarkGray

if (-not (Test-Path (Join-Path $RootDir ".env"))) {
    Copy-Item (Join-Path $RootDir ".env.example") (Join-Path $RootDir ".env")
    Write-Host "  [+] Created .env from .env.example (defaults to offline mock provider)" -ForegroundColor Green
}

Write-Host "  [1/3] Creating Python virtual environment..." -ForegroundColor White
if (-not (Test-Path $VenvPython)) {
    python -m venv $VenvDir
}

Write-Host "  [2/3] Installing Python backend + dev dependencies..." -ForegroundColor White
& $VenvPython -m pip install --upgrade pip --quiet
& $VenvPython -m pip install -e "$BackendDir[dev]"

Write-Host "  [3/3] Installing Electron HUD Node.js dependencies..." -ForegroundColor White
Push-Location $HudDir
try {
    if (Test-Path (Join-Path $HudDir "package-lock.json")) {
        npm ci
    } else {
        npm install
    }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "  Setup complete. Run .\scripts\dev.ps1 to launch GhostOS." -ForegroundColor Cyan
Write-Host ""
