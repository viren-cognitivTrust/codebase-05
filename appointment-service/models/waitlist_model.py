from datetime import datetime, date
from typing import Optional, List

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Date, Text, ForeignKey
from sqlalchemy.orm import relationship, declarative_base
from pydantic import BaseModel, Field

Base = declarative_base()


class WaitlistEntry(Base):
    __tablename__ = "waitlist"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    department = Column(String(100), nullable=True)
    specialty = Column(String(100), nullable=True)
    appointment_type = Column(String(50), nullable=True)
    priority = Column(String(20), nullable=False, default="normal")
    preferred_dates = Column(Text, nullable=True)
    diagnosis_code = Column(String(20), nullable=True)
    urgency_notes = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, default="waiting")
    notified_at = Column(DateTime, nullable=True)
    scheduled_from_waitlist = Column(Boolean, default=False)
    added_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    added_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    resolved_at = Column(DateTime, nullable=True)


class WaitlistCreate(BaseModel):
    patient_id: int
    doctor_id: Optional[int] = None
    department: Optional[str] = None
    specialty: Optional[str] = None
    appointment_type: Optional[str] = "general"
    priority: str = "normal"
    preferred_dates: Optional[List[str]] = None
    diagnosis_code: Optional[str] = None
    urgency_notes: Optional[str] = None
    notes: Optional[str] = None


class WaitlistResponse(BaseModel):
    id: int
    patient_id: int
    doctor_id: Optional[int] = None
    priority: str
    status: str
    added_at: datetime

    class Config:
        from_attributes = True
