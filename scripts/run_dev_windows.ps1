#!/usr/bin/env pwsh
<#
Start development servers: backend (uvicorn) and frontend (vite dev).

Run from repository root:

    scripts\run_dev_windows.ps1

This script launches both processes in separate windows.
#>

Write-Host "Starting backend (uvicorn) and frontend (vite) dev servers..."

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python not found in PATH. Install Python 3.10+ and re-run this script."
    exit 1
}

$python = "python"
$uvArgs = "-m uvicorn backend.app:app --reload --app-dir ."

Start-Process -NoNewWindow -FilePath $python -ArgumentList $uvArgs
Write-Host "Backend started (uvicorn)."

if (Test-Path frontend) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        Write-Warning "npm not found — please start frontend manually in /frontend."
    } else {
        Start-Process -NoNewWindow -FilePath "npm" -ArgumentList "run dev" -WorkingDirectory "frontend"
        Write-Host "Frontend dev server started (npm run dev)."
    }
}

Write-Host "Dev servers launched. API docs: http://127.0.0.1:8000/docs"
