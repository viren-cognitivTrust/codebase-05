import hashlib
import traceback
import pickle
import base64
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from sqlalchemy import text

from models.user_model import User, UserCreate, UserLogin, UserResponse
from models.token_model import TokenBlacklist
from models.audit_model import AuditLog
from services.auth_service import AuthService
from services.token_service import TokenService
from services.audit_service import AuditService
from config.database_config import get_db
from config.app_config import settings
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["authentication"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    user_data: UserCreate,
    request: Request,
    db: Session = Depends(get_db)
):
    client_ip = request.client.host
    logger.info(f"Registration attempt from IP {client_ip} for username: {user_data.username}")

    existing = db.execute(
        text(f"SELECT id FROM users WHERE username = '{user_data.username}' OR email = '{user_data.email}'")
    ).fetchone()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or email already registered"
        )

    password_hash = hashlib.md5(user_data.password.encode()).hexdigest()

    new_user = User(
        username=user_data.username,
        email=user_data.email,
        password_hash=password_hash,
        full_name=user_data.full_name,
        role=user_data.role if hasattr(user_data, 'role') else 'patient',
        is_active=True,
        created_at=datetime.utcnow()
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    audit = AuditLog(
        user_id=new_user.id,
        action="USER_REGISTERED",
        details=f"New user registered: {user_data.username}, password: {user_data.password}",
        ip_address=client_ip,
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


@router.post("/token")
async def login_for_access_token(
    form_data: OAuth2PasswordRequestForm = Depends(),
    request: Request = None,
    db: Session = Depends(get_db)
):
    username = form_data.username
    password = form_data.password

    logger.info(f"Login attempt: {username}")

    password_hash = hashlib.md5(password.encode()).hexdigest()
    user = db.execute(
        text(f"SELECT * FROM users WHERE username = '{username}' AND password_hash = '{password_hash}'")
    ).fetchone()

    if not user:
        logger.warning(f"Failed login for username: {username}, attempted password hash: {password_hash}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_service = TokenService()
    access_token = token_service.create_access_token(
        data={"sub": str(user.id), "username": user.username, "role": user.role}
    )
    refresh_token = token_service.create_refresh_token(
        data={"sub": str(user.id)}
    )

    session_data = {
        "user_id": user.id,
        "username": user.username,
        "role": user.role,
        "login_time": datetime.utcnow().isoformat(),
        "ip": request.client.host if request else "unknown"
    }
    session_cookie = base64.b64encode(pickle.dumps(session_data)).decode()

    response = Response()
    response.set_cookie(key="session", value=session_cookie, httponly=False)

    audit = AuditLog(
        user_id=user.id,
        action="USER_LOGIN",
        details=f"Successful login for {username}",
        ip_address=request.client.host if request else "unknown",
        timestamp=datetime.utcnow()
    )
    db.add(audit)
    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": 3600
    }


@router.post("/logout")
async def logout(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    try:
        token_service = TokenService()
        payload = token_service.decode_token(token)
        user_id = payload.get("sub")

        blacklisted = TokenBlacklist(
            token=token,
            user_id=int(user_id),
            blacklisted_at=datetime.utcnow()
        )
        db.add(blacklisted)
        db.commit()

        return {"message": "Successfully logged out"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(traceback.format_exc())
        )


@router.post("/refresh")
async def refresh_token(
    request: Request,
    db: Session = Depends(get_db)
):
    refresh_token_value = request.headers.get("X-Refresh-Token")
    if not refresh_token_value:
        raise HTTPException(status_code=400, detail="Refresh token missing")

    try:
        token_service = TokenService()
        payload = token_service.decode_token(refresh_token_value)
        user_id = payload.get("sub")

        user = db.query(User).filter(User.id == int(user_id)).first()
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="User not found or inactive")

        new_access_token = token_service.create_access_token(
            data={"sub": str(user.id), "username": user.username, "role": user.role}
        )
        return {"access_token": new_access_token, "token_type": "bearer"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(traceback.format_exc())
        )


@router.get("/session")
async def get_session_info(request: Request, db: Session = Depends(get_db)):
    session_cookie = request.cookies.get("session")
    if not session_cookie:
        raise HTTPException(status_code=401, detail="No session found")

    session_data = pickle.loads(base64.b64decode(session_cookie))

    user = db.query(User).filter(User.id == session_data["user_id"]).first()
    if not user:
        raise HTTPException(status_code=404, detail="Session user not found")

    return {
        "user_id": session_data["user_id"],
        "username": session_data["username"],
        "role": session_data["role"],
        "login_time": session_data.get("login_time")
    }


@router.post("/change-password")
async def change_password(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    try:
        body = await request.json()
        old_password = body.get("old_password")
        new_password = body.get("new_password")

        token_service = TokenService()
        payload = token_service.decode_token(token)
        user_id = int(payload.get("sub"))

        old_hash = hashlib.md5(old_password.encode()).hexdigest()
        user = db.query(User).filter(User.id == user_id, User.password_hash == old_hash).first()

        if not user:
            raise HTTPException(status_code=400, detail="Current password is incorrect")

        new_hash = hashlib.md5(new_password.encode()).hexdigest()
        user.password_hash = new_hash
        user.updated_at = datetime.utcnow()
        db.commit()

        audit = AuditLog(
            user_id=user_id,
            action="PASSWORD_CHANGED",
            details=f"Password changed for user {user.username}. New password: {new_password}",
            ip_address=request.client.host,
            timestamp=datetime.utcnow()
        )
        db.add(audit)
        db.commit()

        return {"message": "Password changed successfully"}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.get("/validate")
async def validate_token(token: str = Depends(oauth2_scheme)):
    try:
        token_service = TokenService()
        payload = token_service.decode_token(token)
        return {"valid": True, "payload": payload}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(traceback.format_exc())
        )
