"""LedgerMind backend doctor: diagnose why the API might not start/reach.

Run from backend/ with the venv active:  python scripts/doctor.py
"""
import importlib.util
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
BACKEND_DIR = Path(__file__).resolve().parents[1]

ok_all = True


def check(label, ok, detail="", fix=""):
    global ok_all
    ok_all = ok_all and ok
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {label}" + (f" — {detail}" if detail else ""))
    if not ok and fix:
        print(f"       Fix: {fix}")


print("== LedgerMind backend doctor ==\n")

# Python version (PaddleOCR prefers 3.11)
v = sys.version_info
check("Python version", v >= (3, 9), f"{v.major}.{v.minor}.{v.micro}",
      "Install Python 3.11 (3.9+ works for everything except maybe PaddleOCR).")

# .env presence
env_path = BACKEND_DIR / ".env"
check("backend/.env exists", env_path.exists(),
      str(env_path) if env_path.exists() else "missing",
      "Copy the template:  cp .env.example .env   (Windows: copy .env.example .env)")

# App imports
try:
    from app.main import app  # noqa: F401
    check("App imports (app.main)", True)
except Exception as exc:
    check("App imports (app.main)", False, repr(exc),
          "Run pip install -r requirements.txt inside the activated venv, and run uvicorn from backend/ (not project root).")

# Database connection (only if imports worked)
try:
    from sqlalchemy import inspect, text
    from app.core.config import DATABASE_KIND, DATABASE_URL
    from app.core.database import engine

    masked = DATABASE_URL.split("@")[-1] if "@" in DATABASE_URL else DATABASE_URL
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    tables = inspect(engine).get_table_names()
    check("Database connection", True, f"{DATABASE_KIND} ({masked}), tables: {', '.join(tables) or 'none yet'}")
    if not tables:
        print("       Note: tables are created automatically on backend startup (or run python scripts/init_db.py).")
except Exception as exc:
    check("Database connection", False, repr(exc)[:300],
          "Start PostgreSQL, create the DB (createdb ledgermind), and fix DATABASE_URL in backend/.env. "
          "Quick test: comment out DATABASE_URL to use the SQLite fallback.")

# Optional heavy deps
for mod, label, hint in [
    ("paddleocr", "PaddleOCR", "pip install paddleocr paddlepaddle (use Python 3.11) — optional, app works without it."),
    ("langgraph", "LangGraph", "pip install langgraph — optional, assistant falls back to direct logic."),
]:
    present = importlib.util.find_spec(mod) is not None
    check(f"{label} installed", present, "yes" if present else "no", hint)

print("\n== " + ("All critical checks passed. Start the API: uvicorn app.main:app --reload --port 8000" if ok_all
                 else "Fix the FAIL items above, then re-run this doctor.") + " ==")
