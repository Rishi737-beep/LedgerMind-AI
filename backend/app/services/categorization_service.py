"""Expense/income auto-categorisation.

Order of attempts (recorded on every Classification row):
1. Keyword/vendor rules (deterministic, transparent).
2. Scikit-learn TF-IDF + LogisticRegression pipeline, trained only on
   transactions that already carry a category (i.e. user-confirmed labels).
   The model artifact is used only when it exists and was trained on enough
   labelled data; otherwise we say so (method="rule_based"/"none").
"""
import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import MODELS_DIR
from app.models import Category, Classification, Transaction
from app.services.common import find_category

MODEL_PATH = Path(MODELS_DIR) / "categorizer.joblib"
META_PATH = Path(MODELS_DIR) / "categorizer_meta.json"

# (keywords, category name, kind)
RULES = [
    (["salary", "payroll", "wage", "paycheck"], "Salary Received", "income"),
    (["interest", "fd ", "fixed deposit"], "Interest Income", "income"),
    (["invoice payment received", "client payment", "customer payment", "sales"], "Sales Revenue", "income"),
    (["rent", "lease"], "Office Rent", "expense"),
    (["aws", "amazon web", "azure", "google cloud", "gcp", "github", "gitlab", "zoho", "slack",
      "notion", "figma", "vercel", "digitalocean", "hostinger", "godaddy", "domain", "software",
      "saas", "subscription", "licence", "license", "adobe", "microsoft 365", "canva"],
     "Software & SaaS", "expense"),
    (["facebook ads", "google ads", "meta ads", "advertis", "marketing", "seo", "instagram ads"],
     "Marketing & Ads", "expense"),
    (["uber", "ola", "taxi", "petrol", "fuel", "diesel", "train", "flight", "airline", "indigo",
      "travel", "hotel", "bus"], "Travel & Transport", "expense"),
    (["restaurant", "cafe", "coffee", "food", "swiggy", "zomato", "lunch", "dinner", "bakery"],
     "Food & Dining", "expense"),
    (["electricity", "water bill", "broadband", "wifi", "internet", "mobile recharge", "utility",
      "gas bill", "power"], "Utilities & Bills", "expense"),
    (["ca ", "chartered", "accountant", "legal", "lawyer", "consult", "freelancer", "professional"],
     "Professional Services", "expense"),
    (["gst", "income tax", "tds", "tax payment", "advance tax"], "Taxes & GST", "expense"),
    (["stationery", "office supplies", "printer", "paper", "amazon office"], "Office Supplies", "expense"),
    (["laptop", "monitor", "keyboard", "equipment", "hardware", "camera", "phone purchase"],
     "Equipment", "expense"),
    (["salary paid", "staff salary", "wages", "payroll paid"], "Salaries & Wages", "expense"),
    (["bank charge", "processing fee", "service charge", "penalty", "emi"], "Bank Charges", "expense"),
]


def _rule_suggest(text: str):
    lowered = f" {text.lower()} "
    for keywords, category, kind in RULES:
        if any(kw in lowered for kw in keywords):
            return category, kind, 0.85
    return None


def _load_model():
    if not MODEL_PATH.exists():
        return None
    try:
        import joblib
        return joblib.load(MODEL_PATH)
    except Exception:
        return None


def model_metadata() -> dict:
    if META_PATH.exists():
        try:
            return json.loads(META_PATH.read_text())
        except Exception:
            return {}
    return {}


def suggest(db: Session, user_id: int, description: str, counterparty: str | None = None):
    """Return (category_name, kind, confidence, method)."""
    text = " ".join(p for p in [description, counterparty] if p)

    rule = _rule_suggest(text)
    model = _load_model()
    if model is not None:
        try:
            proba = model.predict_proba([text])[0]
            import numpy as np
            idx = int(np.argmax(proba))
            label = model.classes_[idx]
            # labels are stored as "CategoryName|kind"
            name, kind = label.rsplit("|", 1)
            confidence = float(proba[idx])
            # Prefer the ML result only when it is at least moderately confident,
            # otherwise fall back to rules so low-confidence noise doesn't win.
            if confidence >= 0.50:
                return name, kind, confidence, "sklearn"
            if rule:
                return rule[0], rule[1], rule[2], "rule_based"
            return name, kind, confidence, "sklearn"
        except Exception:
            pass

    if rule:
        return rule[0], rule[1], rule[2], "rule_based"

    # Weak income heuristic: money described as received/paid to us.
    lowered = text.lower()
    if any(w in lowered for w in ["received", "credited", "payment from", "refund received"]):
        return "Other Income", "income", 0.55, "rule_based"
    return None, None, 0.0, "none"


def categorize_transaction(db: Session, txn: Transaction, user_id: int) -> Category | None:
    """Suggest + apply a category for a transaction that has none. Logs a Classification."""
    if txn.category_id:
        return None
    name, kind, confidence, method = suggest(db, user_id, txn.description, txn.counterparty_name)
    db.add(Classification(
        user_id=user_id, transaction_id=txn.id, description=txn.description,
        predicted_category=name, predicted_kind=kind, confidence=confidence, method=method,
    ))
    if name:
        cat = find_category(db, user_id, name, kind)
        if cat:
            txn.category_id = cat.id
            return cat
    return None


def train_model(db: Session, user_id: int) -> dict:
    """Train TF-IDF + LogisticRegression on labelled transactions. Returns metrics dict."""
    rows = (
        db.query(Transaction.description, Transaction.counterparty_name, Category.name, Category.kind)
        .join(Category, Transaction.category_id == Category.id)
        .filter(Transaction.user_id == user_id)
        .all()
    )
    samples = [(" ".join(p for p in [d, c] if p), f"{name}|{kind}") for d, c, name, kind in rows]
    meta = {"trained": False, "samples": len(samples)}
    if len(samples) < 10 or len({label for _, label in samples}) < 2:
        meta["reason"] = "Need at least 10 labelled transactions across 2+ categories."
        return meta

    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    texts = [s[0] for s in samples]
    labels = [s[1] for s in samples]
    accuracy = None
    # Hold-out accuracy only when every class has >=2 samples (stratified split possible).
    from collections import Counter
    counts = Counter(labels)
    eval_idx = [i for i, lbl in enumerate(labels) if counts[lbl] >= 2]
    if len(eval_idx) >= 20 and len({labels[i] for i in eval_idx}) >= 2:
        from sklearn.model_selection import train_test_split
        from sklearn.metrics import accuracy_score
        eval_texts = [texts[i] for i in eval_idx]
        eval_labels = [labels[i] for i in eval_idx]
        X_train, X_test, y_train, y_test = train_test_split(
            eval_texts, eval_labels, test_size=0.25, random_state=42, stratify=eval_labels
        )
        probe = Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
            ("clf", LogisticRegression(max_iter=1000)),
        ])
        probe.fit(X_train, y_train)
        accuracy = round(float(accuracy_score(y_test, probe.predict(X_test))), 4)

    model = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
        ("clf", LogisticRegression(max_iter=1000)),
    ])
    model.fit(texts, labels)

    import joblib
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, MODEL_PATH)
    meta.update({
        "trained": True,
        "samples": len(samples),
        "classes": sorted({lbl.split("|")[0] for lbl in labels}),
        "holdout_accuracy": accuracy,
        "model_path": str(MODEL_PATH),
    })
    META_PATH.write_text(json.dumps(meta, indent=2))
    return meta
