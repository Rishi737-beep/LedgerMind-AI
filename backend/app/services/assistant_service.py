"""AI Finance Assistant.

Answers are ALWAYS computed from PostgreSQL rows (analytics_service +
direct queries). LangGraph is used when installed to orchestrate
intent -> tool -> answer; otherwise the same node functions run directly.
Gemini, when configured, may rephrase the final narrative only — the
numbers in the structured `data` payload always come from the database.
"""
import re
from datetime import date

import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import GEMINI_API_KEY, GEMINI_MODEL
from app.models import Document, Transaction
from app.services.analytics_service import dashboard, monthly_report, top_counterparties
from app.services.anomaly_service import detect_anomalies

INR = "₹"


def _fmt(x) -> str:
    return f"{INR}{float(x):,.2f}"


def classify_intent(message: str) -> str:
    m = message.lower()
    if any(w in m for w in ["outstanding", "unpaid", "overdue", "receivable", "payable"]):
        return "outstanding_invoices"
    if "why" in m and ("expense" in m or "spend" in m):
        return "explain_expense_increase"
    if "supplier" in m or "vendor" in m or "highest payment" in m or "top " in m and "paid" in m:
        return "top_counterparties"
    if "compare" in m and "revenue" in m:
        return "compare_revenue"
    if "compare" in m:
        return "compare_months"
    if "net" in m or "profit" in m:
        return "net_profit"
    if "anomal" in m or "unusual" in m or "unexpected" in m:
        return "anomalies"
    if "expense" in m or "spend" in m or "spent" in m:
        return "expenses"
    if "revenue" in m or "income" in m or "earned" in m:
        return "revenue"
    if "bank" in m or "reconcil" in m or "unmatched" in m:
        return "reconciliation"
    return "overview"


def _month_key(offset: int = 0) -> str:
    today = date.today()
    idx = today.year * 12 + (today.month - 1) + offset
    year, month = divmod(idx, 12)
    return f"{year:04d}-{month + 1:02d}"


def _tool_expenses(db, user_id, message):
    d = dashboard(db, user_id)
    report = monthly_report(db, user_id, _month_key(0))
    answer = (
        f"This month you spent {_fmt(d['expenses_this_month'])} across "
        f"{len(report['transactions'])} transactions. "
        f"Last month it was {_fmt(d['expenses_last_month'])}."
    )
    if report["expense_by_category"]:
        top = report["expense_by_category"][:3]
        answer += " Top categories: " + ", ".join(f"{c['category']} ({_fmt(c['amount'])})" for c in top) + "."
    return answer, {"this_month": d["expenses_this_month"], "last_month": d["expenses_last_month"],
                    "by_category": report["expense_by_category"]}


def _tool_revenue(db, user_id, message):
    d = dashboard(db, user_id)
    answer = (
        f"This month's revenue is {_fmt(d['revenue_this_month'])} "
        f"(last month: {_fmt(d['revenue_last_month'])}). "
        f"Total recorded revenue: {_fmt(d['total_revenue'])}."
    )
    return answer, {"this_month": d["revenue_this_month"], "last_month": d["revenue_last_month"],
                    "total": d["total_revenue"], "trend": d["revenue_trend"]}


def _tool_compare_revenue(db, user_id, message):
    trend = dashboard(db, user_id)["revenue_trend"]
    lines = [f"{t['month']}: {_fmt(t['revenue'])}" for t in trend]
    answer = "Monthly revenue comparison — " + "; ".join(lines) + "."
    return answer, {"trend": trend}


def _tool_compare_months(db, user_id, message):
    d = dashboard(db, user_id)
    rev_change = d["revenue_this_month"] - d["revenue_last_month"]
    exp_change = d["expenses_this_month"] - d["expenses_last_month"]
    answer = (
        f"Compared with last month: revenue changed by {_fmt(rev_change)} "
        f"(now {_fmt(d['revenue_this_month'])} vs {_fmt(d['revenue_last_month'])}), "
        f"and expenses changed by {_fmt(exp_change)} "
        f"(now {_fmt(d['expenses_this_month'])} vs {_fmt(d['expenses_last_month'])})."
    )
    return answer, {"revenue_this_month": d["revenue_this_month"], "revenue_last_month": d["revenue_last_month"],
                    "expenses_this_month": d["expenses_this_month"], "expenses_last_month": d["expenses_last_month"]}


def _tool_top_counterparties(db, user_id, message):
    rows = top_counterparties(db, user_id, kind="expense", limit=5)
    if not rows:
        return "No vendor payments recorded yet — counterparties appear once you log expenses with a vendor name.", {"top": []}
    answer = "Highest-paid suppliers/vendors: " + "; ".join(
        f"{r['counterparty_name']} — {_fmt(r['total'])} ({r['count']} payments)" for r in rows) + "."
    return answer, {"top": rows}


def _tool_explain_increase(db, user_id, message):
    cur = monthly_report(db, user_id, _month_key(0))
    prev = monthly_report(db, user_id, _month_key(-1))
    cur_map = {c["category"]: c["amount"] for c in cur["expense_by_category"]}
    prev_map = {c["category"]: c["amount"] for c in prev["expense_by_category"]}
    diffs = []
    for cat in set(cur_map) | set(prev_map):
        diff = cur_map.get(cat, 0.0) - prev_map.get(cat, 0.0)
        diffs.append((cat, diff, cur_map.get(cat, 0.0), prev_map.get(cat, 0.0)))
    diffs.sort(key=lambda x: x[1], reverse=True)
    total_change = cur["expenses"] - prev["expenses"]
    if total_change <= 0:
        answer = (f"Expenses did not increase this month: {_fmt(cur['expenses'])} this month vs "
                  f"{_fmt(prev['expenses'])} last month (change {_fmt(total_change)}).")
    else:
        drivers = [d for d in diffs if d[1] > 0][:3]
        answer = (f"Expenses increased by {_fmt(total_change)} this month. Biggest drivers: " +
                  "; ".join(f"{c} {_fmt(v)} ( {_fmt(p)} → {_fmt(n)} )" for c, v, n, p in drivers) + ".")
    return answer, {"this_month_total": cur["expenses"], "last_month_total": prev["expenses"],
                    "category_changes": [{"category": c, "change": round(v, 2), "this_month": n, "last_month": p}
                                         for c, v, n, p in diffs]}


def _tool_outstanding(db, user_id, message):
    docs = (db.query(Document)
            .filter(Document.user_id == user_id, Document.status == "approved",
                    Document.paid_status == "unpaid")
            .order_by(Document.due_date.asc().nullslast())
            .all())
    payable = [d for d in docs if d.kind == "payable"]
    receivable = [d for d in docs if d.kind == "receivable"]
    def total(ds): return sum(float(d.total_amount or 0) for d in ds)
    overdue = [d for d in docs if d.due_date and d.due_date < date.today()]
    answer = (
        f"Outstanding payables (you owe vendors): {_fmt(total(payable))} across {len(payable)} invoice(s). "
        f"Outstanding receivables (customers owe you): {_fmt(total(receivable))} across {len(receivable)} invoice(s). "
        f"{len(overdue)} invoice(s) are past due."
    )
    return answer, {
        "payable_total": total(payable), "receivable_total": total(receivable),
        "overdue_count": len(overdue),
        "invoices": [{"id": d.id, "vendor_name": d.vendor_name, "invoice_number": d.invoice_number,
                      "total_amount": float(d.total_amount or 0), "due_date": str(d.due_date) if d.due_date else None,
                      "kind": d.kind} for d in docs],
    }


def _tool_net_profit(db, user_id, message):
    d = dashboard(db, user_id)
    answer = (f"Net profit estimate (all recorded period): revenue {_fmt(d['total_revenue'])} "
              f"minus expenses {_fmt(d['total_expenses'])} = {_fmt(d['net_profit'])}. "
              f"This month alone: {_fmt(d['revenue_this_month'] - d['expenses_this_month'])}.")
    return answer, {"net_profit": d["net_profit"], "total_revenue": d["total_revenue"],
                    "total_expenses": d["total_expenses"]}


def _tool_anomalies(db, user_id, message):
    rows = detect_anomalies(db, user_id)
    if not rows:
        return ("No unusual expenses detected. (Statistical checks need at least 4 expenses in a "
                "category; rule checks run on every expense.)"), {"anomalies": []}
    answer = f"Found {len(rows)} unusual expense(s). Largest: " + "; ".join(
        f"{r['description']} — {_fmt(r['amount'])} ({r['severity']})" for r in rows[:3]) + "."
    return answer, {"anomalies": rows[:10]}


def _tool_reconciliation(db, user_id, message):
    from app.services.statement_service import reconciliation
    rec = reconciliation(db, user_id)
    s = rec["summary"]
    answer = (f"Bank reconciliation: {s['matched_count']} statement transaction(s) matched, "
              f"{s['unmatched_count']} unmatched, {s['suggestion_count']} suggested match(es) awaiting your action, "
              f"and {s['outstanding_invoice_count']} outstanding invoice(s).")
    return answer, rec


def _tool_overview(db, user_id, message):
    d = dashboard(db, user_id)
    answer = (f"Here's your financial overview: total revenue {_fmt(d['total_revenue'])}, "
              f"total expenses {_fmt(d['total_expenses'])}, net {_fmt(d['net_profit'])}. "
              f"This month: revenue {_fmt(d['revenue_this_month'])}, expenses {_fmt(d['expenses_this_month'])}. "
              f"Outstanding payables {_fmt(d['outstanding_payable'])}, receivables {_fmt(d['outstanding_receivable'])}.")
    return answer, d


TOOLS = {
    "expenses": _tool_expenses,
    "revenue": _tool_revenue,
    "compare_revenue": _tool_compare_revenue,
    "compare_months": _tool_compare_months,
    "top_counterparties": _tool_top_counterparties,
    "explain_expense_increase": _tool_explain_increase,
    "outstanding_invoices": _tool_outstanding,
    "net_profit": _tool_net_profit,
    "anomalies": _tool_anomalies,
    "reconciliation": _tool_reconciliation,
    "overview": _tool_overview,
}


def _gemini_rephrase(question: str, answer: str) -> str | None:
    if not GEMINI_API_KEY:
        return None
    try:
        import httpx
        prompt = (
            "You are a finance assistant. Rephrase the answer below to the user's question in a "
            "clear, friendly way. Do NOT change, add, or remove any numbers.\n\n"
            f"Question: {question}\nAnswer: {answer}"
        )
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}")
        r = httpx.post(url, json={"contents": [{"parts": [{"text": prompt}]}],
                                  "generationConfig": {"temperature": 0.3}}, timeout=45)
        r.raise_for_status()
        parts = r.json()["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts).strip()
        return text or None
    except Exception:
        return None


def _run_nodes(db: Session, user_id: int, message: str) -> dict:
    intent = classify_intent(message)
    tool = TOOLS.get(intent, _tool_overview)
    answer, data = tool(db, user_id, message)
    return {"intent": intent, "answer": answer, "data": data, "tools_used": [intent]}


def ask(db: Session, user_id: int, message: str) -> dict:
    """Run through LangGraph when available; identical node logic otherwise."""
    result = None
    try:
        from langgraph.graph import END, START, StateGraph

        def intent_node(state):
            state["intent"] = classify_intent(state["message"])
            return state

        def tool_node(state):
            answer, data = TOOLS.get(state["intent"], _tool_overview)(db, user_id, state["message"])
            state["answer"] = answer
            state["data"] = data
            state["tools_used"] = [state["intent"]]
            return state

        graph = StateGraph(dict)
        graph.add_node("intent", intent_node)
        graph.add_node("tool", tool_node)
        graph.add_edge(START, "intent")
        graph.add_edge("intent", "tool")
        graph.add_edge("tool", END)
        compiled = graph.compile()
        result = compiled.invoke({"message": message})
    except Exception:
        result = None

    if not result or "answer" not in result:
        result = _run_nodes(db, user_id, message)

    polished = _gemini_rephrase(message, result["answer"])
    if polished:
        result = {**result, "answer": polished}
    return result
