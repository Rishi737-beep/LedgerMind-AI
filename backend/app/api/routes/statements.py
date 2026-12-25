from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import MAX_UPLOAD_MB, UPLOAD_DIR
from app.core.database import get_db
from app.models import Document, Transaction, User
from app.services.statement_service import import_statement, reconciliation

router = APIRouter(tags=["Bank Statements"])


class MatchRequest(BaseModel):
    statement_transaction_id: int
    transaction_id: int | None = None
    document_id: int | None = None


@router.post("/imports/bank-statement")
async def upload_statement(file: UploadFile = File(...),
                           user: User = Depends(get_current_user),
                           db: Session = Depends(get_db)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".csv", ".xlsx", ".xls"):
        raise HTTPException(status_code=400, detail="Please upload a CSV or Excel (.xlsx/.xls) bank statement.")
    content = await file.read()
    if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"File exceeds {MAX_UPLOAD_MB} MB limit.")
    dest_dir = UPLOAD_DIR / "statements" / str(user.id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{db.query(Transaction.id).count()}_{file.filename}"
    dest.write_bytes(content)
    try:
        imp = import_statement(db, user.id, dest, file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Could not parse statement file: {exc}")
    return {
        "import_id": imp.id, "filename": imp.original_filename,
        "rows_imported": imp.rows_imported,
        "rows_skipped_duplicates": imp.rows_skipped_duplicates,
        "rows_skipped_invalid": imp.rows_skipped_invalid,
    }


@router.get("/statements/reconciliation")
def get_reconciliation(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return reconciliation(db, user.id)


@router.post("/statements/match")
def match_transaction(payload: MatchRequest, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    st = db.query(Transaction).get(payload.statement_transaction_id)
    if not st or st.user_id != user.id or st.source != "bank_statement":
        raise HTTPException(status_code=404, detail="Statement transaction not found.")
    linked = db.query(Transaction).get(payload.transaction_id) if payload.transaction_id else None
    if payload.transaction_id and (not linked or linked.user_id != user.id):
        raise HTTPException(status_code=404, detail="Ledger transaction not found.")
    if Decimal(str(st.amount)) != Decimal(str(linked.amount)):
        raise HTTPException(status_code=400, detail="Amounts must match exactly to reconcile.")

    st.match_status = "matched"
    st.matched_transaction_id = linked.id
    st.status = "confirmed"
    if linked.document_id:
        doc = db.query(Document).get(linked.document_id)
        if doc:
            doc.paid_status = "paid"
    elif payload.document_id:
        doc = db.query(Document).get(payload.document_id)
        if doc and doc.user_id == user.id:
            doc.paid_status = "paid"
    db.commit()
    return {"message": "Transaction reconciled.", "statement_transaction_id": st.id,
            "matched_transaction_id": linked.id}
