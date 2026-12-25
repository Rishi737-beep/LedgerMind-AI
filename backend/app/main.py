"""LedgerMind AI — FastAPI application entry point."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.routes import assistant, auth, categories, documents, reports, statements, system, transactions
from app.core.config import CORS_ORIGINS, DATABASE_KIND
from app.core.database import SessionLocal, engine, init_db

@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        init_db()
        from app.services.common import ensure_system_categories
        db = SessionLocal()
        try:
            ensure_system_categories(db)
        finally:
            db.close()
    except Exception as exc:
        # Stay up so /health and /system/info can report the problem clearly
        # instead of the frontend only seeing "cannot reach backend".
        print(f"[LedgerMind] WARNING: database initialisation failed: {exc}")
        print("[LedgerMind] Check: PostgreSQL is running, database exists, DATABASE_URL in backend/.env is correct.")
        print("[LedgerMind] Quick test without PostgreSQL: comment out DATABASE_URL in backend/.env (SQLite fallback).")
        print("[LedgerMind] Run `python scripts/doctor.py` in backend/ for a full diagnosis.")
    yield

app = FastAPI(title="LedgerMind AI", version="1.0.0", lifespan=lifespan,
              description="Local AI-powered financial intelligence system.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (auth, categories, transactions, documents, statements, assistant, reports, system):
    app.include_router(module.router, prefix="/api/v1")




@app.get("/health")
def health_root():
    return {"status": "ok", "service": "ledgermind-ai"}


@app.get("/api/v1/health")
def health():
    db_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "database": DATABASE_KIND,
            "database_connected": db_ok, "service": "ledgermind-ai"}
