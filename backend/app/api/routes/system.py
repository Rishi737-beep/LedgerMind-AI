import importlib.util

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import (
    DATABASE_KIND, GEMINI_API_KEY, GEMINI_MODEL, JWT_USING_DEFAULT_SECRET,
)
from app.core.database import get_db
from app.models import User
from app.services import categorization_service
from app.services.ocr_service import paddleocr_available

router = APIRouter(tags=["System"])


@router.get("/system/info")
def system_info(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    has_langgraph = importlib.util.find_spec("langgraph") is not None
    has_langchain = importlib.util.find_spec("langchain_google_genai") is not None
    return {
        "database": DATABASE_KIND,
        "database_connected": db_ok,
        "gemini_configured": bool(GEMINI_API_KEY),
        "gemini_model": GEMINI_MODEL if GEMINI_API_KEY else None,
        "gemini_message": None if GEMINI_API_KEY else
            "GEMINI_API_KEY is not set — rule-based extraction and the database-driven assistant work normally; "
            "add GEMINI_API_KEY to backend/.env to enable Gemini understanding.",
        "paddleocr_installed": paddleocr_available(),
        "paddleocr_message": None if paddleocr_available() else
            "PaddleOCR is not installed — scanned PDFs/images cannot be OCR'd (digital PDF text still works). "
            "Install requirements.txt on Python 3.11 to enable it.",
        "langchain_installed": has_langchain,
        "langgraph_installed": has_langgraph,
        "langgraph_message": None if has_langgraph else
            "LangGraph is not installed — the assistant runs the same intent/tool logic directly.",
        "jwt_using_default_secret": JWT_USING_DEFAULT_SECRET,
        "sklearn_model": categorization_service.model_metadata() or {"trained": False},
    }


@router.get("/ml/model-info")
def model_info(user: User = Depends(get_current_user)):
    return categorization_service.model_metadata() or {
        "trained": False,
        "reason": "No model trained yet. Categorise at least 10 transactions, then POST /ml/retrain.",
    }


@router.post("/ml/retrain")
def retrain(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return categorization_service.train_model(db, user.id)
