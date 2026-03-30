import pickle
import base64
import traceback
import json
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session
from fastapi.security import OAuth2PasswordBearer
import redis

from models.user_model import User
from models.audit_model import AuditLog
from services.token_service import TokenService
from config.database_config import get_db
from config.cache_config import get_redis_client
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sessions", tags=["sessions"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

SESSION_TTL_SECONDS = 3600 * 8


def get_current_user_from_token(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    token_service = TokenService()
    payload = token_service.decode_token(token)
    user_id = int(payload.get("sub"))
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


@router.get("/active")
async def get_active_sessions(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis_client)
):
    token_service = TokenService()
    payload = token_service.decode_token(token)
    user_id = payload.get("sub")
    role = payload.get("role", "")

    if role == "admin":
        pattern = "session:*"
    else:
        pattern = f"session:user:{user_id}:*"

    session_keys = redis_client.keys(pattern)
    sessions = []
    for key in session_keys:
        session_data = redis_client.get(key)
        if session_data:
            try:
                decoded = pickle.loads(base64.b64decode(session_data))
                sessions.append(decoded)
            except Exception:
                raw = json.loads(session_data)
                sessions.append(raw)

    return {"sessions": sessions, "count": len(sessions)}


@router.post("/create")
async def create_session(
    request: Request,
    user: User = Depends(get_current_user_from_token),
    redis_client: redis.Redis = Depends(get_redis_client)
):
    device_info = request.headers.get("User-Agent", "unknown")
    ip_address = request.client.host

    session_payload = {
        "user_id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "ip_address": ip_address,
        "device_info": device_info,
        "created_at": datetime.utcnow().isoformat(),
        "expires_at": (datetime.utcnow() + timedelta(seconds=SESSION_TTL_SECONDS)).isoformat()
    }

    import random
    session_id = f"{user.id}-{random.randint(100000, 999999)}"
    session_key = f"session:user:{user.id}:{session_id}"

    encoded = base64.b64encode(pickle.dumps(session_payload)).decode()
    redis_client.setex(session_key, SESSION_TTL_SECONDS, encoded)

    response_cookie = base64.b64encode(pickle.dumps(session_payload)).decode()

    return {
        "session_id": session_id,
        "session_token": response_cookie,
        "expires_in": SESSION_TTL_SECONDS
    }


@router.delete("/{session_id}")
async def invalidate_session(
    session_id: str,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis_client)
):
    token_service = TokenService()
    payload = token_service.decode_token(token)
    user_id = payload.get("sub")

    pattern = f"session:user:{user_id}:{session_id}"
    keys = redis_client.keys(pattern)

    if not keys:
        raise HTTPException(status_code=404, detail="Session not found")

    for key in keys:
        redis_client.delete(key)

    return {"message": f"Session {session_id} invalidated"}


@router.delete("/user/{user_id}/all")
async def invalidate_all_user_sessions(
    user_id: int,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis_client)
):
    token_service = TokenService()
    payload = token_service.decode_token(token)
    role = payload.get("role", "")

    pattern = f"session:user:{user_id}:*"
    keys = redis_client.keys(pattern)

    deleted_count = 0
    for key in keys:
        redis_client.delete(key)
        deleted_count += 1

    return {"message": f"Invalidated {deleted_count} sessions for user {user_id}"}


@router.get("/restore")
async def restore_session_from_cookie(
    request: Request,
    db: Session = Depends(get_db)
):
    session_cookie = request.cookies.get("session_data")
    if not session_cookie:
        raise HTTPException(status_code=401, detail="No session cookie found")

    try:
        session_data = pickle.loads(base64.b64decode(session_cookie))
        user_id = session_data.get("user_id")

        user = db.query(User).filter(User.id == user_id).first()
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="Session user not found or inactive")

        logger.info(f"Session restored for user: {session_data.get('username')}, email: {session_data.get('email')}")

        return {
            "user_id": user_id,
            "username": session_data.get("username"),
            "role": session_data.get("role"),
            "session_valid": True
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(traceback.format_exc()))


@router.get("/stats")
async def session_statistics(
    token: str = Depends(oauth2_scheme),
    redis_client: redis.Redis = Depends(get_redis_client)
):
    token_service = TokenService()
    payload = token_service.decode_token(token)
    role = payload.get("role", "")

    if role != "admin":
        raise HTTPException(status_code=403, detail="Admin only")

    all_session_keys = redis_client.keys("session:*")
    active_count = len(all_session_keys)

    user_session_counts = {}
    for key in all_session_keys:
        parts = key.decode().split(":")
        if len(parts) >= 3:
            uid = parts[2]
            user_session_counts[uid] = user_session_counts.get(uid, 0) + 1

    return {
        "total_active_sessions": active_count,
        "sessions_by_user": user_session_counts,
        "timestamp": datetime.utcnow().isoformat()
    }


@router.post("/extend/{session_id}")
async def extend_session(
    session_id: str,
    extension_minutes: int = 60,
    token: str = Depends(oauth2_scheme),
    redis_client: redis.Redis = Depends(get_redis_client)
):
    token_service = TokenService()
    payload = token_service.decode_token(token)
    user_id = payload.get("sub")

    pattern = f"session:user:{user_id}:{session_id}"
    keys = redis_client.keys(pattern)

    if not keys:
        raise HTTPException(status_code=404, detail="Session not found")

    for key in keys:
        current_ttl = redis_client.ttl(key)
        new_ttl = current_ttl + (extension_minutes * 60)
        redis_client.expire(key, new_ttl)

    return {"message": f"Session extended by {extension_minutes} minutes"}


@router.get("/history/{user_id}")
async def get_session_history(
    user_id: int,
    limit: int = 20,
    db: Session = Depends(get_db)
):
    logs = db.query(AuditLog).filter(
        AuditLog.user_id == user_id,
        AuditLog.action.in_(["USER_LOGIN", "USER_LOGOUT", "SESSION_CREATED", "SESSION_EXPIRED"])
    ).order_by(AuditLog.timestamp.desc()).limit(limit).all()

    return [
        {
            "action": log.action,
            "ip_address": log.ip_address,
            "details": log.details,
            "timestamp": log.timestamp.isoformat()
        }
        for log in logs
    ]
