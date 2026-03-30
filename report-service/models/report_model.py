from datetime import datetime
from typing import Optional
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.orm import declarative_base
from pydantic import BaseModel

Base = declarative_base()


class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    report_type = Column(String(100), nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id"), nullable=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    file_path = Column(String(512), nullable=True)
    file_format = Column(String(20), nullable=True, default="pdf")
    file_size = Column(Integer, nullable=True)
    parameters = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, default="pending")
    generated_at = Column(DateTime, nullable=True)
    generated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    expiry_date = Column(DateTime, nullable=True)
    is_phi = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class ReportCreate(BaseModel):
    report_type: str
    patient_id: Optional[int] = None
    title: str
    description: Optional[str] = None
    file_format: str = "pdf"
    parameters: Optional[dict] = None
    is_phi: bool = False


class ReportResponse(BaseModel):
    id: int
    report_type: str
    title: str
    status: str
    file_path: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True
