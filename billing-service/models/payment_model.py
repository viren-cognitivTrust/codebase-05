from datetime import datetime
from typing import Optional
from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Numeric
from sqlalchemy.orm import declarative_base
from pydantic import BaseModel

Base = declarative_base()


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id"), nullable=True)
    amount = Column(Numeric(12, 2), nullable=False)
    payment_method = Column(String(50), nullable=True)
    transaction_id = Column(String(200), nullable=True, unique=True)
    card_last_four = Column(String(4), nullable=True)
    card_type = Column(String(20), nullable=True)
    status = Column(String(30), nullable=False, default="pending")
    notes = Column(Text, nullable=True)
    processed_by = Column(Integer, nullable=True)
    processed_at = Column(DateTime, default=datetime.utcnow)
    refunded_amount = Column(Numeric(12, 2), nullable=True)
    refunded_at = Column(DateTime, nullable=True)


class PaymentCreate(BaseModel):
    patient_id: int
    invoice_id: Optional[int] = None
    amount: float
    payment_method: str
    card_number: Optional[str] = None
    card_expiry: Optional[str] = None
    card_cvv: Optional[str] = None


class PaymentResponse(BaseModel):
    id: int
    patient_id: int
    amount: float
    payment_method: Optional[str] = None
    status: str
    processed_at: datetime

    class Config:
        from_attributes = True
