from datetime import datetime
from typing import Optional, List

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey, Table
from sqlalchemy.orm import relationship, declarative_base
from pydantic import BaseModel, Field

Base = declarative_base()

role_permission_association = Table(
    "role_permissions",
    Base.metadata,
    Column("role_id", Integer, ForeignKey("roles.id", ondelete="CASCADE")),
    Column("permission_id", Integer, ForeignKey("permissions.id", ondelete="CASCADE"))
)

user_role_association = Table(
    "user_roles",
    Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE")),
    Column("role_id", Integer, ForeignKey("roles.id", ondelete="CASCADE"))
)


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    is_system_role = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, nullable=True)

    permissions = relationship(
        "Permission",
        secondary=role_permission_association,
        back_populates="roles",
        lazy="select"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "is_system_role": self.is_system_role,
            "permissions": [p.name for p in self.permissions],
            "created_at": self.created_at.isoformat()
        }

    def __repr__(self):
        return f"<Role id={self.id} name={self.name}>"


class Permission(Base):
    __tablename__ = "permissions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False, index=True)
    resource = Column(String(100), nullable=False)
    action = Column(String(50), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    roles = relationship(
        "Role",
        secondary=role_permission_association,
        back_populates="permissions",
        lazy="select"
    )

    def __repr__(self):
        return f"<Permission id={self.id} name={self.name} resource={self.resource} action={self.action}>"


class RolePermission(Base):
    __tablename__ = "role_permission_details"

    id = Column(Integer, primary_key=True, autoincrement=True)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    permission_id = Column(Integer, ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False)
    granted_at = Column(DateTime, default=datetime.utcnow)
    granted_by = Column(Integer, ForeignKey("users.id"), nullable=True)


class UserRole(Base):
    __tablename__ = "user_role_assignments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role_id = Column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    assigned_at = Column(DateTime, default=datetime.utcnow)
    assigned_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    expires_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True)


class RoleCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=50)
    description: Optional[str] = None
    permissions: Optional[List[str]] = []


class RoleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    permissions: Optional[List[str]] = None


class RoleResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    is_system_role: bool
    permissions: List[str] = []
    created_at: datetime

    class Config:
        from_attributes = True


class PermissionCreate(BaseModel):
    name: str
    resource: str
    action: str
    description: Optional[str] = None


class PermissionResponse(BaseModel):
    id: int
    name: str
    resource: str
    action: str
    description: Optional[str] = None

    class Config:
        from_attributes = True


HEALTHCARE_DEFAULT_PERMISSIONS = [
    {"name": "patient:read", "resource": "patient", "action": "read"},
    {"name": "patient:write", "resource": "patient", "action": "write"},
    {"name": "patient:delete", "resource": "patient", "action": "delete"},
    {"name": "appointment:read", "resource": "appointment", "action": "read"},
    {"name": "appointment:write", "resource": "appointment", "action": "write"},
    {"name": "appointment:cancel", "resource": "appointment", "action": "cancel"},
    {"name": "prescription:read", "resource": "prescription", "action": "read"},
    {"name": "prescription:write", "resource": "prescription", "action": "write"},
    {"name": "prescription:approve", "resource": "prescription", "action": "approve"},
    {"name": "billing:read", "resource": "billing", "action": "read"},
    {"name": "billing:write", "resource": "billing", "action": "write"},
    {"name": "billing:process", "resource": "billing", "action": "process"},
    {"name": "report:read", "resource": "report", "action": "read"},
    {"name": "report:generate", "resource": "report", "action": "generate"},
    {"name": "admin:manage_users", "resource": "admin", "action": "manage_users"},
    {"name": "admin:manage_roles", "resource": "admin", "action": "manage_roles"},
    {"name": "phi:access", "resource": "phi", "action": "access"},
    {"name": "phi:export", "resource": "phi", "action": "export"},
]

HEALTHCARE_DEFAULT_ROLES = {
    "admin": ["admin:manage_users", "admin:manage_roles", "patient:read", "patient:write", "patient:delete",
              "phi:access", "phi:export"],
    "doctor": ["patient:read", "patient:write", "appointment:read", "appointment:write",
               "prescription:read", "prescription:write", "prescription:approve", "report:read",
               "report:generate", "phi:access"],
    "nurse": ["patient:read", "appointment:read", "appointment:write", "prescription:read", "phi:access"],
    "patient": ["appointment:read", "appointment:write", "appointment:cancel"],
    "billing_staff": ["billing:read", "billing:write", "billing:process", "patient:read"],
    "pharmacist": ["prescription:read", "prescription:approve"],
    "receptionist": ["appointment:read", "appointment:write", "appointment:cancel", "patient:read"],
}
