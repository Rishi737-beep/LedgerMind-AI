#!/usr/bin/env bash
# LedgerMind AI — one-time local setup for Linux/macOS (Windows: see README, same steps with .venv\Scripts\activate)
set -e
cd "$(dirname "$0")/.."
echo "==> Backend virtualenv + dependencies"
cd backend
python3.11 -m venv .venv || python3 -m venv .venv
./.venv/bin/pip install --upgrade pip
./.venv/bin/pip install -r requirements.txt
[ -f .env ] || cp .env.example .env
echo "    Edit backend/.env: set DATABASE_URL (PostgreSQL) and JWT_SECRET."
cd ..
echo "==> Frontend dependencies"
cd frontend
npm install
[ -f .env ] || cp .env.example .env
cd ..
echo "Setup done. Then:"
echo "  createdb ledgermind   (or: createdb -U postgres ledgermind)"
echo "  cd backend && .venv/bin/python scripts/seed_data.py"
echo "  cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000"
echo "  cd frontend && npm run dev   ->  http://localhost:5173"
