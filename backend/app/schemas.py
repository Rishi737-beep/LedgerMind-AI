"""Pydantic request/response schemas."""
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------- Auth / users ----------------
class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(ORMModel):
    id: int
    name: str
    email: str
    created_at: Optional[datetime] = None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ProfileUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=128)


# ---------------- Categories ----------------
class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: str  # income | expense
    color: Optional[str] = "#0E9F6E"


class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    kind: Optional[str] = None
    color: Optional[str] = None


class CategoryOut(ORMModel):
    id: int
    user_id: Optional[int] = None
    name: str
    kind: str
    color: Optional[str] = None
    is_system: bool = False
    transaction_count: int = 0


# ---------------- Transactions ----------------
class TransactionCreate(BaseModel):
    transaction_date: date
    description: str = Field(min_length=1, max_length=500)
    counterparty_name: Optional[str] = None
    kind: str  # income | expense
    amount: float = Field(gt=0)
    tax_amount: Optional[float] = None
    currency: str = "INR"
    category_id: Optional[int] = None
    payment_method: Optional[str] = None
    reference_number: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = None


class TransactionUpdate(BaseModel):
    transaction_date: Optional[date] = None
    description: Optional[str] = None
    counterparty_name: Optional[str] = None
    kind: Optional[str] = None
    amount: Optional[float] = Field(default=None, gt=0)
    tax_amount: Optional[float] = None
    currency: Optional[str] = None
    category_id: Optional[int] = None
    payment_method: Optional[str] = None
    reference_number: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = None


class TransactionOut(ORMModel):
    id: int
    user_id: int
    document_id: Optional[int] = None
    bank_import_id: Optional[int] = None
    transaction_date: date
    description: str
    counterparty_name: Optional[str] = None
    kind: str
    amount: float
    tax_amount: Optional[float] = None
    currency: str = "INR"
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    payment_method: Optional[str] = None
    reference_number: Optional[str] = None
    source: str = "manual"
    status: str = "needs_review"
    match_status: str = "unmatched"
    matched_transaction_id: Optional[int] = None
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


class CategorizeRequest(BaseModel):
    description: str
    counterparty_name: Optional[str] = None


class CategorizeResponse(BaseModel):
    category_name: Optional[str] = None
    category_id: Optional[int] = None
    kind: Optional[str] = None
    confidence: float = 0.0
    method: str = "none"


# ---------------- Documents (invoices) ----------------
class DocumentOut(ORMModel):
    id: int
    user_id: int
    kind: str = "payable"
    original_filename: str
    mime_type: Optional[str] = None
    status: str
    paid_status: str = "unpaid"
    vendor_name: Optional[str] = None
    gstin: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[date] = None
    due_date: Optional[date] = None
    subtotal: Optional[float] = None
    tax_amount: Optional[float] = None
    total_amount: Optional[float] = None
    currency: str = "INR"
    ocr_source: Optional[str] = None
    extraction_source: Optional[str] = None
    extraction_confidence: Optional[float] = None
    is_duplicate: bool = False
    duplicate_reason: Optional[str] = None
    error_message: Optional[str] = None
    transaction_id: Optional[int] = None
    has_ocr_text: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class DocumentDetailOut(DocumentOut):
    ocr_text: Optional[str] = None
    raw_extraction: Optional[str] = None


class DocumentUpdate(BaseModel):
    vendor_name: Optional[str] = None
    gstin: Optional[str] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[date] = None
    due_date: Optional[date] = None
    subtotal: Optional[float] = None
    tax_amount: Optional[float] = None
    total_amount: Optional[float] = None
    currency: Optional[str] = None
    kind: Optional[str] = None


# ---------------- Assistant ----------------
class AssistantRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class AssistantResponse(BaseModel):
    answer: str
    intent: str
    tools_used: list[str] = []
    data: dict = {}
