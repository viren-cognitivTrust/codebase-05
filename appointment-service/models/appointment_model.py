from datetime import datetime
from typing import Optional
from enum import Enum

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship, declarative_base
from pydantic import BaseModel, Field

Base = declarative_base()


class AppointmentStatus(str, Enum):
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    CHECKED_IN = "checked_in"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"
    RESCHEDULED = "rescheduled"


class AppointmentType(str, Enum):
    GENERAL = "general"
    FOLLOW_UP = "follow_up"
    SPECIALIST = "specialist"
    EMERGENCY = "emergency"
    PREVENTIVE = "preventive"
    TELEMEDICINE = "telemedicine"
    LAB = "lab"
    IMAGING = "imaging"
    PROCEDURE = "procedure"


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    doctor_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    scheduled_at = Column(DateTime, nullable=False, index=True)
    duration_minutes = Column(Integer, nullable=False, default=30)
    appointment_type = Column(String(50), nullable=False, default="general")
    status = Column(String(30), nullable=False, default="scheduled", index=True)
    reason_for_visit = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    location = Column(String(200), nullable=True)
    room_number = Column(String(20), nullable=True)
    is_telemedicine = Column(Boolean, default=False)
    telemedicine_session_id = Column(String(100), nullable=True)
    telemedicine_url = Column(String(512), nullable=True)
    telemedicine_passcode = Column(String(20), nullable=True)
    insurance_authorization = Column(String(100), nullable=True)
    copay_amount = Column(Integer, nullable=True)
    reminder_sent = Column(Boolean, default=False)
    check_in_time = Column(DateTime, nullable=True)
    check_out_time = Column(DateTime, nullable=True)
    cancellation_reason = Column(Text, nullable=True)
    cancelled_at = Column(DateTime, nullable=True)
    cancelled_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)

    def is_upcoming(self) -> bool:
        return self.scheduled_at > datetime.utcnow() and self.status in ["scheduled", "confirmed"]

    def __repr__(self):
        return f"<Appointment id={self.id} patient_id={self.patient_id} doctor_id={self.doctor_id} status={self.status}>"


class AppointmentCreate(BaseModel):
    patient_id: int
    doctor_id: int
    scheduled_at: datetime
    duration_minutes: int = Field(default=30, ge=5, le=480)
    appointment_type: str = "general"
    reason_for_visit: Optional[str] = None
    notes: Optional[str] = None
    location: Optional[str] = None
    is_telemedicine: bool = False
    insurance_authorization: Optional[str] = None
    copay_amount: Optional[int] = None


class AppointmentUpdate(BaseModel):
    scheduled_at: Optional[datetime] = None
    duration_minutes: Optional[int] = None
    appointment_type: Optional[str] = None
    status: Optional[str] = None
    reason_for_visit: Optional[str] = None
    notes: Optional[str] = None
    location: Optional[str] = None
    room_number: Optional[str] = None
    insurance_authorization: Optional[str] = None


class AppointmentResponse(BaseModel):
    id: int
    patient_id: int
    doctor_id: int
    scheduled_at: datetime
    duration_minutes: int
    appointment_type: str
    status: str
    notes: Optional[str] = None
    location: Optional[str] = None
    is_telemedicine: bool
    created_at: datetime

    class Config:
        from_attributes = True
