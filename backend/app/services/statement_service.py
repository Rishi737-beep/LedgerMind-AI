"""Bank statement CSV/Excel import with column mapping + dedup, and
reconciliation (matching statement rows to invoices/ledger entries)."""
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd
from sqlalchemy.orm import Session

from app.models import BankImport, Document, Transaction
from app.services.common import dedup_exists, make_dedup_hash

DATE_FORMATS = ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%y", "%d/%m/%y",
                "%d %b %Y", "%d %B %Y", "%Y/%m/%d", "%m/%d/%Y", "%d-%b-%Y")


def _parse_date(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    text = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    ts = pd.to_datetime(text, errors="coerce", dayfirst=True)
    return None if pd.isna(ts) else ts.date()


def _find_column(columns: list[str], candidates: list[str]):
    lowered = {str(c).strip().lower(): c for c in columns}
    for cand in candidates:
        if cand in lowered:
            return lowered[cand]
    for cand in candidates:
        for key, orig in lowered.items():
            if cand in key:
                return orig
    return None


def _read_table(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xls"):
        return pd.read_excel(path)
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _amount(value) -> Decimal | None:
    if value is None:
        return None
    text = str(value).replace(",", "").replace("₹", "").strip()
    if text in ("", "-", "0"):
        return None
    try:
        return Decimal(text)
    except Exception:
        return None


def normalize_statement_rows(path: Path) -> list[dict]:
    """Map arbitrary bank-statement columns to {date, description, kind, amount, reference}."""
    df = _read_table(path)
    if df.empty:
        return []
    cols = list(df.columns)
    date_col = _find_column(cols, ["transaction date", "value date", "date", "txn date"])
    desc_col = _find_column(cols, ["description", "narration", "particulars", "details", "transaction remarks"])
    credit_col = _find_column(cols, ["credit", "deposit", "amount credited", "received"])
    debit_col = _find_column(cols, ["debit", "withdrawal", "amount debited", "paid out"])
    amount_col = _find_column(cols, ["amount", "value"])
    ref_col = _find_column(cols, ["reference", "ref no", "utr", "cheque", "txn id", "transaction id"])
    if not date_col or not (desc_col or amount_col or credit_col or debit_col):
        raise ValueError(
            "Could not recognise statement columns. Expected a date column and either "
            "Amount, or Debit/Credit columns. Found: " + ", ".join(str(c) for c in cols)
        )

    rows = []
    for _, r in df.iterrows():
        txn_date = _parse_date(r.get(date_col))
        if not txn_date:
            continue
        description = str(r.get(desc_col, "")).strip() if desc_col else ""
        reference = str(r.get(ref_col, "")).strip() if ref_col else ""

        kind, amount = None, None
        if credit_col or debit_col:
            credit = _amount(r.get(credit_col)) if credit_col else None
            debit = _amount(r.get(debit_col)) if debit_col else None
            if credit and credit > 0:
                kind, amount = "income", credit
            elif debit and debit > 0:
                kind, amount = "expense", debit
        if amount is None and amount_col:
            raw = _amount(r.get(amount_col))
            if raw is None or raw == 0:
                continue
            if raw < 0:
                kind, amount = "expense", -raw
            else:
                # Signed positive with debit-like wording -> expense heuristic
                low = description.lower()
                if any(w in low for w in ["paid", "purchase", "payment to", "debit", "withdrawn", "spent"]):
                    kind, amount = "expense", raw
                else:
                    kind, amount = "income", raw
        if not amount:
            continue
        rows.append({
            "date": txn_date, "description": description or reference or "Bank statement entry",
            "kind": kind, "amount": amount, "reference": reference or None,
        })
    return rows


def import_statement(db: Session, user_id: int, path: Path, filename: str) -> BankImport:
    rows = normalize_statement_rows(path)
    imp = BankImport(user_id=user_id, original_filename=filename)
    db.add(imp)
    db.flush()
    imported = skipped_dup = 0
    for row in rows:
        dedup = make_dedup_hash(user_id, row["date"], row["amount"], None,
                                row["reference"], row["description"])
        if dedup_exists(db, user_id, dedup):
            skipped_dup += 1
            continue
        db.add(Transaction(
            user_id=user_id, bank_import_id=imp.id, transaction_date=row["date"],
            description=row["description"], kind=row["kind"], amount=row["amount"],
            reference_number=row["reference"], source="bank_statement",
            status="needs_review", dedup_hash=dedup,
        ))
        db.flush()  # make the row visible to dedup_exists within this import
        imported += 1
    imp.rows_imported = imported
    imp.rows_skipped_duplicates = skipped_dup
    imp.rows_skipped_invalid = 0
    db.commit()
    db.refresh(imp)
    return imp


def reconciliation(db: Session, user_id: int) -> dict:
    """Match bank-statement transactions to ledger entries / invoices by amount + date proximity."""
    statements = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id, Transaction.source == "bank_statement")
        .order_by(Transaction.transaction_date.desc())
        .all()
    )
    ledger = (
        db.query(Transaction)
        .filter(Transaction.user_id == user_id, Transaction.source != "bank_statement")
        .order_by(Transaction.transaction_date.desc())
        .all()
    )
    invoices = (
        db.query(Document)
        .filter(Document.user_id == user_id, Document.status == "approved")
        .order_by(Document.invoice_date.desc())
        .all()
    )
    used_ledger_ids = {t.matched_transaction_id for t in statements if t.matched_transaction_id}

    matched, unmatched, suggestions = [], [], {}
    for st in statements:
        entry = None
        if st.matched_transaction_id:
            entry = next((t for t in ledger if t.id == st.matched_transaction_id), None)
        if entry:
            matched.append(_pair(st, entry))
            continue
        # Suggestion: same amount, opposite-or-same kind, date within 7 days
        best = None
        for cand in ledger:
            if cand.id in used_ledger_ids:
                continue
            if cand.kind != st.kind:
                continue
            if Decimal(str(cand.amount)) != Decimal(str(st.amount)):
                continue
            if cand.document_id and any(inv.id == cand.document_id and inv.paid_status == "paid" for inv in invoices):
                continue
            delta = abs((cand.transaction_date - st.transaction_date).days)
            if delta <= 7 and (best is None or delta < best[0]):
                best = (delta, cand)
        if best:
            suggestions[st.id] = _tx_dict(best[1])
        unmatched.append(_tx_dict(st))

    outstanding_invoices = [
        {"id": d.id, "vendor_name": d.vendor_name, "invoice_number": d.invoice_number,
         "total_amount": float(d.total_amount or 0), "due_date": str(d.due_date) if d.due_date else None,
         "kind": d.kind, "paid_status": d.paid_status}
        for d in invoices if d.paid_status == "unpaid"
    ]
    return {
        "matched": matched,
        "unmatched_statement_transactions": unmatched,
        "suggested_matches": {str(k): v for k, v in suggestions.items()},
        "outstanding_invoices": outstanding_invoices,
        "summary": {
            "statement_transactions": len(statements),
            "matched_count": len(matched),
            "unmatched_count": len(unmatched),
            "suggestion_count": len(suggestions),
            "outstanding_invoice_count": len(outstanding_invoices),
        },
    }


def _tx_dict(t: Transaction) -> dict:
    return {
        "id": t.id, "transaction_date": str(t.transaction_date), "description": t.description,
        "counterparty_name": t.counterparty_name, "kind": t.kind, "amount": float(t.amount),
        "category_id": t.category_id, "source": t.source, "document_id": t.document_id,
        "reference_number": t.reference_number,
    }


def _pair(st: Transaction, entry: Transaction) -> dict:
    return {"statement_transaction": _tx_dict(st), "ledger_transaction": _tx_dict(entry)}
