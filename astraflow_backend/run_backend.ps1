# AstraFlow Python Backend Launcher
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "Starting AstraFlow AI & Backend Engine..." -ForegroundColor Yellow
Write-Host "==========================================================" -ForegroundColor Cyan

$PythonExe = "D:\5.1\python\bin\python.exe"
if (-Not (Test-Path $PythonExe)) {
    Write-Host "Using system python from PATH..." -ForegroundColor Yellow
    $PythonExe = "python"
}

$RepoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $RepoRoot
try {
    & $PythonExe -m astraflow_backend.app
} finally {
    Pop-Location
}
