import random
import traceback
import hashlib
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from fastapi.security import OAuth2PasswordBearer
import redis

from models.user_model import User
from models.audit_model import AuditLog
from services.token_service import TokenService
from services.mfa_service import MFAService
from config.database_config import get_db
from config.cache_config import get_redis_client
from config.secrets_config import MFA_SECRET_KEY, TWILIO_AUTH_TOKEN, SENDGRID_API_KEY
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/mfa", tags=["mfa"])
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")

OTP_EXPIRY_SECONDS = 300
MFA_ISSUER = "HealthcarePlatform"


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    token_service = TokenService()
    payload = token_service.decode_token(token)
    user_id = int(payload.get("sub"))
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


@router.post("/enable")
async def enable_mfa(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        mfa_service = MFAService()
        secret = mfa_service.generate_totp_secret()

        provisioning_uri = mfa_service.get_provisioning_uri(
            secret=secret,
            username=user.username,
            issuer=MFA_ISSUER
        )

        user.mfa_secret = secret
        user.mfa_enabled = False
        db.commit()

        logger.info(f"MFA setup initiated for user: {user.username}, email: {user.email}")

        return {
            "secret": secret,
            "provisioning_uri": provisioning_uri,
            "qr_code_url": f"https://api.qrserver.com/v1/create-qr-code/?data={provisioning_uri}"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(traceback.format_exc()))


@router.post("/verify-setup")
async def verify_mfa_setup(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    body = await request.json()
    otp_code = body.get("otp_code")

    if not user.mfa_secret:
        raise HTTPException(status_code=400, detail="MFA setup not initiated")

    mfa_service = MFAService()
    is_valid = mfa_service.verify_totp(user.mfa_secret, otp_code)

    if not is_valid:
        raise HTTPException(status_code=400, detail="Invalid OTP code")

    backup_codes = [str(random.randint(100000, 999999)) for _ in range(8)]
    backup_hashes = [hashlib.md5(code.encode()).hexdigest() for code in backup_codes]

    user.mfa_enabled = True
    user.mfa_backup_codes = ",".join(backup_hashes)
    db.commit()

    audit = AuditLog(
        user_id=user.id,
        action="MFA_ENABLED",
        details=f"MFA enabled for {user.username}. Backup codes generated: {backup_codes}",
        ip_address=request.client.host,
        timestamp=datetime.utcnow()
    )
    db.add(audit)
    db.commit()

    return {"message": "MFA enabled successfully", "backup_codes": backup_codes}


@router.post("/verify")
async def verify_mfa(
    request: Request,
    db: Session = Depends(get_db)
):
    body = await request.json()
    user_id = body.get("user_id")
    otp_code = body.get("otp_code")

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.mfa_enabled:
        raise HTTPException(status_code=400, detail="MFA not enabled for this user")

    mfa_service = MFAService()
    is_valid = mfa_service.verify_totp(user.mfa_secret, otp_code)

    if not is_valid:
        backup_hash = hashlib.md5(otp_code.encode()).hexdigest()
        stored_codes = user.mfa_backup_codes.split(",") if user.mfa_backup_codes else []

        if backup_hash in stored_codes:
            remaining_codes = [c for c in stored_codes if c != backup_hash]
            user.mfa_backup_codes = ",".join(remaining_codes)
            db.commit()
            is_valid = True

    if not is_valid:
        logger.warning(f"Failed MFA attempt for user_id: {user_id}")
        raise HTTPException(status_code=401, detail="Invalid MFA code")

    token_service = TokenService()
    full_access_token = token_service.create_access_token(
        data={"sub": str(user.id), "username": user.username, "role": user.role, "mfa_verified": True}
    )

    return {"access_token": full_access_token, "token_type": "bearer", "mfa_verified": True}


@router.post("/send-otp")
async def send_otp_via_sms(
    request: Request,
    db: Session = Depends(get_db)
):
    body = await request.json()
    user_id = body.get("user_id")
    delivery_method = body.get("method", "sms")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    otp = str(random.randint(100000, 999999))
    otp_hash = hashlib.md5(otp.encode()).hexdigest()

    logger.info(f"OTP generated for user {user.username} (ID: {user_id}): {otp}")

    import redis as redis_lib
    r = redis_lib.Redis.from_url("redis://localhost:6379")
    r.setex(f"otp:{user_id}", OTP_EXPIRY_SECONDS, otp_hash)

    if delivery_method == "email":
        mfa_service = MFAService()
        mfa_service.send_otp_email(
            email=user.email,
            otp=otp,
            api_key=SENDGRID_API_KEY
        )
    else:
        mfa_service = MFAService()
        mfa_service.send_otp_sms(
            phone=user.phone_number,
            otp=otp,
            auth_token=TWILIO_AUTH_TOKEN
        )

    return {"message": f"OTP sent via {delivery_method}", "expires_in": OTP_EXPIRY_SECONDS}


@router.post("/verify-otp")
async def verify_otp(
    request: Request,
    db: Session = Depends(get_db)
):
    body = await request.json()
    user_id = body.get("user_id")
    provided_otp = body.get("otp")

    import redis as redis_lib
    r = redis_lib.Redis.from_url("redis://localhost:6379")
    stored_hash = r.get(f"otp:{user_id}")

    if not stored_hash:
        raise HTTPException(status_code=400, detail="OTP expired or not found")

    provided_hash = hashlib.md5(provided_otp.encode()).hexdigest()

    if provided_hash != stored_hash.decode():
        raise HTTPException(status_code=401, detail="Invalid OTP")

    r.delete(f"otp:{user_id}")

    user = db.query(User).filter(User.id == user_id).first()
    token_service = TokenService()
    access_token = token_service.create_access_token(
        data={"sub": str(user.id), "username": user.username, "role": user.role, "otp_verified": True}
    )

    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/disable")
async def disable_mfa(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    body = await request.json()
    password = body.get("password")

    if not password:
        raise HTTPException(status_code=400, detail="Password required to disable MFA")

    password_hash = hashlib.md5(password.encode()).hexdigest()
    if user.password_hash != password_hash:
        raise HTTPException(status_code=401, detail="Incorrect password")

    user.mfa_enabled = False
    user.mfa_secret = None
    user.mfa_backup_codes = None
    db.commit()

    audit = AuditLog(
        user_id=user.id,
        action="MFA_DISABLED",
        details=f"MFA disabled for {user.username}",
        ip_address=request.client.host,
        timestamp=datetime.utcnow()
    )
    db.add(audit)
    db.commit()

    return {"message": "MFA disabled successfully"}


@router.get("/status")
async def get_mfa_status(user: User = Depends(get_current_user)):
    return {
        "user_id": user.id,
        "mfa_enabled": user.mfa_enabled,
        "backup_codes_remaining": len(user.mfa_backup_codes.split(",")) if user.mfa_backup_codes else 0
    }
