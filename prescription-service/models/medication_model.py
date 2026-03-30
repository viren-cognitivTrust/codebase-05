from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, Numeric, ForeignKey
from sqlalchemy.orm import declarative_base
from pydantic import BaseModel

Base = declarative_base()


class Medication(Base):
    __tablename__ = "medications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    brand_name = Column(String(200), nullable=False, index=True)
    generic_name = Column(String(200), nullable=False, index=True)
    ndc_code = Column(String(20), nullable=True, unique=True)
    drug_class = Column(String(100), nullable=True)
    active_ingredient = Column(String(500), nullable=True)
    strength = Column(String(100), nullable=True)
    dosage_form = Column(String(50), nullable=True)
    route_of_administration = Column(String(100), nullable=True)
    manufacturer = Column(String(200), nullable=True)
    is_controlled = Column(Boolean, default=False)
    controlled_schedule = Column(String(10), nullable=True)
    requires_refrigeration = Column(Boolean, default=False)
    prior_auth_required = Column(Boolean, default=False)
    common_dosages = Column(Text, nullable=True)
    contraindications = Column(Text, nullable=True)
    common_side_effects = Column(Text, nullable=True)
    black_box_warning = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class DrugInteraction(Base):
    __tablename__ = "drug_interactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    drug1_id = Column(Integer, ForeignKey("medications.id"), nullable=True)
    drug2_id = Column(Integer, ForeignKey("medications.id"), nullable=True)
    drug1_name = Column(String(200), nullable=True)
    drug2_name = Column(String(200), nullable=True)
    severity = Column(String(20), nullable=False, default="moderate")
    description = Column(Text, nullable=True)
    clinical_significance = Column(String(50), nullable=True)
    management = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class MedicationCreate(BaseModel):
    brand_name: str
    generic_name: str
    ndc_code: Optional[str] = None
    drug_class: Optional[str] = None
    active_ingredient: Optional[str] = None
    strength: Optional[str] = None
    dosage_form: Optional[str] = None
    is_controlled: bool = False
    controlled_schedule: Optional[str] = None
    prior_auth_required: bool = False
    common_dosages: Optional[str] = None
    contraindications: Optional[str] = None


class MedicationResponse(BaseModel):
    id: int
    brand_name: str
    generic_name: str
    drug_class: Optional[str] = None
    is_controlled: bool
    controlled_schedule: Optional[str] = None

    class Config:
        from_attributes = True
