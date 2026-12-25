"""End-to-end API tests against a temp SQLite DB (same SQLAlchemy schema as PostgreSQL).

PaddleOCR/Gemini are intentionally absent here: the digital-PDF text path and
rule-based extraction are what these tests exercise. Gemini/Paddle are optional
integrations guarded in code and reported by /system/info.
"""
import io
import time
from datetime import date, timedelta

import fitz  # PyMuPDF


def _invoice_pdf_bytes() -> bytes:
    pdf = fitz.open()
    page = pdf.new_page()
    lines = [
        "Sharma Traders",
        "GSTIN: 27AAKCS1234F1Z5",
        "",
        "Invoice No: INV-TEST-001",
        "Invoice Date: 05-12-2026",
        "Due Date: 20-12-2026",
        "",
        "Subtotal: Rs. 10,000.00",
        "Tax Amount: Rs. 1,800.00",
        "Grand Total: Rs. 11,800.00",
    ]
    y = 60
    for line in lines:
        page.insert_text((50, y), line, fontsize=11)
        y += 22
    return pdf.tobytes()


def test_health(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["database_connected"] is True


def test_unauthorized(client):
    assert client.get("/api/v1/dashboard").status_code == 401


def test_register_login_me(client, auth_headers):
    r = client.get("/api/v1/auth/me", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["email"] == "test@ledgermind.local"
    r = client.post("/api/v1/auth/login", json={"email": "test@ledgermind.local", "password": "wrong"})
    assert r.status_code == 401


def test_categories_seeded_and_crud(client, auth_headers):
    cats = client.get("/api/v1/categories", headers=auth_headers).json()
    names = {c["name"] for c in cats}
    assert "Software & SaaS" in names and "Sales Revenue" in names

    r = client.post("/api/v1/categories", headers=auth_headers,
                    json={"name": "Freelance Income", "kind": "income"})
    assert r.status_code == 201, r.text
    cat_id = r.json()["id"]
    r = client.delete(f"/api/v1/categories/{cat_id}", headers=auth_headers)
    assert r.status_code == 200


def test_transaction_crud_and_auto_categorize(client, auth_headers):
    today = date.today().isoformat()
    r = client.post("/api/v1/transactions", headers=auth_headers, json={
        "transaction_date": today, "description": "AWS cloud hosting charges",
        "counterparty_name": "Amazon Web Services", "kind": "expense", "amount": 7820,
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["category_name"] == "Software & SaaS", body
    txn_id = body["id"]

    r = client.patch(f"/api/v1/transactions/{txn_id}", headers=auth_headers, json={"amount": 8000})
    assert r.status_code == 200 and r.json()["amount"] == 8000.0

    r = client.post(f"/api/v1/transactions/{txn_id}/confirm", headers=auth_headers)
    assert r.json()["status"] == "confirmed"

    r = client.delete(f"/api/v1/transactions/{txn_id}", headers=auth_headers)
    assert r.status_code == 200


def test_invoice_upload_extract_approve_and_duplicate(client, auth_headers):
    pdf_bytes = _invoice_pdf_bytes()
    r = client.post("/api/v1/documents", headers=auth_headers,
                    files={"file": ("invoice.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
                    data={"kind": "payable"})
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]

    # Background processing runs in TestClient; poll briefly for completion.
    doc = None
    for _ in range(50):
        doc = client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers).json()
        if doc["status"] in ("extracted", "needs_review", "failed"):
            break
        time.sleep(0.1)
    assert doc["status"] in ("extracted", "needs_review"), doc
    assert doc["vendor_name"] == "Sharma Traders", doc
    assert doc["gstin"] == "27AAKCS1234F1Z5", doc
    assert doc["invoice_number"] == "INV-TEST-001", doc
    assert doc["total_amount"] == 11800.0, doc
    assert doc["tax_amount"] == 1800.0, doc
    assert doc["ocr_source"] == "pdf_text", doc
    assert doc["extraction_source"] in ("rule_based", "gemini"), doc
    assert doc["ocr_text"] and "Sharma Traders" in doc["ocr_text"]

    # Duplicate upload of identical bytes is detected.
    r2 = client.post("/api/v1/documents", headers=auth_headers,
                     files={"file": ("invoice-again.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
                     data={"kind": "payable"})
    assert r2.status_code == 201, r2.text
    assert r2.json()["is_duplicate"] is True

    # Approve the original -> creates a confirmed expense transaction.
    r3 = client.post(f"/api/v1/documents/{doc_id}/approve", headers=auth_headers)
    assert r3.status_code == 200, r3.text
    assert r3.json()["document"]["status"] == "approved"
    txn_id = r3.json()["transaction"]
    assert txn_id
    # Second approval is idempotent, not a duplicate transaction.
    r4 = client.post(f"/api/v1/documents/{doc_id}/approve", headers=auth_headers)
    assert r4.status_code == 200 and r4.json()["already_approved"] is True

    txn = client.get(f"/api/v1/transactions/{txn_id}", headers=auth_headers).json()
    assert txn["amount"] == 11800.0 and txn["kind"] == "expense" and txn["source"] == "invoice"


def test_bank_statement_import_dedup_and_reconciliation(client, auth_headers):
    today = date.today()
    d1 = today.replace(day=3).strftime("%d-%m-%Y")
    d2 = today.replace(day=5).strftime("%d-%m-%Y")
    csv_content = (
        "Transaction Date,Narration,Debit,Credit,Reference\n"
        f"{d1},AWS cloud hosting,7820,,AWS-TEST-1\n"
        f"{d2},Client payment Acme,,150000,NEFT-TEST-1\n"
        f"{d1},AWS cloud hosting,7820,,AWS-TEST-1\n"  # duplicate row
    )
    files = {"file": ("statement.csv", io.BytesIO(csv_content.encode()), "text/csv")}
    r = client.post("/api/v1/imports/bank-statement", headers=auth_headers, files=files)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["rows_imported"] == 2, body
    assert body["rows_skipped_duplicates"] == 1, body

    r = client.get("/api/v1/statements/reconciliation", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["summary"]["statement_transactions"] >= 2

    # Re-import same file: everything dedupes.
    files = {"file": ("statement.csv", io.BytesIO(csv_content.encode()), "text/csv")}
    r = client.post("/api/v1/imports/bank-statement", headers=auth_headers, files=files)
    assert r.json()["rows_imported"] == 0
    assert r.json()["rows_skipped_duplicates"] == 3


def test_dashboard_assistant_and_exports(client, auth_headers):
    today = date.today()
    client.post("/api/v1/transactions", headers=auth_headers, json={
        "transaction_date": today.isoformat(), "description": "Client payment received",
        "counterparty_name": "Acme Retail Pvt Ltd", "kind": "income", "amount": 50000,
        "category_name": None,
    })
    # Force income category via suggestable description
    r = client.get("/api/v1/dashboard", headers=auth_headers)
    assert r.status_code == 200, r.text
    dash = r.json()
    assert dash["total_revenue"] >= 50000
    assert len(dash["cashflow"]) == 6

    r = client.post("/api/v1/assistant/chat", headers=auth_headers,
                    json={"message": "What are my expenses this month?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["intent"] == "expenses"
    assert "this_month" in body["data"]

    r = client.post("/api/v1/assistant/chat", headers=auth_headers,
                    json={"message": "Which supplier received the highest payments?"})
    assert r.json()["intent"] in ("top_counterparties", "expenses", "overview")

    r = client.post("/api/v1/assistant/chat", headers=auth_headers,
                    json={"message": "Why did my expenses increase?"})
    body = r.json()
    assert body["intent"] == "explain_expense_increase", body
    assert body["data"]["this_month_total"] > 0, body

    r = client.get("/api/v1/reports/monthly", headers=auth_headers,
                   params={"month": today.strftime("%Y-%m")})
    assert r.status_code == 200 and r.json()["month"] == today.strftime("%Y-%m")

    r = client.get("/api/v1/reports/export/transactions.csv", headers=auth_headers)
    assert r.status_code == 200 and "Date,Description" in r.text

    r = client.get("/api/v1/system/info", headers=auth_headers)
    assert r.status_code == 200 and r.json()["database_connected"] is True


def test_anomaly_detection(client, auth_headers):
    today = date.today()
    cats = {c["name"]: c["id"] for c in client.get("/api/v1/categories", headers=auth_headers).json()}
    equip_id = cats.get("Equipment")
    for i, amt in enumerate([2000, 2500, 3000, 2200, 2800, 2400]):
        client.post("/api/v1/transactions", headers=auth_headers, json={
            "transaction_date": (today - timedelta(days=i + 1)).isoformat(),
            "description": f"Equipment purchase {i}", "counterparty_name": "Croma",
            "kind": "expense", "amount": amt, "category_id": equip_id,
        })
    client.post("/api/v1/transactions", headers=auth_headers, json={
        "transaction_date": today.isoformat(), "description": "Workstation laptop",
        "counterparty_name": "Apple India", "kind": "expense", "amount": 250000,
        "category_id": equip_id,
    })
    r = client.get("/api/v1/dashboard", headers=auth_headers)
    anomalies = r.json()["anomalies"]
    assert any(a["amount"] == 250000 for a in anomalies), anomalies
