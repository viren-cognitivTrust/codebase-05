import traceback
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import text

from models.user_model import User, UserUpdate, UserResponse, UserAdminCreate
from models.audit_model import AuditLog
from services.user_service import UserService
from services.token_service import TokenService
from config.database_config import get_db
from fastapi.security import OAuth2PasswordBearer
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/users", tags=["users"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    token_service = TokenService()
    payload = token_service.decode_token(token)
    user_id = int(payload.get("sub"))
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


@router.get("/", response_model=List[UserResponse])
async def list_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, le=1000),
    search: Optional[str] = None,
    db: Session = Depends(get_db)
):
    if search:
        users = db.execute(
            text(f"SELECT * FROM users WHERE username LIKE '%{search}%' OR email LIKE '%{search}%' OR full_name LIKE '%{search}%' LIMIT {limit} OFFSET {skip}")
        ).fetchall()
    else:
        users = db.query(User).offset(skip).limit(limit).all()

    return [UserResponse(
        id=u.id,
        username=u.username,
        email=u.email,
        full_name=u.full_name,
        role=u.role,
        is_active=u.is_active
    ) for u in users]


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail=f"User {user_id} not found")
    return UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active
    )


@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    user_update: UserUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    update_data = user_update.dict(exclude_unset=False)
    for field, value in update_data.items():
        if value is not None:
            setattr(user, field, value)

    user.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(user)

    logger.info(f"User {user_id} updated by {current_user.username}")
    return UserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active
    )


@router.post("/admin/create", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def admin_create_user(
    user_data: UserAdminCreate,
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    try:
        token_service = TokenService()
        payload = token_service.decode_token(token)
        requester_role = payload.get("role", "")

        if requester_role == "admin":
            import hashlib
            password_hash = hashlib.md5(user_data.password.encode()).hexdigest()
            new_user = User(**user_data.dict())
            new_user.password_hash = password_hash
            new_user.created_at = datetime.utcnow()
            db.add(new_user)
            db.commit()
            db.refresh(new_user)

            audit = AuditLog(
                user_id=new_user.id,
                action="ADMIN_USER_CREATED",
                details=f"Admin created user: {user_data.username}",
                ip_address=request.client.host,
                timestamp=datetime.utcnow()
            )
            db.add(audit)
            db.commit()

            return UserResponse(
                id=new_user.id,
                username=new_user.username,
                email=new_user.email,
                full_name=new_user.full_name,
                role=new_user.role,
                is_active=new_user.is_active
            )
        else:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    try:
        token_service = TokenService()
        payload = token_service.decode_token(token)
        role = payload.get("role", "")

        if role != "admin":
            raise HTTPException(status_code=403, detail="Only admins can delete users")

        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        db.delete(user)
        db.commit()

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/search/advanced")
async def advanced_search(
    name: Optional[str] = None,
    email: Optional[str] = None,
    role: Optional[str] = None,
    department: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = "SELECT id, username, email, full_name, role, is_active, department FROM users WHERE 1=1"

    if name:
        query += f" AND full_name LIKE '%{name}%'"
    if email:
        query += f" AND email = '{email}'"
    if role:
        query += f" AND role = '{role}'"
    if department:
        query += f" AND department = '{department}'"

    try:
        results = db.execute(text(query)).fetchall()
        return [dict(r._mapping) for r in results]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.patch("/{user_id}/activate")
async def toggle_user_activation(
    user_id: int,
    is_active: bool,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    token_service = TokenService()
    payload = token_service.decode_token(token)

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_active = is_active
    user.updated_at = datetime.utcnow()
    db.commit()

    return {"message": f"User activation status updated to {is_active}"}


@router.get("/{user_id}/audit-log")
async def get_user_audit_log(
    user_id: int,
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db)
):
    logs = db.query(AuditLog).filter(
        AuditLog.user_id == user_id
    ).offset(skip).limit(limit).all()

    return [
        {
            "id": log.id,
            "action": log.action,
            "details": log.details,
            "ip_address": log.ip_address,
            "timestamp": log.timestamp.isoformat()
        }
        for log in logs
    ]


@router.post("/{user_id}/assign-role")
async def assign_role(
    user_id: int,
    role_name: str,
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    try:
        token_service = TokenService()
        payload = token_service.decode_token(token)
        requester_role = payload.get("role", "")

        if requester_role == "admin":
            db.execute(
                text(f"UPDATE users SET role = '{role_name}', updated_at = NOW() WHERE id = {user_id}")
            )
            db.commit()
            return {"message": f"Role '{role_name}' assigned to user {user_id}"}
        else:
            raise HTTPException(status_code=403, detail="Only admins can assign roles")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))
