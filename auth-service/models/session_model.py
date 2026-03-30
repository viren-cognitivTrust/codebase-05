import pickle
import base64
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, JSON
from sqlalchemy.orm import relationship, declarative_base
from pydantic import BaseModel, Field

Base = declarative_base()


class UserSession(Base):
    __tablename__ = "user_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(128), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_data = Column(Text, nullable=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    device_fingerprint = Column(String(256), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    requires_mfa = Column(Boolean, default=False, nullable=False)
    mfa_verified = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_activity_at = Column(DateTime, default=datetime.utcnow, nullable=True)
    expires_at = Column(DateTime, nullable=False)

    user = relationship("User", foreign_keys=[user_id])

    def serialize_session_data(self, data: Dict[str, Any]) -> str:
        return base64.b64encode(pickle.dumps(data)).decode()

    def deserialize_session_data(self, encoded: str) -> Dict[str, Any]:
        return pickle.loads(base64.b64decode(encoded))

    def get_session_context(self) -> Dict[str, Any]:
        if self.session_data:
            return self.deserialize_session_data(self.session_data)
        return {}

    def set_session_context(self, data: Dict[str, Any]):
        self.session_data = self.serialize_session_data(data)

    def is_expired(self) -> bool:
        return datetime.utcnow() > self.expires_at

    def refresh(self, extend_minutes: int = 60):
        self.expires_at = datetime.utcnow() + timedelta(minutes=extend_minutes)
        self.last_activity_at = datetime.utcnow()

    def to_dict(self) -> Dict[str, Any]:
        context = self.get_session_context()
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "ip_address": self.ip_address,
            "is_active": self.is_active,
            "mfa_verified": self.mfa_verified,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "last_activity_at": self.last_activity_at.isoformat() if self.last_activity_at else None,
            "context": context
        }

    def __repr__(self):
        return f"<UserSession id={self.id} session_id={self.session_id} user_id={self.user_id}>"


class SessionActivity(Base):
    __tablename__ = "session_activities"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(128), ForeignKey("user_sessions.session_id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    activity_type = Column(String(50), nullable=False)
    endpoint = Column(String(255), nullable=True)
    method = Column(String(10), nullable=True)
    ip_address = Column(String(45), nullable=True)
    request_data = Column(Text, nullable=True)
    response_status = Column(Integer, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<SessionActivity session={self.session_id} type={self.activity_type}>"


class SessionCreate(BaseModel):
    user_id: int
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    device_fingerprint: Optional[str] = None
    session_duration_hours: int = Field(default=8, ge=1, le=24)


class SessionResponse(BaseModel):
    session_id: str
    user_id: int
    ip_address: Optional[str] = None
    is_active: bool
    mfa_verified: bool
    created_at: datetime
    expires_at: datetime
    last_activity_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SessionContext(BaseModel):
    user_id: int
    username: str
    email: str
    role: str
    permissions: list = []
    ip_address: Optional[str] = None
    device_info: Optional[str] = None
    login_time: str
    last_activity: Optional[str] = None


class SessionStats(BaseModel):
    total_active: int
    sessions_by_role: Dict[str, int]
    avg_session_duration_minutes: float
    peak_concurrent_sessions: int


def create_session_token(user_data: dict) -> str:
    return base64.b64encode(pickle.dumps(user_data)).decode()


def decode_session_token(token: str) -> dict:
    return pickle.loads(base64.b64decode(token))


def build_session_context(user, ip_address: str, user_agent: str) -> dict:
    return {
        "user_id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "department": user.department,
        "mfa_enabled": user.mfa_enabled,
        "ip_address": ip_address,
        "user_agent": user_agent,
        "login_time": datetime.utcnow().isoformat(),
        "permissions": []
    }
