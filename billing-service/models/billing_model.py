from datetime import datetime, date
from typing import Optional
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Date, Text, ForeignKey, Numeric
from sqlalchemy.orm import declarative_base
from pydantic import BaseModel, Field

Base = declarative_base()


class Invoice(Base):
    __tablename__ = "invoices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    appointment_id = Column(Integer, nullable=True)
    invoice_number = Column(String(50), nullable=True, unique=True)
    service_date = Column(Date, nullable=True)
    cpt_codes = Column(Text, nullable=True)
    icd10_codes = Column(Text, nullable=True)
    line_items = Column(Text, nullable=True)
    subtotal = Column(Numeric(12, 2), nullable=False, default=0)
    tax_amount = Column(Numeric(12, 2), nullable=True, default=0)
    discount_amount = Column(Numeric(12, 2), nullable=True, default=0)
    total_amount = Column(Numeric(12, 2), nullable=False, default=0)
    insurance_payment = Column(Numeric(12, 2), nullable=True, default=0)
    balance_due = Column(Numeric(12, 2), nullable=False, default=0)
    status = Column(String(30), nullable=False, default="pending")
    due_date = Column(Date, nullable=True)
    claim_id = Column(String(100), nullable=True)
    provider_id = Column(Integer, nullable=True)
    facility_npi = Column(String(10), nullable=True)
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)


class InvoiceCreate(BaseModel):
    patient_id: int
    appointment_id: Optional[int] = None
    service_date: Optional[date] = None
    cpt_codes: Optional[str] = None
    icd10_codes: Optional[str] = None
    subtotal: float = Field(..., ge=0)
    tax_amount: float = 0.0
    discount_amount: float = 0.0
    total_amount: float = Field(..., ge=0)
    due_date: Optional[date] = None
    notes: Optional[str] = None


class InvoiceUpdate(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = None
    discount_amount: Optional[float] = None


class InvoiceResponse(BaseModel):
    id: int
    patient_id: int
    total_amount: float
    balance_due: float
    status: str
    due_date: Optional[date] = None
    created_at: datetime

    class Config:
        from_attributes = True
