# Unified AstraFlow Monorepo Launcher (Backend + Frontend)
$ErrorActionPreference = "Stop"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  AstraFlow AI Traffic Intelligence - Full Stack Launcher" -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Cyan

$RepoRoot = $PSScriptRoot
$FrontendDir = Join-Path $RepoRoot "astraflow_frontend"

$PythonExe = "D:\5.1\python\bin\python.exe"
if (-Not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

$NpmExe = "npm.cmd"
if (-Not (Get-Command $NpmExe -ErrorAction SilentlyContinue)) {
    $NpmExe = "npm"
}

if (-Not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "Installing Angular frontend dependencies..." -ForegroundColor Yellow
    Push-Location $FrontendDir
    try {
        & $NpmExe install
    } finally {
        Pop-Location
    }
}

Write-Host ""
Write-Host "Starting Flask AI Backend  -> http://127.0.0.1:5000" -ForegroundColor Green
Write-Host "Starting Angular Dashboard -> http://localhost:4200" -ForegroundColor Green
Write-Host "Demo Login: admin@astraflow.ai / admin123" -ForegroundColor Gray
Write-Host "Press Ctrl+C to stop both services." -ForegroundColor DarkGray
Write-Host ""

$BackendProc = Start-Process -FilePath $PythonExe `
    -ArgumentList "-m", "astraflow_backend.app" `
    -WorkingDirectory $RepoRoot `
    -NoNewWindow `
    -PassThru

try {
    Push-Location $FrontendDir
    & $NpmExe start
} finally {
    Pop-Location
    if ($BackendProc -and -Not $BackendProc.HasExited) {
        Write-Host "`nStopping Flask AI Backend (PID $($BackendProc.Id))..." -ForegroundColor Yellow
        Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue
    }
}
