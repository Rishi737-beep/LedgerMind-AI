import io
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import Category, Transaction, User
from app.services.analytics_service import dashboard, monthly_report

router = APIRouter(tags=["Reports"])


def _validate_month(month: str) -> str:
    try:
        datetime.strptime(month, "%Y-%m")
    except ValueError:
        raise HTTPException(status_code=400, detail="month must be YYYY-MM, e.g. 2026-07.")
    return month


@router.get("/dashboard")
def get_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db),
                  months: int = Query(6, ge=1, le=24)):
    return dashboard(db, user.id, months=months)


@router.get("/reports/monthly")
def get_monthly_report(month: str = Query(...), user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    return monthly_report(db, user.id, _validate_month(month))


def _transactions_rows(db: Session, user_id: int):
    rows = (db.query(Transaction, Category.name.label("category_name"))
            .outerjoin(Category, Transaction.category_id == Category.id)
            .filter(Transaction.user_id == user_id)
            .order_by(Transaction.transaction_date.asc()).all())
    return [{
        "Date": str(t.transaction_date), "Description": t.description,
        "Counterparty": t.counterparty_name or "", "Type": t.kind,
        "Amount": float(t.amount), "Tax": float(t.tax_amount) if t.tax_amount is not None else "",
        "Category": cat or "Uncategorized", "Source": t.source,
        "Status": t.status, "Reference": t.reference_number or "",
    } for t, cat in rows]


@router.get("/reports/export/transactions.csv")
def export_csv(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    import pandas as pd
    df = pd.DataFrame(_transactions_rows(db, user.id))
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    buf.seek(0)
    return StreamingResponse(io.BytesIO(buf.getvalue().encode()), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=ledgermind-transactions.csv"})


@router.get("/reports/export/transactions.xlsx")
def export_xlsx(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    import pandas as pd
    df = pd.DataFrame(_transactions_rows(db, user.id))
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Transactions")
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": "attachment; filename=ledgermind-transactions.xlsx"})


@router.get("/reports/export/monthly.pdf")
def export_monthly_pdf(month: str = Query(...), user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    _validate_month(month)
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import SimpleDocTemplate, Spacer, Table, TableStyle
        from reportlab.lib.units import mm
    except Exception:
        raise HTTPException(status_code=503,
                            detail="PDF report engine (reportlab) is not installed. Run pip install -r requirements.txt.")

    report = monthly_report(db, user.id, month)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=15 * mm, bottomMargin=15 * mm)
    story = []
    from reportlab.platypus import Paragraph
    from reportlab.lib.styles import getSampleStyleSheet
    styles = getSampleStyleSheet()
    story.append(Paragraph(f"LedgerMind AI — Monthly Financial Report ({month})", styles["Title"]))
    story.append(Spacer(1, 6 * mm))
    summary = [
        ["Revenue", f"Rs. {report['revenue']:,.2f}"],
        ["Expenses", f"Rs. {report['expenses']:,.2f}"],
        ["Net", f"Rs. {report['net']:,.2f}"],
    ]
    t = Table(summary, colWidths=[40 * mm, 60 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EEF6F1")),
                           ("BOX", (0, 0), (-1, -1), 0.5, colors.grey),
                           ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.grey),
                           ("FONTSIZE", (0, 0), (-1, -1), 11)]))
    story.append(t)
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph("Expense by category", styles["Heading2"]))
    rows = [["Category", "Amount (Rs.)"]] + [[c["category"], f"{c['amount']:,.2f}"] for c in report["expense_by_category"]]
    t2 = Table(rows, colWidths=[110 * mm, 50 * mm])
    t2.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B1F3A")),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                            ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.grey),
                            ("BOX", (0, 0), (-1, -1), 0.5, colors.grey),
                            ("FONTSIZE", (0, 0), (-1, -1), 10)]))
    story.append(t2)
    doc.build(story)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f"attachment; filename=ledgermind-report-{month}.pdf"})
