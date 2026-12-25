from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import User
from app.schemas import AssistantRequest, AssistantResponse
from app.services.assistant_service import ask

router = APIRouter(prefix="/assistant", tags=["AI Assistant"])


@router.post("/chat", response_model=AssistantResponse)
def chat(payload: AssistantRequest, user: User = Depends(get_current_user),
         db: Session = Depends(get_db)):
    result = ask(db, user.id, payload.message)
    return {"answer": result["answer"], "intent": result["intent"],
            "tools_used": result.get("tools_used", []), "data": result.get("data", {})}
