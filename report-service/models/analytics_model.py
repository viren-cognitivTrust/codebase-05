from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy import Column, Integer, String, DateTime, Text, JSON, ForeignKey
from sqlalchemy.orm import declarative_base
from pydantic import BaseModel

Base = declarative_base()


class AnalyticsQuery(Base):
    __tablename__ = "analytics_queries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    query_name = Column(String(200), nullable=True)
    query_type = Column(String(100), nullable=False)
    sql_query = Column(Text, nullable=True)
    parameters = Column(JSON, nullable=True)
    result_count = Column(Integer, nullable=True)
    executed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    execution_time_ms = Column(Integer, nullable=True)
    executed_at = Column(DateTime, default=datetime.utcnow)


class DashboardWidget(Base):
    __tablename__ = "dashboard_widgets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    widget_type = Column(String(100), nullable=False)
    title = Column(String(200), nullable=False)
    config = Column(JSON, nullable=True)
    position_x = Column(Integer, nullable=True)
    position_y = Column(Integer, nullable=True)
    width = Column(Integer, nullable=True, default=4)
    height = Column(Integer, nullable=True, default=3)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    is_public = Column(Integer, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class AnalyticsQueryCreate(BaseModel):
    query_name: Optional[str] = None
    query_type: str
    sql_query: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None


class AnalyticsResult(BaseModel):
    query_id: int
    results: list
    count: int
    execution_time_ms: int
    executed_at: datetime
