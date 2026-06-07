# One-click bootstrap for datacom-kudos-system (Windows PowerShell)
$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
$VenvPip = Join-Path $Root ".venv\Scripts\pip.exe"

Write-Host "==> [1/4] Checking Python..." -ForegroundColor Cyan
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python not found. Install Python 3.11+ and enable Add to PATH."
}
& python --version

Write-Host "==> [2/4] Creating virtualenv .venv ..." -ForegroundColor Cyan
if (-not (Test-Path $VenvPython)) {
    python -m venv (Join-Path $Root ".venv")
}
& $VenvPython -m pip install --upgrade pip --quiet

Write-Host "==> [3/4] Installing package (editable) + dev deps ..." -ForegroundColor Cyan
Push-Location $Root
try {
    & $VenvPip install -e ".[dev]"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "    Retrying with prebuilt wheels only..." -ForegroundColor Yellow
        & $VenvPip install -e ".[dev]" --only-binary=:all:
        if ($LASTEXITCODE -ne 0) { throw "pip install failed." }
    }
} finally {
    Pop-Location
}

Write-Host "==> [4/4] Running startup self-check..." -ForegroundColor Cyan
& $VenvPython -c "from kudos import startup_self_check; startup_self_check(); print('SELF_CHECK OK')"
if ($LASTEXITCODE -ne 0) { throw "Startup self-check failed." }

Write-Host ""
Write-Host "Done! Start the server:" -ForegroundColor Green
Write-Host "  .\run.ps1"
Write-Host "  API docs: http://127.0.0.1:8000/docs"
