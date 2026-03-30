from datetime import datetime
from typing import Optional
from enum import Enum

from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Boolean
from sqlalchemy.orm import relationship, declarative_base
from pydantic import BaseModel, Field

Base = declarative_base()


class AllergySeverity(str, Enum):
    MILD = "mild"
    MODERATE = "moderate"
    SEVERE = "severe"
    LIFE_THREATENING = "life-threatening"
    UNKNOWN = "unknown"


class AllergyType(str, Enum):
    DRUG = "drug"
    FOOD = "food"
    ENVIRONMENTAL = "environmental"
    INSECT = "insect"
    LATEX = "latex"
    OTHER = "other"


class Allergy(Base):
    __tablename__ = "allergies"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    allergen = Column(String(200), nullable=False)
    allergen_type = Column(String(50), nullable=True)
    drug_class = Column(String(100), nullable=True)
    ndc_code = Column(String(20), nullable=True)
    rxcui = Column(String(20), nullable=True)
    severity = Column(String(30), nullable=False, default="unknown")
    reaction = Column(Text, nullable=True)
    reaction_codes = Column(String(200), nullable=True)
    onset_date = Column(DateTime, nullable=True)
    resolution_date = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    source = Column(String(100), nullable=True)
    recorded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    notes = Column(Text, nullable=True)
    recorded_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=True)

    patient = relationship("Patient", back_populates="allergies")

    def is_life_threatening(self) -> bool:
        return self.severity in ["severe", "life-threatening"]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "patient_id": self.patient_id,
            "allergen": self.allergen,
            "allergen_type": self.allergen_type,
            "drug_class": self.drug_class,
            "severity": self.severity,
            "reaction": self.reaction,
            "is_active": self.is_active,
            "onset_date": str(self.onset_date) if self.onset_date else None,
            "recorded_at": self.recorded_at.isoformat()
        }

    def __repr__(self):
        return f"<Allergy id={self.id} patient_id={self.patient_id} allergen={self.allergen} severity={self.severity}>"


class AllergyCreate(BaseModel):
    patient_id: int
    allergen: str = Field(..., min_length=1, max_length=200)
    allergen_type: Optional[str] = None
    drug_class: Optional[str] = None
    ndc_code: Optional[str] = None
    rxcui: Optional[str] = None
    severity: str = "unknown"
    reaction: Optional[str] = None
    reaction_codes: Optional[str] = None
    onset_date: Optional[datetime] = None
    source: Optional[str] = None
    notes: Optional[str] = None


class AllergyUpdate(BaseModel):
    allergen: Optional[str] = None
    severity: Optional[str] = None
    reaction: Optional[str] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None


class AllergyResponse(BaseModel):
    id: int
    patient_id: int
    allergen: str
    allergen_type: Optional[str] = None
    severity: str
    reaction: Optional[str] = None
    is_active: bool
    recorded_at: datetime

    class Config:
        from_attributes = True
