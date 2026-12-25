# LedgerMind AI — one-time local setup for Windows (PowerShell). Run from project root.
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot/.."

Write-Host "==> Backend virtualenv + dependencies"
Set-Location backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Write-Host "    Edit backend/.env: set DATABASE_URL (PostgreSQL) and JWT_SECRET."
Set-Location ..

Write-Host "==> Frontend dependencies"
Set-Location frontend
npm install
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Set-Location ..

Write-Host "Setup done. Then:"
Write-Host "  createdb ledgermind"
Write-Host "  cd backend; .\.venv\Scripts\Activate.ps1; python scripts/seed_data.py"
Write-Host "  uvicorn app.main:app --reload --port 8000"
Write-Host "  cd ..\frontend; npm run dev   ->  http://localhost:5173"
