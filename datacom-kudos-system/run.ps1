# Start Datacom Kudos API server
$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Host "Virtualenv not found. Running setup first..." -ForegroundColor Yellow
    & (Join-Path $Root "setup.ps1")
}

& $VenvPython -m kudos --reload
