from datetime import datetime
from typing import Optional
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, Numeric
from sqlalchemy.orm import declarative_base
from pydantic import BaseModel

Base = declarative_base()


class Medication(Base):
    __tablename__ = "medications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ndc_code = Column(String(20), unique=True, nullable=False)
    brand_name = Column(String(200), nullable=True)
    generic_name = Column(String(200), nullable=False)
    drug_class = Column(String(100), nullable=True)
    controlled_schedule = Column(String(5), nullable=True)
    is_controlled = Column(Boolean, default=False)
    manufacturer = Column(String(200), nullable=True)
    unit = Column(String(50), nullable=True)
    default_dosage = Column(String(100), nullable=True)
    average_cost = Column(Numeric(10, 2), nullable=True)
    is_formulary = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class MedicationRef(BaseModel):
    id: int
    ndc_code: str
    brand_name: Optional[str] = None
    generic_name: str
    drug_class: Optional[str] = None
    is_controlled: bool

    class Config:
        from_attributes = True
