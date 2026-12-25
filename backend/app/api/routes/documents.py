import hashlib
import json
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import MAX_UPLOAD_MB, UPLOAD_DIR
from app.core.database import SessionLocal, get_db
from app.models import Document, Transaction, User
from app.schemas import DocumentDetailOut, DocumentOut, DocumentUpdate
from app.services import categorization_service, extraction_service, ocr_service
from app.services.common import dedup_exists, make_dedup_hash

router = APIRouter(prefix="/documents", tags=["Invoices"])

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}


def _out(doc: Document, detail: bool = False) -> dict:
    data = {
        "id": doc.id, "user_id": doc.user_id, "kind": doc.kind,
        "original_filename": doc.original_filename, "mime_type": doc.mime_type,
        "status": doc.status, "paid_status": doc.paid_status,
        "vendor_name": doc.vendor_name, "gstin": doc.gstin,
        "invoice_number": doc.invoice_number, "invoice_date": doc.invoice_date,
        "due_date": doc.due_date,
        "subtotal": float(doc.subtotal) if doc.subtotal is not None else None,
        "tax_amount": float(doc.tax_amount) if doc.tax_amount is not None else None,
        "total_amount": float(doc.total_amount) if doc.total_amount is not None else None,
        "currency": doc.currency or "INR", "ocr_source": doc.ocr_source,
        "extraction_source": doc.extraction_source,
        "extraction_confidence": doc.extraction_confidence,
        "is_duplicate": bool(doc.is_duplicate), "duplicate_reason": doc.duplicate_reason,
        "error_message": doc.error_message, "transaction_id": doc.transaction_id,
        "has_ocr_text": bool(doc.ocr_text), "created_at": doc.created_at,
        "updated_at": doc.updated_at,
    }
    if detail:
        data["ocr_text"] = doc.ocr_text
        data["raw_extraction"] = doc.raw_extraction
    return data


def _get_owned(db: Session, user_id: int, doc_id: int) -> Document:
    doc = db.query(Document).get(doc_id)
    if not doc or doc.user_id != user_id:
        raise HTTPException(status_code=404, detail="Document not found.")
    return doc


def _check_duplicate(db: Session, doc: Document) -> None:
    """Duplicate = same file checksum, or same vendor+invoice no.+total as another document."""
    dup_reason = None
    if doc.checksum_sha256:
        hit = (db.query(Document)
               .filter(Document.user_id == doc.user_id, Document.id != doc.id,
                       Document.checksum_sha256 == doc.checksum_sha256)
               .first())
        if hit:
            dup_reason = f"Same file already uploaded as document #{hit.id}."
    if not dup_reason and doc.invoice_number and doc.vendor_name and doc.total_amount is not None:
        hit = (db.query(Document)
               .filter(Document.user_id == doc.user_id, Document.id != doc.id,
                       Document.invoice_number == doc.invoice_number,
                       Document.vendor_name.ilike(doc.vendor_name),
                       Document.total_amount == doc.total_amount)
               .first())
        if hit:
            dup_reason = f"Same vendor, invoice number and total as document #{hit.id}."
    doc.is_duplicate = dup_reason is not None
    doc.duplicate_reason = dup_reason


def process_document(doc_id: int) -> None:
    """Background OCR + extraction pipeline for one uploaded document."""
    db = SessionLocal()
    try:
        doc = db.query(Document).get(doc_id)
        if not doc:
            return
        doc.status = "processing"
        doc.error_message = None
        db.commit()

        text, source, error = ocr_service.ocr_file(Path(doc.stored_path), doc.id)
        doc.ocr_source = source
        doc.ocr_text = text or None
        if error and not text:
            doc.status = "needs_review"
            doc.error_message = error
            db.commit()
            return

        fields, ext_source, confidence, raw = extraction_service.extract_fields(text)
        doc.vendor_name = fields.get("vendor_name")
        doc.gstin = fields.get("gstin")
        doc.invoice_number = fields.get("invoice_number")
        doc.invoice_date = fields.get("invoice_date")
        doc.due_date = fields.get("due_date")
        doc.subtotal = Decimal(str(fields["subtotal"])) if fields.get("subtotal") is not None else None
        doc.tax_amount = Decimal(str(fields["tax_amount"])) if fields.get("tax_amount") is not None else None
        doc.total_amount = Decimal(str(fields["total_amount"])) if fields.get("total_amount") is not None else None
        doc.currency = (fields.get("currency") or "INR").upper()
        doc.extraction_source = ext_source
        doc.extraction_confidence = confidence
        doc.raw_extraction = json.dumps(raw, default=str)
        _check_duplicate(db, doc)
        doc.status = "needs_review" if (doc.is_duplicate or confidence < 0.6) else "extracted"
        if error:
            doc.error_message = error
        db.commit()
    except Exception as exc:  # pragma: no cover - defensive
        try:
            doc = db.query(Document).get(doc_id)
            if doc:
                doc.status = "failed"
                doc.error_message = f"Processing failed: {exc}"
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()


@router.post("", status_code=201)
async def upload_document(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    kind: str = Form("payable"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only PDF, PNG, JPG/JPEG invoices are supported.")
    if kind not in ("payable", "receivable"):
        raise HTTPException(status_code=400, detail="kind must be payable or receivable.")
    content = await file.read()
    if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"File exceeds {MAX_UPLOAD_MB} MB limit.")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    checksum = hashlib.sha256(content).hexdigest()
    doc = Document(
        user_id=user.id, kind=kind, original_filename=file.filename,
        stored_path="", mime_type=file.content_type or "",
        file_size_bytes=len(content), checksum_sha256=checksum, status="uploaded",
    )
    db.add(doc)
    db.flush()
    dest_dir = UPLOAD_DIR / str(doc.id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"original{suffix}"
    dest.write_bytes(content)
    doc.stored_path = str(dest)
    _check_duplicate(db, doc)
    db.commit()
    db.refresh(doc)

    if doc.is_duplicate and doc.duplicate_reason and "Same file" in doc.duplicate_reason:
        doc.status = "needs_review"
        doc.error_message = "This exact file was already uploaded. Review the earlier document instead of reprocessing."
        db.commit()
        db.refresh(doc)
        return _out(doc)

    background.add_task(process_document, doc.id)
    return _out(doc)


@router.get("", response_model=list[DocumentOut])
def list_documents(user: User = Depends(get_current_user), db: Session = Depends(get_db),
                   status_filter: str | None = None, kind: str | None = None, search: str | None = None):
    q = db.query(Document).filter(Document.user_id == user.id)
    if status_filter:
        q = q.filter(Document.status == status_filter)
    if kind:
        q = q.filter(Document.kind == kind)
    if search:
        q = q.filter(Document.vendor_name.ilike(f"%{search}%") | Document.invoice_number.ilike(f"%{search}%"))
    docs = q.order_by(Document.created_at.desc()).limit(200).all()
    return [_out(d) for d in docs]


@router.get("/{doc_id}", response_model=DocumentDetailOut)
def get_document(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _out(_get_owned(db, user.id, doc_id), detail=True)


@router.get("/{doc_id}/preview")
def preview_document(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _get_owned(db, user.id, doc_id)
    path = Path(doc.stored_path or "")
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored file not found on server.")
    return FileResponse(str(path), filename=doc.original_filename,
                        media_type=doc.mime_type or "application/octet-stream")


@router.patch("/{doc_id}", response_model=DocumentDetailOut)
def update_document(doc_id: int, payload: DocumentUpdate,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _get_owned(db, user.id, doc_id)
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        if field in ("subtotal", "tax_amount", "total_amount") and value is not None:
            value = Decimal(str(value)).quantize(Decimal("0.01"))
        setattr(doc, field, value)
    if doc.extraction_source != "manual":
        doc.extraction_source = "manual"
    _check_duplicate(db, doc)
    db.commit()
    db.refresh(doc)
    return _out(doc, detail=True)


@router.post("/{doc_id}/approve")
def approve_document(doc_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Create the ledger transaction from a reviewed invoice and mark it approved."""
    doc = _get_owned(db, user.id, doc_id)
    if doc.status == "approved" and doc.transaction_id:
        txn = db.query(Transaction).get(doc.transaction_id)
        return {"document": _out(doc), "transaction": txn.id if txn else None, "already_approved": True}
    if doc.total_amount is None:
        raise HTTPException(status_code=400, detail="Total amount is required before approval. Please correct it manually.")
    if doc.is_duplicate:
        raise HTTPException(status_code=400, detail=f"Duplicate invoice blocked: {doc.duplicate_reason}")

    txn_kind = "expense" if doc.kind == "payable" else "income"
    txn_date = doc.invoice_date or (doc.created_at.date() if doc.created_at else None)
    description = f"{'Invoice' if doc.kind=='payable' else 'Sales invoice'} {doc.invoice_number or ''} — {doc.vendor_name or doc.original_filename}".strip()
    dedup = make_dedup_hash(user.id, txn_date, doc.total_amount, doc.vendor_name,
                            doc.invoice_number, description)
    if dedup_exists(db, user.id, dedup):
        raise HTTPException(status_code=400, detail="An identical transaction already exists (duplicate blocked).")

    txn = Transaction(
        user_id=user.id, document_id=doc.id, transaction_date=txn_date,
        description=description, counterparty_name=doc.vendor_name, kind=txn_kind,
        amount=doc.total_amount, tax_amount=doc.tax_amount, currency=doc.currency or "INR",
        reference_number=doc.invoice_number, source="invoice", status="confirmed",
        dedup_hash=dedup,
    )
    db.add(txn)
    db.flush()
    categorization_service.categorize_transaction(db, txn, user.id)
    doc.status = "approved"
    doc.transaction_id = txn.id
    db.commit()
    db.refresh(doc)
    return {"document": _out(doc), "transaction": txn.id, "already_approved": False}


@router.post("/{doc_id}/reprocess", response_model=DocumentDetailOut)
def reprocess_document(doc_id: int, background: BackgroundTasks,
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = _get_owned(db, user.id, doc_id)
    doc.status = "uploaded"
    doc.error_message = None
    db.commit()
    background.add_task(process_document, doc.id)
    db.refresh(doc)
    return _out(doc, detail=True)


@router.delete("/{doc_id}")
def delete_document(
    doc_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    doc = _get_owned(db, user.id, doc_id)

    # Preserve financial transactions; remove only their document link.
    db.query(Transaction).filter(
        Transaction.document_id == doc.id,
        Transaction.user_id == user.id
    ).update(
        {Transaction.document_id: None},
        synchronize_session=False
    )

    # Delete the physical invoice file.
    path = Path(doc.stored_path or "")
    try:
        if path.is_file():
            path.unlink()
    except OSError:
        pass

    # Delete document record.
    db.delete(doc)
    db.commit()

    return {"message": "Document deleted successfully."}