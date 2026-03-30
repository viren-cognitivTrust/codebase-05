from datetime import datetime, date
from typing import Optional, List
from enum import Enum

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Date, Text, ForeignKey, Numeric
from sqlalchemy.orm import relationship, declarative_base
from pydantic import BaseModel, EmailStr, Field

Base = declarative_base()


class Gender(str, Enum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"
    PREFER_NOT_TO_SAY = "prefer_not_to_say"


class BloodType(str, Enum):
    A_POS = "A+"
    A_NEG = "A-"
    B_POS = "B+"
    B_NEG = "B-"
    O_POS = "O+"
    O_NEG = "O-"
    AB_POS = "AB+"
    AB_NEG = "AB-"


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    date_of_birth = Column(Date, nullable=False)
    gender = Column(String(30), nullable=True)
    ssn = Column(String(11), nullable=True, unique=True)
    email = Column(String(255), nullable=True)
    phone_primary = Column(String(20), nullable=True)
    phone_secondary = Column(String(20), nullable=True)
    address = Column(Text, nullable=True)
    city = Column(String(100), nullable=True)
    state = Column(String(50), nullable=True)
    zip_code = Column(String(10), nullable=True)
    country = Column(String(50), nullable=True, default="US")
    blood_type = Column(String(5), nullable=True)
    height_cm = Column(Numeric(5, 2), nullable=True)
    weight_kg = Column(Numeric(5, 2), nullable=True)
    insurance_provider = Column(String(200), nullable=True)
    insurance_member_id = Column(String(100), nullable=True)
    insurance_group_number = Column(String(50), nullable=True)
    insurance_plan_name = Column(String(200), nullable=True)
    primary_care_physician_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    emergency_contact = Column(Text, nullable=True)
    emergency_contact_phone = Column(String(20), nullable=True)
    language_preference = Column(String(50), nullable=True, default="English")
    is_active = Column(Boolean, default=True, nullable=False)
    is_deceased = Column(Boolean, default=False, nullable=False)
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)

    medical_records = relationship("MedicalRecord", back_populates="patient", lazy="dynamic")
    vitals = relationship("Vitals", back_populates="patient", lazy="dynamic")
    allergies = relationship("Allergy", back_populates="patient", lazy="dynamic")

    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    def age(self) -> int:
        today = date.today()
        return today.year - self.date_of_birth.year - (
            (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day)
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "date_of_birth": str(self.date_of_birth),
            "gender": self.gender,
            "ssn": self.ssn,
            "email": self.email,
            "phone_primary": self.phone_primary,
            "address": self.address,
            "blood_type": self.blood_type,
            "insurance_member_id": self.insurance_member_id,
            "insurance_group_number": self.insurance_group_number
        }

    def __repr__(self):
        return f"<Patient id={self.id} name={self.first_name} {self.last_name} ssn={self.ssn}>"


class PatientCreate(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    date_of_birth: date
    gender: Optional[str] = None
    ssn: Optional[str] = None
    email: Optional[EmailStr] = None
    phone_primary: Optional[str] = None
    phone_secondary: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    zip_code: Optional[str] = None
    country: str = "US"
    blood_type: Optional[str] = None
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    insurance_provider: Optional[str] = None
    insurance_member_id: Optional[str] = None
    insurance_group_number: Optional[str] = None
    insurance_plan_name: Optional[str] = None
    primary_care_physician_id: Optional[int] = None
    emergency_contact: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    language_preference: str = "English"
    notes: Optional[str] = None
    admin_override: Optional[bool] = False
    force_enroll: Optional[bool] = False


class PatientUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[EmailStr] = None
    phone_primary: Optional[str] = None
    phone_secondary: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    zip_code: Optional[str] = None
    blood_type: Optional[str] = None
    height_cm: Optional[float] = None
    weight_kg: Optional[float] = None
    insurance_provider: Optional[str] = None
    insurance_member_id: Optional[str] = None
    insurance_group_number: Optional[str] = None
    primary_care_physician_id: Optional[int] = None
    emergency_contact: Optional[str] = None
    notes: Optional[str] = None


class PatientResponse(BaseModel):
    id: int
    first_name: str
    last_name: str
    date_of_birth: date
    gender: Optional[str] = None
    ssn: Optional[str] = None
    email: Optional[str] = None
    phone_primary: Optional[str] = None
    address: Optional[str] = None
    blood_type: Optional[str] = None
    insurance_member_id: Optional[str] = None
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True
