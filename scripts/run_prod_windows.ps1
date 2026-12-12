#!/usr/bin/env pwsh
<#
Build frontend and run backend to serve built assets.

Run from repository root:

    scripts\run_prod_windows.ps1
#>

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python not found in PATH. Install Python 3.10+ and re-run this script."
    exit 1
}

if (Test-Path frontend) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        Write-Warning "npm not found — cannot build frontend. Install Node.js and run 'npm run build' in frontend manually."
    } else {
        Push-Location frontend
        npm ci
        npm run build
        Pop-Location
    }
}

Write-Host "Starting backend (serving built frontend)..."
Start-Process -NoNewWindow -FilePath "python" -ArgumentList "-m uvicorn backend.app:app --host 0.0.0.0 --port 8000 --app-dir ."
Write-Host "Backend started on http://0.0.0.0:8000"
