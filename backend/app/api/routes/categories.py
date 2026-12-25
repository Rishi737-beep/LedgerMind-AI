from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import Category, Transaction, User
from app.schemas import CategoryCreate, CategoryOut, CategoryUpdate
from app.services.common import visible_categories

router = APIRouter(prefix="/categories", tags=["Categories"])


def _out(db: Session, cat: Category) -> dict:
    count = db.query(Transaction.id).filter(Transaction.category_id == cat.id).count()
    return {"id": cat.id, "user_id": cat.user_id, "name": cat.name, "kind": cat.kind,
            "color": cat.color, "is_system": bool(cat.is_system), "transaction_count": count}


@router.get("", response_model=list[CategoryOut])
def list_categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_out(db, c) for c in visible_categories(db, user.id)]


@router.post("", response_model=CategoryOut, status_code=201)
def create_category(payload: CategoryCreate, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    if payload.kind not in ("income", "expense"):
        raise HTTPException(status_code=400, detail="kind must be income or expense.")
    name = payload.name.strip()
    exists = db.query(Category).filter(
        Category.name.ilike(name), Category.kind == payload.kind,
        (Category.is_system.is_(True)) | (Category.user_id == user.id)).first()
    if exists:
        raise HTTPException(status_code=400, detail="A category with this name already exists.")
    cat = Category(user_id=user.id, name=name, kind=payload.kind,
                   color=payload.color or "#0E9F6E", is_system=False)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return _out(db, cat)


@router.patch("/{category_id}", response_model=CategoryOut)
def update_category(category_id: int, payload: CategoryUpdate,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cat = db.query(Category).get(category_id)
    if not cat or not (cat.is_system or cat.user_id == user.id):
        raise HTTPException(status_code=404, detail="Category not found.")
    if cat.is_system and cat.user_id != user.id:
        # System categories are shared defaults; clone instead of mutating others' data.
        raise HTTPException(status_code=400, detail="System categories cannot be edited. Create your own instead.")
    if payload.name:
        cat.name = payload.name.strip()
    if payload.kind in ("income", "expense"):
        cat.kind = payload.kind
    if payload.color:
        cat.color = payload.color
    db.commit()
    db.refresh(cat)
    return _out(db, cat)


@router.delete("/{category_id}")
def delete_category(category_id: int, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    cat = db.query(Category).get(category_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    if cat.is_system:
        raise HTTPException(status_code=400, detail="System categories cannot be deleted.")
    if cat.user_id != user.id:
        raise HTTPException(status_code=403, detail="You can only delete your own categories.")
    in_use = db.query(Transaction.id).filter(Transaction.category_id == cat.id).first()
    if in_use:
        raise HTTPException(status_code=400, detail="Category is in use by transactions. Move them first.")
    db.delete(cat)
    db.commit()
    return {"message": "Category deleted."}
