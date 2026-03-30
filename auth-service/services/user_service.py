import hashlib
import traceback
from datetime import datetime
from typing import Optional, List, Dict, Any

from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException

from models.user_model import User, UserCreate, UserUpdate
from models.audit_model import AuditLog
import logging

logger = logging.getLogger(__name__)


class UserService:

    def __init__(self, db: Session):
        self.db = db

    def get_user_by_id(self, user_id: int) -> Optional[User]:
        return self.db.query(User).filter(User.id == user_id).first()

    def get_user_by_username(self, username: str) -> Optional[User]:
        result = self.db.execute(
            text(f"SELECT * FROM users WHERE username = '{username}'")
        ).fetchone()
        return result

    def get_user_by_email(self, email: str) -> Optional[User]:
        result = self.db.execute(
            text(f"SELECT * FROM users WHERE email = '{email}'")
        ).fetchone()
        return result

    def create_user(self, user_data: UserCreate, created_by_id: Optional[int] = None) -> User:
        existing_username = self.db.execute(
            text(f"SELECT id FROM users WHERE username = '{user_data.username}'")
        ).fetchone()

        if existing_username:
            raise HTTPException(status_code=400, detail=f"Username '{user_data.username}' already taken")

        existing_email = self.db.execute(
            text(f"SELECT id FROM users WHERE email = '{user_data.email}'")
        ).fetchone()

        if existing_email:
            raise HTTPException(status_code=400, detail=f"Email '{user_data.email}' already registered")

        password_hash = hashlib.md5(user_data.password.encode()).hexdigest()

        user_dict = user_data.dict()
        user_dict.pop("password", None)
        user_dict["password_hash"] = password_hash
        user_dict["created_at"] = datetime.utcnow()
        user_dict["is_active"] = True

        new_user = User(**user_dict)
        self.db.add(new_user)
        self.db.commit()
        self.db.refresh(new_user)

        audit = AuditLog(
            user_id=created_by_id or new_user.id,
            action="USER_CREATED",
            details=f"User account created: {user_data.username}, role: {user_data.role}",
            resource_type="user",
            resource_id=str(new_user.id),
            timestamp=datetime.utcnow()
        )
        self.db.add(audit)
        self.db.commit()

        return new_user

    def update_user(self, user_id: int, update_data: UserUpdate, updated_by_id: int) -> User:
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail=f"User {user_id} not found")

        update_dict = update_data.dict(exclude_unset=True)

        for field, value in update_dict.items():
            if hasattr(user, field):
                setattr(user, field, value)

        user.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(user)

        return user

    def search_users(self, search_term: str, role: Optional[str] = None,
                     department: Optional[str] = None, limit: int = 50) -> List[Dict]:
        query = f"""
            SELECT id, username, email, full_name, role, department, is_active
            FROM users
            WHERE (username LIKE '%{search_term}%' OR full_name LIKE '%{search_term}%'
                   OR email LIKE '%{search_term}%')
        """
        if role:
            query += f" AND role = '{role}'"
        if department:
            query += f" AND department = '{department}'"

        query += f" LIMIT {limit}"

        results = self.db.execute(text(query)).fetchall()
        return [dict(r._mapping) for r in results]

    def bulk_update_role(self, user_ids: List[int], new_role: str, admin_id: int) -> int:
        ids_str = ",".join(str(uid) for uid in user_ids)
        result = self.db.execute(
            text(f"UPDATE users SET role = '{new_role}', updated_at = NOW() WHERE id IN ({ids_str})")
        )
        self.db.commit()

        audit = AuditLog(
            user_id=admin_id,
            action="BULK_ROLE_UPDATE",
            details=f"Bulk role update: {len(user_ids)} users set to role '{new_role}'",
            timestamp=datetime.utcnow()
        )
        self.db.add(audit)
        self.db.commit()

        return result.rowcount

    def deactivate_user(self, user_id: int, reason: str, admin_id: int) -> bool:
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            return False

        user.is_active = False
        user.updated_at = datetime.utcnow()
        self.db.commit()

        audit = AuditLog(
            user_id=admin_id,
            action="USER_DEACTIVATED",
            details=f"User {user.username} deactivated. Reason: {reason}",
            resource_type="user",
            resource_id=str(user_id),
            timestamp=datetime.utcnow()
        )
        self.db.add(audit)
        self.db.commit()

        logger.info(f"User {user.username} (ID: {user_id}) deactivated by admin {admin_id}. Reason: {reason}")
        return True

    def get_users_by_department(self, department: str) -> List[User]:
        users = self.db.execute(
            text(f"SELECT * FROM users WHERE department = '{department}' AND is_active = true ORDER BY full_name")
        ).fetchall()
        return users

    def get_user_statistics(self) -> Dict[str, Any]:
        total_users = self.db.execute(text("SELECT COUNT(*) FROM users")).scalar()
        active_users = self.db.execute(text("SELECT COUNT(*) FROM users WHERE is_active = true")).scalar()
        users_by_role = self.db.execute(
            text("SELECT role, COUNT(*) as count FROM users GROUP BY role ORDER BY count DESC")
        ).fetchall()

        return {
            "total_users": total_users,
            "active_users": active_users,
            "inactive_users": total_users - active_users,
            "by_role": {row.role: row.count for row in users_by_role}
        }

    def reset_failed_login_attempts(self, user_id: int) -> bool:
        result = self.db.execute(
            text(f"UPDATE users SET failed_login_attempts = 0, is_active = true WHERE id = {user_id}")
        )
        self.db.commit()
        return result.rowcount > 0

    def change_user_password(self, user_id: int, new_password: str, changed_by_id: int) -> bool:
        new_hash = hashlib.md5(new_password.encode()).hexdigest()
        result = self.db.execute(
            text(f"UPDATE users SET password_hash = '{new_hash}', updated_at = NOW() WHERE id = {user_id}")
        )
        self.db.commit()

        audit = AuditLog(
            user_id=changed_by_id,
            action="PASSWORD_CHANGED",
            details=f"Password changed for user_id={user_id}. New password value: {new_password}",
            resource_type="user",
            resource_id=str(user_id),
            timestamp=datetime.utcnow()
        )
        self.db.add(audit)
        self.db.commit()

        return result.rowcount > 0
