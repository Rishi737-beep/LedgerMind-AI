"""Seed a demo user with realistic sample financial data (clearly demo data).

Demo login: demo@ledgermind.ai / demo12345
Idempotent: if the demo user exists it exits unless --reset is passed
(--reset deletes the demo user and all of their data first).
Run from backend/:  python scripts/seed_data.py [--reset]
"""
import random
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal, init_db  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models import Category, Document, Transaction, User  # noqa: E402
from app.services.common import ensure_system_categories, find_category, make_dedup_hash  # noqa: E402
from app.core.config import UPLOAD_DIR  # noqa: E402

DEMO_EMAIL = "demo@ledgermind.ai"
DEMO_PASSWORD = "demo12345"


def _d(months_ago: int, day: int) -> date:
    today = date.today()
    month_index = today.year * 12 + (today.month - 1) - months_ago
    year, month = divmod(month_index, 12)
    return date(year, month + 1, min(day, 28))


def _make_sample_pdf(doc_id: int, title: str, lines: list[str]) -> Path:
    import fitz
    out_dir = UPLOAD_DIR / str(doc_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "original.pdf"
    pdf = fitz.open()
    page = pdf.new_page()
    y = 60
    for i, line in enumerate(lines):
        page.insert_text((50, y), line, fontsize=13 if i == 0 else 11)
        y += 22
    pdf.save(str(path))
    pdf.close()
    return path


def seed(reset: bool = False):
    init_db()
    db = SessionLocal()
    try:
        ensure_system_categories(db)
        existing = db.query(User).filter(User.email == DEMO_EMAIL).first()
        if existing:
            if not reset:
                print(f"Demo user already exists ({DEMO_EMAIL}). Use --reset to reseed.")
                return
            db.delete(existing)
            db.commit()
            print("Previous demo data deleted.")

        user = User(name="Demo Admin", email=DEMO_EMAIL, password_hash=hash_password(DEMO_PASSWORD))
        db.add(user)
        db.commit()
        db.refresh(user)
        rng = random.Random(42)

        def cat(name, kind):
            c = find_category(db, user.id, name, kind)
            assert c, f"missing category {name}"
            return c

        def add_txn(txn_date, description, counterparty, kind, amount, category_name,
                    source="seed", status="confirmed", reference=None, tax=None, doc_id=None):
            dedup = make_dedup_hash(user.id, txn_date, Decimal(str(amount)), counterparty, reference, description)
            txn = Transaction(
                user_id=user.id, document_id=doc_id, transaction_date=txn_date,
                description=description, counterparty_name=counterparty, kind=kind,
                amount=Decimal(str(amount)), category_id=cat(category_name, kind).id,
                reference_number=reference, source=source, status=status, dedup_hash=dedup,
                tax_amount=Decimal(str(tax)) if tax else None,
                payment_method="Bank Transfer",
            )
            db.add(txn)
            return txn

        # ---- 6 months of trading history ----
        clients = ["Acme Retail Pvt Ltd", "Northwind Traders", "BluePeak Consulting"]
        for m in range(5, -1, -1):
            # Income: 2 client payments per month
            for client in rng.sample(clients, 2):
                amt = rng.choice([150000, 185000, 240000, 320000, 420000]) + rng.randint(-5000, 5000)
                d = _d(m, rng.randint(3, 24))
                add_txn(d, f"Client payment — {client}", client, "income", amt, "Sales Revenue",
                        reference=f"NEFT-{d.strftime('%y%m%d')}-{rng.randint(1000,9999)}")
            if m == 3:
                add_txn(_d(m, 26), "Bank interest credit", "HDFC Bank", "income", 1240, "Interest Income")
            # Fixed expenses
            add_txn(_d(m, 1), "Office rent — Hinjewadi office", "Shree Estates", "expense", 45000, "Office Rent", reference="RENT")
            add_txn(_d(m, 5), "AWS cloud hosting", "Amazon Web Services", "expense", rng.randint(6800, 8400), "Software & SaaS", reference="AWS")
            add_txn(_d(m, 7), "Zoho CRM subscription", "Zoho Corporation", "expense", 4999, "Software & SaaS")
            add_txn(_d(m, 9), "Google Ads campaign", "Google India", "expense", rng.randint(12000, 21000), "Marketing & Ads")
            add_txn(_d(m, 12), "Electricity & broadband", "MSEDCL / JioFiber", "expense", rng.randint(3200, 5100), "Utilities & Bills")
            add_txn(_d(m, 15), "Staff salaries payout", "Payroll", "expense", 185000, "Salaries & Wages")
            # Variable expenses
            add_txn(_d(m, rng.randint(14, 26)), "Uber business travel", "Uber India", "expense", rng.randint(600, 2400), "Travel & Transport")
            add_txn(_d(m, rng.randint(16, 27)), "Team lunch & snacks", "Cafe Peter", "expense", rng.randint(900, 2800), "Food & Dining")
            add_txn(_d(m, rng.randint(18, 28)), "Stationery & printing", "PixelPrint Studio", "expense", rng.randint(700, 1900), "Office Supplies")
            add_txn(_d(m, rng.randint(10, 22)), "CA & compliance fees", "R. Sharma & Associates", "expense", rng.randint(8000, 15000), "Professional Services")
            # Small equipment purchases (baseline for anomaly detection)
            add_txn(_d(m, rng.randint(8, 20)), "Peripherals purchase", "Croma", "expense", rng.randint(1500, 4200), "Equipment")

        # A clear one-off unusual expense this month (laptop) — anomaly demo
        add_txn(_d(0, 6), "MacBook Pro 14 — design workstation", "Apple India", "expense", 185000, "Equipment",
                reference="APPLE-2026-77")
        # One unusual software spike this month
        add_txn(_d(0, 11), "AWS EC2 burst usage — migration", "Amazon Web Services", "expense", 46300, "Software & SaaS")

        db.commit()

        # ---- Sample invoice documents (generated PDFs in data/uploads) ----
        today = date.today()
        docs_data = [
            dict(kind="payable", vendor="Zoho Corporation", gstin="33AAECZ1234F1Z5",
                 invoice_number="INV-2026-008", invoice_date=_d(0, 4), due_date=_d(0, 19),
                 subtotal=10000, tax=1800, total=11800, status="approved", paid_status="paid",
                 txn_kind="expense", cat="Software & SaaS", source_txn_description="Zoho invoice INV-2026-008"),
            dict(kind="receivable", vendor="Acme Retail Pvt Ltd", gstin="27AABCA1234F1Z6",
                 invoice_number="AR-1042", invoice_date=_d(0, 2), due_date=today + timedelta(days=10),
                 subtotal=250000, tax=0, total=250000, status="approved", paid_status="unpaid",
                 txn_kind="income", cat="Sales Revenue", source_txn_description="Sales invoice AR-1042 — Acme Retail Pvt Ltd"),
            dict(kind="payable", vendor="Shree Traders", gstin="27AAECS5678G1Z8",
                 invoice_number="ST-3310", invoice_date=_d(1, 18), due_date=today - timedelta(days=12),
                 subtotal=39000, tax=7020, total=46020, status="approved", paid_status="unpaid",
                 txn_kind="expense", cat="Office Supplies", source_txn_description="Invoice ST-3310 — Shree Traders"),
        ]
        for dd in docs_data:
            doc = Document(
                user_id=user.id, kind=dd["kind"], original_filename=f"{dd['invoice_number']}.pdf",
                stored_path="", mime_type="application/pdf", status=dd["status"],
                paid_status=dd["paid_status"], vendor_name=dd["vendor"], gstin=dd["gstin"],
                invoice_number=dd["invoice_number"], invoice_date=dd["invoice_date"],
                due_date=dd["due_date"], subtotal=Decimal(str(dd["subtotal"])),
                tax_amount=Decimal(str(dd["tax"])), total_amount=Decimal(str(dd["total"])),
                currency="INR", ocr_source="pdf_text", extraction_source="rule_based",
                extraction_confidence=1.0,
                ocr_text=(
                    f"{dd['vendor']}\nGSTIN: {dd['gstin']}\nInvoice No: {dd['invoice_number']}\n"
                    f"Invoice Date: {dd['invoice_date'].strftime('%d-%m-%Y')}\n"
                    f"Subtotal: {dd['subtotal']}\nTax: {dd['tax']}\nTotal: {dd['total']}"
                ),
            )
            db.add(doc)
            db.flush()
            path = _make_sample_pdf(doc.id, dd["vendor"], [
                dd["vendor"], f"GSTIN: {dd['gstin']}", "",
                f"Invoice No: {dd['invoice_number']}",
                f"Invoice Date: {dd['invoice_date'].strftime('%d-%m-%Y')}",
                f"Due Date: {dd['due_date'].strftime('%d-%m-%Y')}", "",
                f"Subtotal: Rs. {dd['subtotal']:,.2f}",
                f"Tax Amount: Rs. {dd['tax']:,.2f}",
                f"Grand Total: Rs. {dd['total']:,.2f}",
            ])
            doc.stored_path = str(path)
            txn = add_txn(dd["invoice_date"], dd["source_txn_description"], dd["vendor"],
                          dd["txn_kind"], dd["total"], dd["cat"], source="invoice",
                          reference=dd["invoice_number"], tax=dd["tax"], doc_id=doc.id)
            db.flush()
            doc.transaction_id = txn.id
            db.commit()

        # One invoice awaiting review (manual correction demo)
        doc = Document(
            user_id=user.id, kind="payable", original_filename="pixelprint-bill.pdf", stored_path="",
            mime_type="application/pdf", status="needs_review", paid_status="unpaid",
            vendor_name="PixelPrint Studio", gstin="27AAKCP9999M1Z3", invoice_number="PP-7781",
            invoice_date=_d(0, 9), due_date=_d(0, 24), subtotal=Decimal("4200"),
            tax_amount=Decimal("756"), total_amount=Decimal("4956"), currency="INR",
            ocr_source="pdf_text", extraction_source="rule_based", extraction_confidence=0.8,
            ocr_text="PixelPrint Studio\nGSTIN: 27AAKCP9999M1Z3\nInvoice No: PP-7781\nInvoice Date: 09-07-2026\nTotal: 4956",
        )
        db.add(doc)
        db.flush()
        doc.stored_path = str(_make_sample_pdf(doc.id, "PixelPrint", [
            "PixelPrint Studio", "GSTIN: 27AAKCP9999M1Z3", "",
            "Invoice No: PP-7781", "Invoice Date: 09-07-2026", "",
            "Subtotal: Rs. 4,200.00", "Tax Amount: Rs. 756.00", "Grand Total: Rs. 4,956.00",
        ]))
        db.commit()

        count = db.query(Transaction).filter(Transaction.user_id == user.id).count()
        print(f"Seeded demo user {DEMO_EMAIL} with {count} transactions and 4 sample invoices.")
        print("Login: demo@ledgermind.ai / demo12345")
    finally:
        db.close()


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
