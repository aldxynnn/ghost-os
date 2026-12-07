<#
.SYNOPSIS
    One-click Windows launcher for GhostOS (FastAPI backend on 127.0.0.1 + Electron HUD).
.PARAMETER Provider
    Optional override for planner provider: mock, ollama, gemini, openai.
.PARAMETER Port
    Local-only backend port (default: 8765).
.PARAMETER DryRun
    Launch executor in safe dry-run mode (no real mouse/keyboard injection).
.EXAMPLE
    .\scripts\dev.ps1
    .\scripts\dev.ps1 -Provider mock -DryRun
    .\scripts\dev.ps1 -Provider ollama
#>
[CmdletBinding()]
param(
    [ValidateSet("", "mock", "ollama", "gemini", "openai")]
    [string]$Provider = "",
    [int]$Port = 8765,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RootDir "backend"
$HudDir = Join-Path $RootDir "desktop-hud"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Host "  [!] Python venv not found. Running scripts/setup.ps1 first..." -ForegroundColor Yellow
    & (Join-Path $PSScriptRoot "setup.ps1")
}

if (-not (Test-Path (Join-Path $HudDir "node_modules"))) {
    Write-Host "  [!] desktop-hud/node_modules not found. Installing..." -ForegroundColor Yellow
    Push-Location $HudDir
    try { npm install } finally { Pop-Location }
}

$env:GHOST_HOST = "127.0.0.1"
$env:GHOST_PORT = "$Port"
if ($Provider -ne "") {
    $env:GHOST_PROVIDER = $Provider
}
if ($DryRun) {
    $env:GHOST_DRY_RUN = "true"
}

Write-Host ""
Write-Host "  GHOST OS // Precision Instrument Launcher" -ForegroundColor Cyan
Write-Host "  Backend : http://127.0.0.1:$Port (local-only loopback)" -ForegroundColor DarkGray
Write-Host "  Hotkeys : Alt+Space (Command Bar) | Alt+V (Voice / Replan) | Esc (Kill Switch)" -ForegroundColor DarkGray
if ($Provider -ne "") {
    Write-Host "  Provider: $Provider" -ForegroundColor DarkGray
}
Write-Host "  Press Ctrl+C to stop both processes cleanly." -ForegroundColor DarkGray
Write-Host ""

$backendProc = $null
try {
    $env:PYTHONPATH = Join-Path $BackendDir "src"
    $backendProc = Start-Process -FilePath $VenvPython `
        -ArgumentList @("-m", "ghost_os") `
        -WorkingDirectory $RootDir `
        -PassThru `
        -NoNewWindow

    # Wait briefly for backend health check
    $healthUrl = "http://127.0.0.1:$Port/health"
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        if ($backendProc.HasExited) {
            throw "Backend exited prematurely with code $($backendProc.ExitCode)."
        }
        try {
            $resp = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 1 -ErrorAction Stop
            if ($resp.status -eq "ok") {
                $ready = $true
                break
            }
        } catch {
            Start-Sleep -Milliseconds 300
        }
    }

    if ($ready) {
        Write-Host "  [+] Backend ready at $healthUrl" -ForegroundColor Green
    } else {
        Write-Host "  [!] Backend still starting; launching Electron HUD (auto-reconnect enabled)..." -ForegroundColor Yellow
    }

    $env:VITE_GHOST_WS_URL = "ws://127.0.0.1:$Port/ws/hud"
    $env:VITE_GHOST_API_URL = "http://127.0.0.1:$Port"

    Push-Location $HudDir
    try {
        npm run dev
    } finally {
        Pop-Location
    }
} finally {
    if ($null -ne $backendProc -and -not $backendProc.HasExited) {
        Write-Host ""
        Write-Host "  [*] Stopping GhostOS backend (PID $($backendProc.Id))..." -ForegroundColor DarkGray
        Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
    }
    Write-Host "  [+] GhostOS stopped cleanly." -ForegroundColor Cyan
}
