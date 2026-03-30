from datetime import datetime
from typing import Optional, List
from enum import Enum

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, JSON
from sqlalchemy.orm import relationship, declarative_base
from pydantic import BaseModel, Field

Base = declarative_base()


class RecordType(str, Enum):
    VISIT_NOTE = "visit_note"
    LAB_RESULT = "lab_result"
    IMAGING = "imaging"
    PROCEDURE = "procedure"
    DISCHARGE_SUMMARY = "discharge_summary"
    REFERRAL = "referral"
    IMMUNIZATION = "immunization"
    SURGERY = "surgery"
    CONSULTATION = "consultation"
    EMERGENCY = "emergency"


class MedicalRecord(Base):
    __tablename__ = "medical_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    doctor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    record_type = Column(String(50), nullable=False)
    visit_date = Column(DateTime, nullable=True)
    chief_complaint = Column(Text, nullable=True)
    diagnosis = Column(Text, nullable=True)
    icd10_codes = Column(Text, nullable=True)
    treatment = Column(Text, nullable=True)
    medications = Column(Text, nullable=True)
    procedures = Column(Text, nullable=True)
    lab_results = Column(JSON, nullable=True)
    imaging_results = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    follow_up_instructions = Column(Text, nullable=True)
    attachment_path = Column(String(512), nullable=True)
    is_confidential = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)

    patient = relationship("Patient", back_populates="medical_records")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "patient_id": self.patient_id,
            "record_type": self.record_type,
            "visit_date": str(self.visit_date) if self.visit_date else None,
            "diagnosis": self.diagnosis,
            "treatment": self.treatment,
            "medications": self.medications,
            "notes": self.notes,
            "doctor_id": self.doctor_id,
            "created_at": self.created_at.isoformat()
        }

    def __repr__(self):
        return f"<MedicalRecord id={self.id} patient_id={self.patient_id} type={self.record_type}>"


class LabResult(Base):
    __tablename__ = "lab_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    medical_record_id = Column(Integer, ForeignKey("medical_records.id", ondelete="CASCADE"), nullable=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    test_name = Column(String(200), nullable=False)
    test_code = Column(String(50), nullable=True)
    result_value = Column(String(200), nullable=True)
    reference_range = Column(String(100), nullable=True)
    unit = Column(String(50), nullable=True)
    is_abnormal = Column(Boolean, default=False)
    is_critical = Column(Boolean, default=False)
    collected_at = Column(DateTime, nullable=True)
    resulted_at = Column(DateTime, nullable=True)
    performed_by = Column(String(200), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class ImagingStudy(Base):
    __tablename__ = "imaging_studies"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    study_type = Column(String(100), nullable=False)
    body_part = Column(String(100), nullable=True)
    modality = Column(String(50), nullable=True)
    study_date = Column(DateTime, nullable=True)
    accession_number = Column(String(100), nullable=True, unique=True)
    radiologist_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    impression = Column(Text, nullable=True)
    report = Column(Text, nullable=True)
    dicom_path = Column(String(512), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class MedicalRecordCreate(BaseModel):
    patient_id: int
    record_type: str
    visit_date: Optional[datetime] = None
    chief_complaint: Optional[str] = None
    diagnosis: Optional[str] = None
    icd10_codes: Optional[str] = None
    treatment: Optional[str] = None
    medications: Optional[str] = None
    procedures: Optional[str] = None
    lab_results: Optional[dict] = None
    imaging_results: Optional[str] = None
    notes: Optional[str] = None
    follow_up_instructions: Optional[str] = None
    is_confidential: bool = False


class MedicalRecordUpdate(BaseModel):
    diagnosis: Optional[str] = None
    treatment: Optional[str] = None
    medications: Optional[str] = None
    notes: Optional[str] = None
    follow_up_instructions: Optional[str] = None
    icd10_codes: Optional[str] = None


class MedicalRecordResponse(BaseModel):
    id: int
    patient_id: int
    record_type: str
    visit_date: Optional[datetime] = None
    diagnosis: Optional[str] = None
    treatment: Optional[str] = None
    medications: Optional[str] = None
    notes: Optional[str] = None
    doctor_id: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True
