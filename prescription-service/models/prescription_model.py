from datetime import datetime, date
from typing import Optional

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Date, Text, ForeignKey, Numeric
from sqlalchemy.orm import relationship, declarative_base
from pydantic import BaseModel, Field

Base = declarative_base()


class Prescription(Base):
    __tablename__ = "prescriptions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    prescriber_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    medication_id = Column(Integer, ForeignKey("medications.id"), nullable=True)
    medication_name = Column(String(200), nullable=False)
    generic_name = Column(String(200), nullable=True)
    ndc_code = Column(String(20), nullable=True)
    dosage = Column(String(100), nullable=False)
    frequency = Column(String(100), nullable=False)
    quantity = Column(Integer, nullable=True)
    days_supply = Column(Integer, nullable=True)
    refills_allowed = Column(Integer, nullable=False, default=0)
    refills_remaining = Column(Integer, nullable=False, default=0)
    instructions = Column(Text, nullable=True)
    diagnosis_code = Column(String(20), nullable=True)
    pharmacy_id = Column(Integer, nullable=True)
    is_controlled_substance = Column(Boolean, default=False)
    controlled_schedule = Column(String(10), nullable=True)
    requires_prior_auth = Column(Boolean, default=False)
    prior_auth_number = Column(String(100), nullable=True)
    status = Column(String(30), nullable=False, default="active")
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    last_refill_date = Column(DateTime, nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    dispensed_at = Column(DateTime, nullable=True)
    dispensed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    cancelled_at = Column(DateTime, nullable=True)
    cancelled_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)


class PrescriptionCreate(BaseModel):
    patient_id: int
    medication_name: str
    generic_name: Optional[str] = None
    ndc_code: Optional[str] = None
    dosage: str
    frequency: str
    quantity: Optional[int] = None
    days_supply: Optional[int] = None
    refills_allowed: int = Field(default=0, ge=0, le=99)
    refills_remaining: int = 0
    instructions: Optional[str] = None
    diagnosis_code: Optional[str] = None
    is_controlled_substance: bool = False
    controlled_schedule: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None


class PrescriptionUpdate(BaseModel):
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    quantity: Optional[int] = None
    refills_allowed: Optional[int] = None
    instructions: Optional[str] = None
    status: Optional[str] = None


class PrescriptionResponse(BaseModel):
    id: int
    patient_id: int
    medication_name: str
    dosage: str
    frequency: str
    refills_remaining: int
    status: str
    created_at: datetime

    class Config:
        from_attributes = True
