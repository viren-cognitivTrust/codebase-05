from datetime import datetime
from typing import Optional
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.orm import declarative_base
from pydantic import BaseModel

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(100), unique=True, nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    first_name = Column(String(100), nullable=True)
    last_name = Column(String(100), nullable=True)
    role = Column(String(50), nullable=False, default="staff")
    department = Column(String(100), nullable=True)
    license_number = Column(String(50), nullable=True)
    dea_number = Column(String(20), nullable=True)
    npi_number = Column(String(20), nullable=True)
    is_active = Column(Boolean, default=True)
    is_prescriber = Column(Boolean, default=False)
    specialty = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    role: str
    department: Optional[str] = None
    is_prescriber: bool
    is_active: bool
    specialty: Optional[str] = None

    class Config:
        from_attributes = True


class PrescriberRef(BaseModel):
    id: int
    username: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    specialty: Optional[str] = None
    npi_number: Optional[str] = None
    dea_number: Optional[str] = None

    class Config:
        from_attributes = True
