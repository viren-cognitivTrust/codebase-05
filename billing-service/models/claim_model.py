from datetime import datetime, date
from typing import Optional
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Date, Text, ForeignKey, Numeric
from sqlalchemy.orm import declarative_base
from pydantic import BaseModel

Base = declarative_base()


class InsuranceClaim(Base):
    __tablename__ = "insurance_claims"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    invoice_id = Column(Integer, ForeignKey("invoices.id"), nullable=True)
    claim_number = Column(String(100), nullable=True, unique=True)
    payer_name = Column(String(200), nullable=True)
    payer_id = Column(String(50), nullable=True)
    payer_tracking_id = Column(String(200), nullable=True)
    service_codes = Column(Text, nullable=True)
    diagnosis_codes = Column(Text, nullable=True)
    service_date = Column(Date, nullable=True)
    claim_amount = Column(Numeric(12, 2), nullable=False)
    approved_amount = Column(Numeric(12, 2), nullable=True)
    patient_responsibility = Column(Numeric(12, 2), nullable=True)
    denial_reason = Column(Text, nullable=True)
    appeal_reason = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, default="draft")
    submitted_at = Column(DateTime, nullable=True)
    processed_at = Column(DateTime, nullable=True)
    appealed_at = Column(DateTime, nullable=True)
    submitted_by = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=True)


class ClaimCreate(BaseModel):
    patient_id: int
    invoice_id: Optional[int] = None
    payer_name: Optional[str] = None
    payer_id: Optional[str] = None
    service_codes: Optional[str] = None
    diagnosis_codes: Optional[str] = None
    service_date: Optional[date] = None
    claim_amount: float


class ClaimResponse(BaseModel):
    id: int
    patient_id: int
    claim_number: Optional[str] = None
    claim_amount: float
    status: str
    created_at: datetime

    class Config:
        from_attributes = True
