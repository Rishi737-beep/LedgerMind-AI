"""Shared helpers: default categories, dedup hash, category lookup."""
import hashlib
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import Category, Transaction

# (name, kind, color)
DEFAULT_CATEGORIES = [
    ("Sales Revenue", "income", "#0E9F6E"),
    ("Salary Received", "income", "#2563EB"),
    ("Interest Income", "income", "#7C3AED"),
    ("Other Income", "income", "#64748B"),
    ("Office Rent", "expense", "#DC2626"),
    ("Software & SaaS", "expense", "#2563EB"),
    ("Marketing & Ads", "expense", "#F59E0B"),
    ("Travel & Transport", "expense", "#0891B2"),
    ("Food & Dining", "expense", "#EA580C"),
    ("Utilities & Bills", "expense", "#7C3AED"),
    ("Professional Services", "expense", "#334155"),
    ("Taxes & GST", "expense", "#B91C1C"),
    ("Office Supplies", "expense", "#65A30D"),
    ("Equipment", "expense", "#0F766E"),
    ("Salaries & Wages", "expense", "#1D4ED8"),
    ("Bank Charges", "expense", "#475569"),
    ("Other Expense", "expense", "#64748B"),
]


def ensure_system_categories(db: Session) -> list[Category]:
    existing = db.query(Category).filter(Category.is_system.is_(True)).all()
    if existing:
        return existing
    created = []
    for name, kind, color in DEFAULT_CATEGORIES:
        cat = Category(user_id=None, name=name, kind=kind, color=color, is_system=True)
        db.add(cat)
        created.append(cat)
    db.commit()
    for cat in created:
        db.refresh(cat)
    return created


def visible_categories(db: Session, user_id: int) -> list[Category]:
    """System defaults + the user's own categories."""
    ensure_system_categories(db)
    return (
        db.query(Category)
        .filter((Category.is_system.is_(True)) | (Category.user_id == user_id))
        .order_by(Category.kind.asc(), Category.name.asc())
        .all()
    )


def find_category(db: Session, user_id: int, name: str, kind: str | None = None) -> Category | None:
    q = db.query(Category).filter(
        Category.name.ilike(name),
        (Category.is_system.is_(True)) | (Category.user_id == user_id),
    )
    if kind:
        q = q.filter(Category.kind == kind)
    return q.first()


def get_or_create_category(db: Session, user_id: int, name: str, kind: str) -> Category:
    cat = find_category(db, user_id, name, kind)
    if cat:
        return cat
    cat = Category(user_id=user_id, name=name, kind=kind, is_system=False)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def make_dedup_hash(user_id: int, txn_date: date, amount, counterparty: str | None,
                    reference: str | None, description: str = "") -> str:
    amt = Decimal(str(amount)).quantize(Decimal("0.01"))
    raw = "|".join([
        str(user_id), str(txn_date), str(amt),
        (counterparty or "").strip().lower(),
        (reference or "").strip().lower(),
        description.strip().lower()[:80],
    ])
    return hashlib.sha256(raw.encode()).hexdigest()


def dedup_exists(db: Session, user_id: int, dedup_hash: str) -> bool:
    return (
        db.query(Transaction.id)
        .filter(Transaction.user_id == user_id, Transaction.dedup_hash == dedup_hash)
        .first()
        is not None
    )
