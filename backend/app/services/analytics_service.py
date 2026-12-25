"""Financial aggregations. Every number shown in the UI is computed here
from PostgreSQL rows with Pandas — never hardcoded."""
from datetime import date

import pandas as pd
from sqlalchemy.orm import Session

from app.models import Category, Document, Transaction
from app.services.anomaly_service import detect_anomalies


def _frame(db: Session, user_id: int) -> pd.DataFrame:
    rows = (
        db.query(
            Transaction.id, Transaction.transaction_date, Transaction.description,
            Transaction.counterparty_name, Transaction.kind, Transaction.amount,
            Transaction.tax_amount, Transaction.source, Transaction.status,
            Category.name.label("category_name"),
        )
        .outerjoin(Category, Transaction.category_id == Category.id)
        .filter(Transaction.user_id == user_id)
        .order_by(Transaction.transaction_date.asc())
        .all()
    )
    cols = ["id", "transaction_date", "description", "counterparty_name", "kind",
            "amount", "tax_amount", "source", "status", "category_name"]
    if not rows:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(rows, columns=cols)
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0.0)
    for _col in ("description", "counterparty_name", "category_name", "source", "status"):
        df[_col] = df[_col].where(pd.notna(df[_col]), None)
    df["transaction_date"] = pd.to_datetime(df["transaction_date"])
    df["month"] = df["transaction_date"].dt.to_period("M").astype(str)
    return df


def _money(x) -> float:
    try:
        value = float(x)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if value != value else round(value, 2)


def dashboard(db: Session, user_id: int, months: int = 6) -> dict:
    df = _frame(db, user_id)
    today = pd.Timestamp(date.today())
    this_month = today.strftime("%Y-%m")
    _idx = today.year * 12 + (today.month - 1) - 1
    _ly, _lm = divmod(_idx, 12)
    last_month = f"{_ly:04d}-{_lm + 1:02d}"

    if df.empty:
        return {
            "total_revenue": 0.0, "total_expenses": 0.0, "net_profit": 0.0,
            "revenue_this_month": 0.0, "expenses_this_month": 0.0,
            "revenue_last_month": 0.0, "expenses_last_month": 0.0,
            "transaction_count": 0, "outstanding_payable": 0.0,
            "outstanding_receivable": 0.0, "overdue_count": 0,
            "cashflow": [], "expense_breakdown": [], "revenue_trend": [],
            "anomalies": [], "recent_transactions": [],
        }

    income = df[df["kind"] == "income"]
    expenses = df[df["kind"] == "expense"]

    # --- monthly series (last N months, zero-filled) ---
    all_months = pd.period_range(end=today.to_period("M"), periods=months, freq="M").astype(str).tolist()
    def monthly(sub: pd.DataFrame):
        g = sub.groupby("month")["amount"].sum()
        return {m: _money(g.get(m, 0.0)) for m in all_months}

    rev_m = monthly(income)
    exp_m = monthly(expenses)
    cashflow = [
        {"month": m, "revenue": rev_m[m], "expenses": exp_m[m],
         "net": _money(rev_m[m] - exp_m[m])}
        for m in all_months
    ]

    def breakdown(sub: pd.DataFrame):
        if sub.empty:
            return []
        g = sub.groupby(sub["category_name"].fillna("Uncategorized"))["amount"].sum().sort_values(ascending=False)
        total = float(g.sum()) or 1.0
        return [
            {"category": str(name), "amount": _money(val), "percentage": round(float(val) / total * 100, 1)}
            for name, val in g.items()
        ]

    # --- outstanding from documents ---
    docs = (
        db.query(Document)
        .filter(Document.user_id == user_id, Document.status == "approved",
                Document.paid_status == "unpaid")
        .all()
    )
    out_payable = sum(float(d.total_amount or 0) for d in docs if d.kind == "payable")
    out_receivable = sum(float(d.total_amount or 0) for d in docs if d.kind == "receivable")
    overdue = sum(1 for d in docs if d.due_date and d.due_date < date.today())

    recent = (
        db.query(Transaction, Category.name.label("category_name"))
        .outerjoin(Category, Transaction.category_id == Category.id)
        .filter(Transaction.user_id == user_id)
        .order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
        .limit(8)
        .all()
    )
    recent_list = [{
        "id": t.id, "transaction_date": str(t.transaction_date), "description": t.description,
        "counterparty_name": t.counterparty_name, "kind": t.kind, "amount": float(t.amount),
        "category_name": cat_name, "source": t.source, "status": t.status,
    } for t, cat_name in recent]

    return {
        "total_revenue": _money(income["amount"].sum()),
        "total_expenses": _money(expenses["amount"].sum()),
        "net_profit": _money(income["amount"].sum() - expenses["amount"].sum()),
        "revenue_this_month": _money(income[income["month"] == this_month]["amount"].sum()),
        "expenses_this_month": _money(expenses[expenses["month"] == this_month]["amount"].sum()),
        "revenue_last_month": _money(income[income["month"] == last_month]["amount"].sum()),
        "expenses_last_month": _money(expenses[expenses["month"] == last_month]["amount"].sum()),
        "transaction_count": int(len(df)),
        "outstanding_payable": _money(out_payable),
        "outstanding_receivable": _money(out_receivable),
        "overdue_count": overdue,
        "cashflow": cashflow,
        "expense_breakdown": breakdown(expenses),
        "revenue_trend": [{"month": m, "revenue": rev_m[m]} for m in all_months],
        "anomalies": detect_anomalies(db, user_id)[:5],
        "recent_transactions": recent_list,
    }


def _clean(v):
    """Pandas may surface missing strings as NaN — normalise to None for JSON."""
    if v is None:
        return None
    try:
        if v != v:  # NaN / NaT
            return None
    except Exception:
        pass
    return v


def _report_txn(r: dict) -> dict:
    return {
        "id": int(r["id"]), "transaction_date": str(pd.Timestamp(r["transaction_date"]).date()),
        "description": _clean(r["description"]), "counterparty_name": _clean(r["counterparty_name"]),
        "kind": _clean(r["kind"]), "amount": _money(r["amount"]),
        "category_name": _clean(r["category_name"]), "source": _clean(r["source"]),
    }


def monthly_report(db: Session, user_id: int, month: str) -> dict:
    df = _frame(db, user_id)
    if df.empty:
        return {"month": month, "revenue": 0.0, "expenses": 0.0, "net": 0.0,
                "expense_by_category": [], "revenue_by_category": [], "transactions": []}
    sub = df[df["month"] == month]
    income = sub[sub["kind"] == "income"]
    expenses = sub[sub["kind"] == "expense"]

    def by_cat(s: pd.DataFrame):
        if s.empty:
            return []
        g = s.groupby(s["category_name"].fillna("Uncategorized"))["amount"].sum().sort_values(ascending=False)
        return [{"category": str(k), "amount": _money(v)} for k, v in g.items()]

    return {
        "month": month,
        "revenue": _money(income["amount"].sum()),
        "expenses": _money(expenses["amount"].sum()),
        "net": _money(income["amount"].sum() - expenses["amount"].sum()),
        "expense_by_category": by_cat(expenses),
        "revenue_by_category": by_cat(income),
        "top_counterparties": top_counterparties(db, user_id, month=month, limit=5),
        "transactions": [_report_txn(r) for r in sub.to_dict("records")],
    }


def top_counterparties(db: Session, user_id: int, kind: str = "expense",
                       month: str | None = None, limit: int = 10) -> list[dict]:
    df = _frame(db, user_id)
    if df.empty:
        return []
    sub = df[df["kind"] == kind]
    if month:
        sub = sub[sub["month"] == month]
    sub = sub[sub["counterparty_name"].notna() & (sub["counterparty_name"] != "")]
    if sub.empty:
        return []
    g = sub.groupby("counterparty_name")["amount"].agg(["sum", "count"]).sort_values("sum", ascending=False)
    return [
        {"counterparty_name": str(name), "total": _money(row["sum"]), "count": int(row["count"])}
        for name, row in g.head(limit).iterrows()
    ]


def month_bounds(month: str):
    start = pd.Timestamp(f"{month}-01").date()
    end = (pd.Timestamp(f"{month}-01") + pd.offsets.MonthEnd(0)).date()
    return start, end
