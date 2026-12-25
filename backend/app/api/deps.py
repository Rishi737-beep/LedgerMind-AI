from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import Category, Transaction, User


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Missing or invalid Authorization header.")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token.")
    user = db.query(User).get(user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    return user


def serialize_transaction(txn: Transaction, db: Session) -> dict:
    cat_name = None
    if txn.category_id:
        cat = db.query(Category).get(txn.category_id)
        cat_name = cat.name if cat else None
    return {
        "id": txn.id, "user_id": txn.user_id, "document_id": txn.document_id,
        "bank_import_id": txn.bank_import_id, "transaction_date": txn.transaction_date,
        "description": txn.description, "counterparty_name": txn.counterparty_name,
        "kind": txn.kind, "amount": float(txn.amount),
        "tax_amount": float(txn.tax_amount) if txn.tax_amount is not None else None,
        "currency": txn.currency or "INR", "category_id": txn.category_id,
        "category_name": cat_name, "payment_method": txn.payment_method,
        "reference_number": txn.reference_number, "source": txn.source,
        "status": txn.status, "match_status": txn.match_status,
        "matched_transaction_id": txn.matched_transaction_id, "notes": txn.notes,
        "created_at": txn.created_at,
    }


def paginate(query, page: int, limit: int):
    total = query.count()
    items = query.offset((page - 1) * limit).limit(limit).all()
    return {"items": items, "total": total, "page": page, "limit": limit,
            "pages": max(1, (total + limit - 1) // limit)}
