from datetime import datetime, date
from typing import Optional
from enum import Enum

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Date, Text, ForeignKey, Numeric
from sqlalchemy.orm import relationship, declarative_base
from pydantic import BaseModel, Field

Base = declarative_base()


class ClaimStatus(str, Enum):
    SUBMITTED = "submitted"
    PENDING = "pending"
    APPROVED = "approved"
    DENIED = "denied"
    PARTIALLY_APPROVED = "partially_approved"
    APPEALED = "appealed"


class InsurancePlan(Base):
    __tablename__ = "insurance_plans"

    id = Column(Integer, primary_key=True, autoincrement=True)
    provider_name = Column(String(200), nullable=False)
    plan_name = Column(String(200), nullable=False)
    plan_type = Column(String(50), nullable=True)
    member_id = Column(String(100), nullable=True, unique=True, index=True)
    group_number = Column(String(50), nullable=True)
    subscriber_id = Column(String(100), nullable=True)
    subscriber_name = Column(String(200), nullable=True)
    subscriber_dob = Column(Date, nullable=True)
    deductible_amount = Column(Numeric(10, 2), nullable=True)
    deductible_met = Column(Numeric(10, 2), nullable=True, default=0)
    out_of_pocket_max = Column(Numeric(10, 2), nullable=True)
    copay_primary = Column(Numeric(10, 2), nullable=True)
    copay_specialist = Column(Numeric(10, 2), nullable=True)
    effective_date = Column(Date, nullable=True)
    termination_date = Column(Date, nullable=True)
    is_active = Column(Boolean, default=True)
    payer_id = Column(String(50), nullable=True)
    phone = Column(String(20), nullable=True)
    website = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class InsuranceClaim(Base):
    __tablename__ = "insurance_claims"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    insurance_plan_id = Column(Integer, ForeignKey("insurance_plans.id"), nullable=True)
    claim_number = Column(String(100), nullable=True, unique=True)
    claim_amount = Column(Numeric(12, 2), nullable=False)
    approved_amount = Column(Numeric(12, 2), nullable=True)
    patient_responsibility = Column(Numeric(12, 2), nullable=True)
    service_codes = Column(Text, nullable=True)
    service_date = Column(Date, nullable=True)
    diagnosis_codes = Column(Text, nullable=True)
    status = Column(String(50), nullable=False, default="submitted")
    denial_reason = Column(Text, nullable=True)
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    processed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=True)

    patient = relationship("Patient", foreign_keys=[patient_id])


class InsuranceCreate(BaseModel):
    provider_name: str
    plan_name: str
    plan_type: Optional[str] = None
    member_id: Optional[str] = None
    group_number: Optional[str] = None
    subscriber_id: Optional[str] = None
    subscriber_name: Optional[str] = None
    subscriber_dob: Optional[date] = None
    deductible_amount: Optional[float] = None
    out_of_pocket_max: Optional[float] = None
    copay_primary: Optional[float] = None
    copay_specialist: Optional[float] = None
    effective_date: Optional[date] = None
    termination_date: Optional[date] = None
    payer_id: Optional[str] = None
    phone: Optional[str] = None


class InsuranceClaimCreate(BaseModel):
    patient_id: int
    insurance_plan_id: Optional[int] = None
    claim_amount: float
    service_codes: Optional[str] = None
    service_date: Optional[date] = None
    diagnosis_codes: Optional[str] = None
    notify_url: Optional[str] = None


class InsuranceClaimResponse(BaseModel):
    id: int
    patient_id: int
    claim_number: Optional[str] = None
    claim_amount: float
    approved_amount: Optional[float] = None
    status: str
    created_at: datetime

    class Config:
        from_attributes = True
