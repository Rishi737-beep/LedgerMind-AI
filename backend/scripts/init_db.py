"""Create all tables and seed system categories. Run: python scripts/init_db.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal, init_db  # noqa: E402
from app.services.common import ensure_system_categories  # noqa: E402

if __name__ == "__main__":
    init_db()
    db = SessionLocal()
    try:
        cats = ensure_system_categories(db)
        print(f"Database initialised with {len(cats)} system categories.")
    finally:
        db.close()
