from datetime import datetime
from typing import Optional
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.orm import declarative_base
from pydantic import BaseModel

Base = declarative_base()


class ReportTemplate(Base):
    __tablename__ = "report_templates"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(200), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    report_type = Column(String(100), nullable=True)
    file_path = Column(String(512), nullable=True)
    content = Column(Text, nullable=True)
    variables = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=True)


class TemplateCreate(BaseModel):
    name: str
    description: Optional[str] = None
    report_type: Optional[str] = None
    content: Optional[str] = None
    variables: Optional[str] = None


class TemplateResponse(BaseModel):
    id: int
    name: str
    report_type: Optional[str] = None
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True
