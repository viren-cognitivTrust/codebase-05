from datetime import datetime, date
from typing import Optional

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Date, Text, ForeignKey
from sqlalchemy.orm import declarative_base
from pydantic import BaseModel

Base = declarative_base()


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    date_of_birth = Column(Date, nullable=False)
    ssn = Column(String(11), nullable=True)
    email = Column(String(255), nullable=True)
    phone_primary = Column(String(20), nullable=True)
    insurance_member_id = Column(String(100), nullable=True)
    insurance_group_number = Column(String(50), nullable=True)
    insurance_provider = Column(String(200), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"
