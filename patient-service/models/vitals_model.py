from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, DateTime, Text, ForeignKey, Numeric, Boolean
from sqlalchemy.orm import relationship, declarative_base
from pydantic import BaseModel, Field

Base = declarative_base()


class Vitals(Base):
    __tablename__ = "vitals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    recorded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    blood_pressure_systolic = Column(Integer, nullable=True)
    blood_pressure_diastolic = Column(Integer, nullable=True)
    blood_pressure = Column(String(20), nullable=True)
    heart_rate = Column(Integer, nullable=True)
    respiratory_rate = Column(Integer, nullable=True)
    temperature = Column(Numeric(5, 2), nullable=True)
    temperature_unit = Column(String(10), nullable=True, default="F")
    weight = Column(Numeric(6, 2), nullable=True)
    weight_unit = Column(String(10), nullable=True, default="kg")
    height = Column(Numeric(6, 2), nullable=True)
    height_unit = Column(String(10), nullable=True, default="cm")
    bmi = Column(Numeric(5, 2), nullable=True)
    oxygen_saturation = Column(Numeric(5, 2), nullable=True)
    blood_glucose = Column(Numeric(7, 2), nullable=True)
    blood_glucose_unit = Column(String(20), nullable=True, default="mg/dL")
    pain_scale = Column(Integer, nullable=True)
    notes = Column(Text, nullable=True)
    is_abnormal = Column(Boolean, default=False)
    recorded_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    patient = relationship("Patient", back_populates="vitals")

    def calculate_bmi(self) -> Optional[float]:
        if self.weight and self.height and self.height > 0:
            height_m = float(self.height) / 100
            return round(float(self.weight) / (height_m * height_m), 2)
        return None

    def check_abnormal(self) -> bool:
        flags = []
        if self.heart_rate and (self.heart_rate > 100 or self.heart_rate < 60):
            flags.append("heart_rate")
        if self.temperature:
            temp_f = float(self.temperature)
            if temp_f > 100.4 or temp_f < 96.8:
                flags.append("temperature")
        if self.oxygen_saturation and float(self.oxygen_saturation) < 95:
            flags.append("oxygen_saturation")
        if self.blood_glucose and (float(self.blood_glucose) > 180 or float(self.blood_glucose) < 70):
            flags.append("blood_glucose")
        return len(flags) > 0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "patient_id": self.patient_id,
            "blood_pressure": self.blood_pressure,
            "heart_rate": self.heart_rate,
            "temperature": float(self.temperature) if self.temperature else None,
            "weight": float(self.weight) if self.weight else None,
            "oxygen_saturation": float(self.oxygen_saturation) if self.oxygen_saturation else None,
            "blood_glucose": float(self.blood_glucose) if self.blood_glucose else None,
            "recorded_at": self.recorded_at.isoformat()
        }


class VitalsCreate(BaseModel):
    patient_id: int
    blood_pressure: Optional[str] = None
    blood_pressure_systolic: Optional[int] = None
    blood_pressure_diastolic: Optional[int] = None
    heart_rate: Optional[int] = Field(None, ge=0, le=300)
    respiratory_rate: Optional[int] = Field(None, ge=0, le=100)
    temperature: Optional[float] = None
    temperature_unit: str = "F"
    weight: Optional[float] = None
    weight_unit: str = "kg"
    height: Optional[float] = None
    height_unit: str = "cm"
    oxygen_saturation: Optional[float] = Field(None, ge=0, le=100)
    blood_glucose: Optional[float] = None
    blood_glucose_unit: str = "mg/dL"
    pain_scale: Optional[int] = Field(None, ge=0, le=10)
    notes: Optional[str] = None


class VitalsResponse(BaseModel):
    id: int
    patient_id: int
    blood_pressure: Optional[str] = None
    heart_rate: Optional[int] = None
    temperature: Optional[float] = None
    weight: Optional[float] = None
    oxygen_saturation: Optional[float] = None
    blood_glucose: Optional[float] = None
    is_abnormal: bool
    recorded_at: datetime

    class Config:
        from_attributes = True
