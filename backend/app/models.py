"""SQLAlchemy models for LedgerMind AI.

Money is stored as Numeric(18,2). Status/type columns are VARCHAR with
application-level validation (portable SQLite <-> PostgreSQL, easy evolution).
"""
from datetime import datetime, date

from sqlalchemy import (
    Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, Numeric,
    String, Text, UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def _now():
    return datetime.utcnow()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(500), nullable=False)
    created_at = Column(DateTime, default=_now)

    documents = relationship("Document", back_populates="owner", cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="owner", cascade="all, delete-orphan")
    categories = relationship("Category", back_populates="owner", cascade="all, delete-orphan")


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("user_id", "name", "kind", name="uq_category_user_name_kind"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)  # NULL = system default
    name = Column(String(120), nullable=False)
    kind = Column(String(10), nullable=False)  # income | expense
    color = Column(String(16), default="#0E9F6E")
    is_system = Column(Boolean, default=False)

    owner = relationship("User", back_populates="categories")
    transactions = relationship("Transaction", back_populates="category")


class Document(Base):
    """An uploaded invoice / receipt / bill."""
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    # kind: payable (vendor bill -> expense) | receivable (sales invoice -> income)
    kind = Column(String(12), default="payable", nullable=False)
    original_filename = Column(String(500), nullable=False)
    stored_path = Column(String(1000), nullable=False)
    mime_type = Column(String(120), default="")
    file_size_bytes = Column(Integer, default=0)
    checksum_sha256 = Column(String(64), index=True)
    # status: uploaded | processing | extracted | needs_review | approved | failed
    status = Column(String(20), default="uploaded", index=True)
    paid_status = Column(String(20), default="unpaid")  # unpaid | paid | partial

    # Extracted / corrected fields
    vendor_name = Column(String(255))
    gstin = Column(String(15))
    invoice_number = Column(String(120))
    invoice_date = Column(Date)
    due_date = Column(Date)
    subtotal = Column(Numeric(18, 2))
    tax_amount = Column(Numeric(18, 2))
    total_amount = Column(Numeric(18, 2))
    currency = Column(String(3), default="INR")
    ocr_text = Column(Text)
    ocr_source = Column(String(40))            # paddleocr | pdf_text | none
    extraction_source = Column(String(40))     # gemini | rule_based | manual | ""
    extraction_confidence = Column(Float)
    raw_extraction = Column(Text)              # JSON string of the raw parsed payload
    is_duplicate = Column(Boolean, default=False)
    duplicate_reason = Column(String(255))
    error_message = Column(Text)
    transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=True)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now, onupdate=_now)

    owner = relationship("User", back_populates="documents")


class BankImport(Base):
    __tablename__ = "bank_imports"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    original_filename = Column(String(500), nullable=False)
    rows_imported = Column(Integer, default=0)
    rows_skipped_duplicates = Column(Integer, default=0)
    rows_skipped_invalid = Column(Integer, default=0)
    created_at = Column(DateTime, default=_now)


class Transaction(Base):
    """One ledger line: manual entry, invoice, or bank-statement row."""
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=True, index=True)
    bank_import_id = Column(Integer, ForeignKey("bank_imports.id"), nullable=True, index=True)

    transaction_date = Column(Date, nullable=False, index=True)
    description = Column(String(500), nullable=False)
    counterparty_name = Column(String(255))
    kind = Column(String(10), nullable=False, index=True)      # income | expense
    amount = Column(Numeric(18, 2), nullable=False)
    tax_amount = Column(Numeric(18, 2))
    currency = Column(String(3), default="INR")
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True, index=True)
    payment_method = Column(String(60))
    reference_number = Column(String(120))
    # source: manual | invoice | bank_statement | seed
    source = Column(String(20), default="manual")
    status = Column(String(20), default="needs_review", index=True)  # needs_review | confirmed
    dedup_hash = Column(String(64), index=True)
    # Bank reconciliation
    match_status = Column(String(20), default="unmatched")   # unmatched | matched
    matched_transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=True)
    notes = Column(Text)
    created_at = Column(DateTime, default=_now)
    updated_at = Column(DateTime, default=_now, onupdate=_now)

    owner = relationship("User", back_populates="transactions")
    category = relationship("Category", back_populates="transactions")


class Classification(Base):
    """History of AI categorisation decisions (training signal on accept)."""
    __tablename__ = "classifications"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    transaction_id = Column(Integer, ForeignKey("transactions.id"), nullable=True, index=True)
    description = Column(String(500))
    predicted_category = Column(String(120))
    predicted_kind = Column(String(10))
    confidence = Column(Float)
    method = Column(String(20))  # rule_based | sklearn | manual
    is_accepted = Column(Boolean, nullable=True)
    created_at = Column(DateTime, default=_now)
