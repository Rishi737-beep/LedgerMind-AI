from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, paginate, serialize_transaction
from app.core.database import get_db
from app.models import Category, Classification, Transaction, User
from app.schemas import (
    CategorizeRequest, CategorizeResponse, TransactionCreate, TransactionOut, TransactionUpdate,
)
from app.services import categorization_service
from app.services.common import find_category, make_dedup_hash

router = APIRouter(prefix="/transactions", tags=["Transactions"])


def _get_owned(db: Session, user_id: int, txn_id: int) -> Transaction:
    txn = db.query(Transaction).get(txn_id)
    if not txn or txn.user_id != user_id:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    return txn


@router.get("")
def list_transactions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    limit: int = Query(25, ge=1, le=200),
    kind: str | None = None,
    category_id: int | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    source: str | None = None,
    counterparty: str | None = None,
    search: str | None = None,
    date_from: date | None = Query(default=None, alias="from"),
    date_to: date | None = Query(default=None, alias="to"),
):
    q = db.query(Transaction).filter(Transaction.user_id == user.id)
    if kind:
        q = q.filter(Transaction.kind == kind)
    if category_id:
        q = q.filter(Transaction.category_id == category_id)
    if status_filter:
        q = q.filter(Transaction.status == status_filter)
    if source:
        q = q.filter(Transaction.source == source)
    if counterparty:
        q = q.filter(Transaction.counterparty_name.ilike(f"%{counterparty}%"))
    if search:
        q = q.filter(Transaction.description.ilike(f"%{search}%"))
    if date_from:
        q = q.filter(Transaction.transaction_date >= date_from)
    if date_to:
        q = q.filter(Transaction.transaction_date <= date_to)
    q = q.order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
    result = paginate(q, page, limit)
    result["items"] = [serialize_transaction(t, db) for t in result["items"]]
    return result


@router.post("/categorize/suggest", response_model=CategorizeResponse)
def suggest_category(payload: CategorizeRequest, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    name, kind, confidence, method = categorization_service.suggest(
        db, user.id, payload.description, payload.counterparty_name)
    cat_id = None
    if name:
        cat = find_category(db, user.id, name, kind)
        cat_id = cat.id if cat else None
    return {"category_name": name, "category_id": cat_id, "kind": kind,
            "confidence": confidence, "method": method}


@router.post("", status_code=201)
def create_transaction(payload: TransactionCreate, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    if payload.kind not in ("income", "expense"):
        raise HTTPException(status_code=400, detail="kind must be income or expense.")
    amount = Decimal(str(payload.amount)).quantize(Decimal("0.01"))
    dedup = make_dedup_hash(user.id, payload.transaction_date, amount,
                            payload.counterparty_name, payload.reference_number, payload.description)
    txn = Transaction(
        user_id=user.id, transaction_date=payload.transaction_date,
        description=payload.description.strip(), counterparty_name=payload.counterparty_name,
        kind=payload.kind, amount=amount,
        tax_amount=Decimal(str(payload.tax_amount)) if payload.tax_amount is not None else None,
        currency=(payload.currency or "INR").upper(), category_id=payload.category_id,
        payment_method=payload.payment_method, reference_number=payload.reference_number,
        notes=payload.notes, source="manual",
        status=payload.status or "confirmed", dedup_hash=dedup,
    )
    db.add(txn)
    db.flush()
    if not txn.category_id:
        categorization_service.categorize_transaction(db, txn, user.id)
    db.commit()
    db.refresh(txn)
    return serialize_transaction(txn, db)


@router.get("/{txn_id}")
def get_transaction(txn_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return serialize_transaction(_get_owned(db, user.id, txn_id), db)


@router.patch("/{txn_id}")
def update_transaction(txn_id: int, payload: TransactionUpdate,
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    txn = _get_owned(db, user.id, txn_id)
    data = payload.model_dump(exclude_unset=True)
    category_changed = "category_id" in data and data["category_id"] != txn.category_id
    for field, value in data.items():
        if field in ("amount", "tax_amount") and value is not None:
            value = Decimal(str(value)).quantize(Decimal("0.01"))
        setattr(txn, field, value)
    txn.dedup_hash = make_dedup_hash(user.id, txn.transaction_date, txn.amount,
                                     txn.counterparty_name, txn.reference_number, txn.description)
    if category_changed and txn.category_id:
        cat = db.query(Category).get(txn.category_id)
        db.add(Classification(
            user_id=user.id, transaction_id=txn.id, description=txn.description,
            predicted_category=cat.name if cat else None,
            predicted_kind=txn.kind, confidence=1.0, method="manual", is_accepted=True,
        ))
    db.commit()
    db.refresh(txn)
    return serialize_transaction(txn, db)


@router.post("/{txn_id}/confirm")
def confirm_transaction(txn_id: int, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    txn = _get_owned(db, user.id, txn_id)
    txn.status = "confirmed"
    # Confirming an AI-suggested category accepts it as a training label.
    latest = (db.query(Classification)
              .filter(Classification.transaction_id == txn.id, Classification.is_accepted.is_(None))
              .order_by(Classification.id.desc()).first())
    if latest and txn.category_id:
        latest.is_accepted = True
    db.commit()
    db.refresh(txn)
    return serialize_transaction(txn, db)


@router.delete("/{txn_id}")
def delete_transaction(txn_id: int, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    txn = _get_owned(db, user.id, txn_id)
    db.delete(txn)
    db.commit()
    return {"message": "Transaction deleted."}
