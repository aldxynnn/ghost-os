<#
.SYNOPSIS
    Builds the complete GhostOS Windows release:
      1. PyInstaller backend sidecar (`backend/dist/ghost-os-backend/ghost-os-backend.exe`)
      2. Sidecar `--self-check` smoke verification
      3. Electron HUD TypeScript typecheck + Vite/Electron production build
      4. electron-builder Windows portable (`GhostOS-2.0.0-win-x64.exe`) + NSIS installer
      5. SHA-256 checksums (`desktop-hud/release/SHA256SUMS.txt`)
.PARAMETER SkipBackend
    Skip rebuilding PyInstaller sidecar if `backend/dist/ghost-os-backend/ghost-os-backend.exe` already exists.
.PARAMETER PortableOnly
    Build only the single-file portable executable (`GhostOS-2.0.0-win-x64.exe`).
.EXAMPLE
    .\scripts\build-release.ps1
#>
[CmdletBinding()]
param(
    [switch]$SkipBackend,
    [switch]$PortableOnly
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RootDir "backend"
$HudDir = Join-Path $RootDir "desktop-hud"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$SidecarExe = Join-Path $BackendDir "dist\ghost-os-backend\ghost-os-backend.exe"
$ReleaseDir = Join-Path $HudDir "release"

if (-not (Test-Path $VenvPython)) {
    throw "Python venv not found at $VenvPython. Run .\scripts\setup.ps1 first."
}

Write-Host ""
Write-Host "  GHOST OS // Windows Production Release Builder" -ForegroundColor Cyan
Write-Host "  ----------------------------------------------" -ForegroundColor DarkGray

if (-not $SkipBackend -or -not (Test-Path $SidecarExe)) {
    Write-Host "  [1/4] Building PyInstaller backend sidecar (ghost-os-backend.exe)..." -ForegroundColor White
    & $VenvPython -m PyInstaller `
        (Join-Path $BackendDir "packaging\ghost-os-backend.spec") `
        --noconfirm `
        --clean `
        --distpath (Join-Path $BackendDir "dist") `
        --workpath (Join-Path $BackendDir "build")
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller build failed with exit code $LASTEXITCODE."
    }
} else {
    Write-Host "  [1/4] Reusing existing sidecar at $SidecarExe" -ForegroundColor DarkGray
}

Write-Host "  [2/4] Running sidecar --self-check..." -ForegroundColor White
$selfCheck = & $SidecarExe --self-check
if ($LASTEXITCODE -ne 0) {
    Write-Host $selfCheck -ForegroundColor Red
    throw "Sidecar --self-check failed."
}
Write-Host "  [+] Sidecar self-check passed." -ForegroundColor Green

Write-Host "  [3/4] Running Electron HUD typecheck & production build..." -ForegroundColor White
Push-Location $HudDir
try {
    npm run typecheck
    if ($LASTEXITCODE -ne 0) { throw "HUD typecheck failed." }

    npm run build
    if ($LASTEXITCODE -ne 0) { throw "HUD build failed." }

    Write-Host "  [4/4] Packaging Windows executable via electron-builder..." -ForegroundColor White
    if ($PortableOnly) {
        npx electron-builder --win portable --x64 --config electron-builder.yml
    } else {
        npx electron-builder --win --x64 --config electron-builder.yml
    }
    if ($LASTEXITCODE -ne 0) { throw "electron-builder failed." }
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "  Artifacts generated in desktop-hud\release\:" -ForegroundColor Cyan
$hudPkg = Get-Content (Join-Path $HudDir "package.json") -Raw | ConvertFrom-Json
$pkgVer = $hudPkg.version
$exes = Get-ChildItem -Path $ReleaseDir -Filter "GhostOS-$pkgVer-*.exe" -ErrorAction SilentlyContinue | Sort-Object Name
$hashLines = @()
foreach ($file in $exes) {
    $hash = (Get-FileHash -Path $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    $sizeMb = [Math]::Round($file.Length / 1MB, 2)
    Write-Host ("  [+] {0} ({1} MB)  sha256:{2}" -f $file.Name, $sizeMb, $hash.Substring(0, 16)) -ForegroundColor Green
    $hashLines += "$hash  $($file.Name)"
}
if ($hashLines.Count -gt 0) {
    Set-Content -Path (Join-Path $ReleaseDir "SHA256SUMS.txt") -Value $hashLines -Encoding ASCII
}
Write-Host ""
