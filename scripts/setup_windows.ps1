#!/usr/bin/env pwsh
<#
Setup script for Windows: creates virtualenv, installs Python deps, and installs frontend npm packages.
Run from repository root in PowerShell (run as normal user):

    \scripts\setup_windows.ps1

#>
Write-Host "Starting setup..."

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "Python not found in PATH. Install Python 3.10+ and re-run this script."
    exit 1
}

$venvPath = Join-Path -Path (Get-Location) -ChildPath ".venv"
if (-not (Test-Path $venvPath)) {
    Write-Host "Creating virtualenv at $venvPath"
    python -m venv .venv
} else {
    Write-Host "Virtualenv already exists at $venvPath"
}

$pip = Join-Path -Path $venvPath -ChildPath "Scripts\pip.exe"
if (-not (Test-Path $pip)) { $pip = "python -m pip" }

Write-Host "Upgrading pip and installing Python dependencies..."
& $pip install --upgrade pip
& $pip install -r requirements.txt

if (Test-Path "frontend") {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        Write-Warning "npm not found — skipping frontend install. Install Node.js and run 'npm install' in frontend manually."
    } else {
        Write-Host "Installing frontend dependencies (frontend/)"
        Push-Location frontend
        npm install
        Pop-Location
    }
}

Write-Host "Setup complete. To run dev servers: scripts\run_dev_windows.ps1"
