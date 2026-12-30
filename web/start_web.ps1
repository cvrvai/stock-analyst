$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path "web\frontend\dist\index.html")) {
    Write-Host "Building frontend production bundle..."
    Push-Location "web\frontend"
    npm run build
    Pop-Location
}

$env:CUDA_VISIBLE_DEVICES = ""
Write-Host "Starting AI Stock Analyst Web Terminal at http://127.0.0.1:8000 ..."
python -m uvicorn web.backend.main:app --host 127.0.0.1 --port 8000
