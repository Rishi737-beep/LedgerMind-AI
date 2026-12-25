"""Unusual-expense detection using real statistics (Pandas/NumPy).

Rules are always applied. Statistical checks only fire when there is enough
history (category n>=4 for z-score); otherwise nothing is invented.
"""
import math

import pandas as pd
from sqlalchemy.orm import Session

from app.models import Category, Transaction


def _tx_frame(db: Session, user_id: int) -> pd.DataFrame:
    rows = (
        db.query(
            Transaction.id, Transaction.transaction_date, Transaction.description,
            Transaction.counterparty_name, Transaction.kind, Transaction.amount,
            Category.name.label("category_name"),
        )
        .outerjoin(Category, Transaction.category_id == Category.id)
        .filter(Transaction.user_id == user_id)
        .all()
    )
    if not rows:
        return pd.DataFrame(columns=["id", "transaction_date", "description", "counterparty_name",
                                     "kind", "amount", "category_name"])
    df = pd.DataFrame(rows, columns=["id", "transaction_date", "description",
                                     "counterparty_name", "kind", "amount", "category_name"])
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    for _col in ("description", "counterparty_name", "category_name"):
        df[_col] = df[_col].where(pd.notna(df[_col]), None)
    return df


def detect_anomalies(db: Session, user_id: int) -> list[dict]:
    df = _tx_frame(db, user_id)
    anomalies: list[dict] = []
    if df.empty:
        return anomalies

    expenses = df[df["kind"] == "expense"].copy()
    if expenses.empty:
        return anomalies

    amounts = expenses["amount"].dropna()
    global_median = float(amounts.median()) if len(amounts) else 0.0
    global_q3 = float(amounts.quantile(0.75)) if len(amounts) >= 4 else 0.0
    global_iqr = float(amounts.quantile(0.75) - amounts.quantile(0.25)) if len(amounts) >= 4 else 0.0

    # Per-category z-score (needs >=4 expenses in the category)
    stats = {}
    for cat, group in expenses.groupby(expenses["category_name"].fillna("Uncategorized")):
        vals = group["amount"].dropna()
        if len(vals) >= 4 and float(vals.std()) > 0:
            stats[cat] = (float(vals.mean()), float(vals.std()), len(vals))

    # Recurring fixed costs: same category + same amount 3+ times (rent, salaries...).
    recurring = set()
    if not expenses.empty:
        counts = (
            expenses.groupby([expenses["category_name"].fillna("Uncategorized"), "amount"])
            .size()
        )
        for (cat_name, amt), n in counts.items():
            if n >= 3:
                recurring.add((cat_name, float(amt)))

    for _, row in expenses.iterrows():
        reasons = []
        severity = "low"
        amount = float(row["amount"])
        cat = row["category_name"] or "Uncategorized"

        if cat in stats:
            mean, std, n = stats[cat]
            z = (amount - mean) / std if std else 0.0
            if z >= 2.0:
                reasons.append(
                    f"Amount ₹{amount:,.0f} is {z:.1f}× standard deviations above the "
                    f"average for {cat} (average ₹{mean:,.0f} over {n} expenses)."
                )
                severity = "high" if z >= 3 else "medium"

        if (len(amounts) >= 8 and global_iqr > 0 and amount > global_q3 + 1.5 * global_iqr
                and amount > global_median * 2 and (cat, amount) not in recurring):
            reasons.append(
                f"Amount ₹{amount:,.0f} is unusually large compared with all expenses "
                f"(median ₹{global_median:,.0f})."
            )
            if severity == "low":
                severity = "medium"

        if reasons:
            def _clean(v):
                return None if v is None or (isinstance(v, float) and math.isnan(v)) else v
            anomalies.append({
                "transaction_id": int(row["id"]),
                "date": str(row["transaction_date"]),
                "description": _clean(row["description"]),
                "counterparty_name": _clean(row["counterparty_name"]),
                "category_name": _clean(row["category_name"]),
                "amount": amount,
                "severity": severity,
                "reason": " ".join(reasons),
            })

    anomalies.sort(key=lambda a: a["amount"], reverse=True)
    return anomalies
