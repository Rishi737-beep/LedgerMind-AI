"""Invoice field extraction from OCR/text.

Two real engines, always recorded via `extraction_source`:
1. Gemini (via LangChain if available, else direct REST) when GEMINI_API_KEY set.
2. Deterministic regex/rule extraction over the OCR text (always available).
Gemini results are validated field-by-field and merged over the rule results;
if Gemini fails for any reason we fall back to rules and keep working.
"""
import json
import re
from datetime import date, datetime

from app.core.config import GEMINI_API_KEY, GEMINI_MODEL

GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b")
DATE_FORMATS = ("%d-%m-%Y", "%d/%m/%Y", "%d-%m-%y", "%d/%m/%y", "%Y-%m-%d",
                "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%d-%b-%Y", "%d-%b-%y")
AMOUNT = r"(-?[\d,]+\.\d{2}|-?[\d,]+(?:\.\d{1,2})?)"


def _parse_date(value) -> date | None:
    if isinstance(value, date):
        return value
    if not value:
        return None
    text = str(value).strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    m = re.search(r"\d{4}-\d{2}-\d{2}", text)
    if m:
        try:
            return datetime.strptime(m.group(0), "%Y-%m-%d").date()
        except ValueError:
            return None
    return None


def _find_dates(text: str) -> list[date]:
    found = []
    patterns = [
        r"\b\d{4}-\d{2}-\d{2}\b", r"\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b",
        r"\b\d{1,2}\s(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?,?\s\d{4}\b",
        r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s\d{1,2},?\s\d{4}\b",
    ]
    for pat in patterns:
        for m in re.finditer(pat, text, flags=re.I):
            d = _parse_date(m.group(0))
            if d and d not in found:
                found.append(d)
    return found


def _money_from_match(text: str, patterns: list[str]):
    for pat in patterns:
        m = re.search(pat, text, flags=re.I)
        if m:
            raw = m.group(1).replace(",", "").replace("₹", "").strip()
            try:
                return float(raw)
            except ValueError:
                continue
    return None


def extract_with_rules(text: str) -> dict:
    fields = {
        "vendor_name": None, "gstin": None, "invoice_number": None,
        "invoice_date": None, "due_date": None, "subtotal": None,
        "tax_amount": None, "total_amount": None, "currency": "INR",
    }
    if not text:
        return fields
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    # Vendor: GSTIN line neighbours, "From:" line, else first plausible line.
    gstin_match = GSTIN_RE.search(text)
    if gstin_match:
        fields["gstin"] = gstin_match.group(0)
    for ln in lines[:12]:
        m = re.match(r"(?i)(?:from|vendor|seller|billed by|company)\s*[:\-]\s*(.+)", ln)
        if m:
            fields["vendor_name"] = m.group(1).strip()[:255]
            break
    if not fields["vendor_name"]:
        for ln in lines[:6]:
            if GSTIN_RE.search(ln) or re.search(r"(?i)invoice|tax|gst|total|date|due", ln):
                continue
            if len(ln) >= 3 and not re.fullmatch(r"[\d\s,.\-/]+", ln):
                fields["vendor_name"] = ln[:255]
                break

    m = re.search(r"(?i)(?:invoice|bill|inv)\s*(?:no\.?|number|#)?\s*[:\-]?\s*([A-Za-z0-9\-/]+)", text)
    if m and m.group(1).lower() not in {"date", "total", "amount"}:
        fields["invoice_number"] = m.group(1)[:120]

    dates = _find_dates(text)
    # Prefer a date labelled Invoice Date, else the earliest plausible date.
    labelled = re.search(r"(?i)(?:invoice\s*date|date)\s*[:\-]?\s*([^\n]{6,20})", text)
    if labelled:
        d = _parse_date(labelled.group(1))
        if d:
            fields["invoice_date"] = d
    if not fields["invoice_date"] and dates:
        fields["invoice_date"] = min(dates)
    due_labelled = re.search(r"(?i)(?:due\s*date|pay\s*by)\s*[:\-]?\s*([^\n]{6,20})", text)
    if due_labelled:
        fields["due_date"] = _parse_date(due_labelled.group(1))

    fields["total_amount"] = _money_from_match(text, [
        r"(?i)(?:grand\s*total|total\s*amount|amount\s*due|balance\s*due|total\s*payable)\s*[:\-]?\s*(?:₹|Rs\.?|INR)?\s*" + AMOUNT,
        r"(?i)\btotal\s*[:\-]?\s*(?:₹|Rs\.?|INR)?\s*" + AMOUNT,
    ])
    fields["subtotal"] = _money_from_match(text, [
        r"(?i)(?:sub\s*-?\s*total|subtotal|taxable\s*(?:amount|value)|amount\s*before\s*tax)\s*[:\-]?\s*(?:₹|Rs\.?|INR)?\s*" + AMOUNT,
    ])
    fields["tax_amount"] = _money_from_match(text, [
        r"(?i)(?:gst|vat|tax)\s*(?:amount|total)?\s*[:\-]?\s*(?:₹|Rs\.?|INR)?\s*" + AMOUNT,
        r"(?i)total\s*tax\s*[:\-]?\s*(?:₹|Rs\.?|INR)?\s*" + AMOUNT,
    ])
    if "₹" in text or "INR" in text or fields["gstin"]:
        fields["currency"] = "INR"
    elif "$" in text:
        fields["currency"] = "USD"
    return fields


def _confidence(fields: dict) -> float:
    keys = ["vendor_name", "gstin", "invoice_number", "invoice_date", "total_amount"]
    found = sum(1 for k in keys if fields.get(k) not in (None, ""))
    return round(found / len(keys), 2)


EXTRACTION_PROMPT = """You extract structured data from an invoice/receipt text.
Return ONLY a JSON object with these keys (null when unknown):
vendor_name (string), gstin (string, Indian GSTIN like 27ABCDE1234F1Z5),
invoice_number (string), invoice_date (YYYY-MM-DD), due_date (YYYY-MM-DD or null),
subtotal (number), tax_amount (number), total_amount (number), currency (ISO code, default INR).
Never guess values that are not in the text.

TEXT:
---
{text}
---"""


def extract_with_gemini(text: str) -> dict | None:
    """Call Gemini. Tries LangChain first, then direct REST. Returns None on any failure."""
    if not GEMINI_API_KEY or not text.strip():
        return None
    prompt = EXTRACTION_PROMPT.format(text=text[:12000])

    # 1) LangChain path (declared dependency)
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
        from langchain_core.messages import HumanMessage

        llm = ChatGoogleGenerativeAI(model=GEMINI_MODEL, google_api_key=GEMINI_API_KEY,
                                     temperature=0, timeout=60)
        resp = llm.invoke([HumanMessage(content=prompt)])
        content = resp.content if isinstance(resp.content, str) else str(resp.content)
        return _clean_json(content)
    except Exception:
        pass

    # 2) Direct REST path
    try:
        import httpx
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}")
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }
        r = httpx.post(url, json=payload, timeout=60)
        r.raise_for_status()
        parts = r.json()["candidates"][0]["content"]["parts"]
        content = "".join(p.get("text", "") for p in parts)
        return _clean_json(content)
    except Exception:
        return None


def _clean_json(content: str):
    try:
        return json.loads(content)
    except Exception:
        m = re.search(r"\{.*\}", content, flags=re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


def extract_fields(text: str) -> tuple[dict, str, float, dict]:
    """Returns (fields, source, confidence, raw_payload)."""
    rule_fields = extract_with_rules(text)
    gemini_fields = extract_with_gemini(text) if GEMINI_API_KEY else None

    if gemini_fields:
        merged = dict(rule_fields)
        for key, value in gemini_fields.items():
            if value not in (None, ""):
                merged[key] = value
        # Normalise Gemini date strings
        for dk in ("invoice_date", "due_date"):
            if isinstance(merged.get(dk), str):
                merged[dk] = _parse_date(merged[dk])
        merged["gstin"] = (merged.get("gstin") or None)
        if isinstance(merged.get("gstin"), str):
            m = GSTIN_RE.search(merged["gstin"].upper())
            merged["gstin"] = m.group(0) if m else merged["gstin"][:15]
        return merged, "gemini", _confidence(merged), {"gemini": gemini_fields, "rules": _serialize(rule_fields)}

    return rule_fields, "rule_based", _confidence(rule_fields), {"rules": _serialize(rule_fields)}


def _serialize(fields: dict) -> dict:
    out = {}
    for k, v in fields.items():
        out[k] = v.isoformat() if isinstance(v, date) else v
    return out
