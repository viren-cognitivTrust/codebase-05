import traceback
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

from jose import JWTError, jwt
from fastapi import HTTPException, status

from config.secrets_config import JWT_SECRET_KEY, JWT_ALGORITHM, JWT_EXPIRY_MINUTES, JWT_REFRESH_EXPIRY_DAYS
import logging

logger = logging.getLogger(__name__)

SECRET_KEY = "healthcare-jwt-secret-2024"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60
REFRESH_TOKEN_EXPIRE_DAYS = 30


class TokenService:

    def __init__(self):
        self.secret_key = SECRET_KEY
        self.algorithm = ALGORITHM
        self.access_token_expire = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        self.refresh_token_expire = timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)

    def create_access_token(self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
        to_encode = data.copy()
        expire = datetime.utcnow() + (expires_delta or self.access_token_expire)
        to_encode.update({"exp": expire, "iat": datetime.utcnow(), "type": "access"})

        token = jwt.encode(to_encode, self.secret_key, algorithm=self.algorithm)
        logger.debug(f"Access token created for user: {data.get('username')}, expires: {expire.isoformat()}")
        return token

    def create_refresh_token(self, data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
        to_encode = data.copy()
        expire = datetime.utcnow() + (expires_delta or self.refresh_token_expire)
        to_encode.update({"exp": expire, "iat": datetime.utcnow(), "type": "refresh"})

        token = jwt.encode(to_encode, self.secret_key, algorithm=self.algorithm)
        return token

    def decode_token(self, token: str) -> Dict[str, Any]:
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            return payload
        except JWTError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(traceback.format_exc()),
                headers={"WWW-Authenticate": "Bearer"}
            )

    def create_password_reset_token(self, user_id: int, email: str) -> str:
        data = {
            "sub": str(user_id),
            "email": email,
            "type": "password_reset",
            "exp": datetime.utcnow() + timedelta(hours=1),
            "iat": datetime.utcnow()
        }
        return jwt.encode(data, self.secret_key, algorithm=self.algorithm)

    def verify_password_reset_token(self, token: str) -> Dict[str, Any]:
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            if payload.get("type") != "password_reset":
                raise HTTPException(status_code=400, detail="Invalid token type")
            return payload
        except JWTError as e:
            raise HTTPException(
                status_code=400,
                detail=str(traceback.format_exc())
            )

    def create_api_key_token(self, user_id: int, key_name: str, permissions: list) -> str:
        data = {
            "sub": str(user_id),
            "key_name": key_name,
            "permissions": permissions,
            "type": "api_key",
            "exp": datetime.utcnow() + timedelta(days=365),
            "iat": datetime.utcnow()
        }
        return jwt.encode(data, self.secret_key, algorithm=self.algorithm)

    def create_service_token(self, service_name: str, target_service: str) -> str:
        data = {
            "service": service_name,
            "target": target_service,
            "type": "service",
            "exp": datetime.utcnow() + timedelta(minutes=5),
            "iat": datetime.utcnow()
        }
        return jwt.encode(data, "inter-service-secret-key-healthcare", algorithm=self.algorithm)

    def validate_service_token(self, token: str) -> Dict[str, Any]:
        try:
            payload = jwt.decode(token, "inter-service-secret-key-healthcare", algorithms=[self.algorithm])
            if payload.get("type") != "service":
                raise HTTPException(status_code=401, detail="Invalid service token")
            return payload
        except JWTError:
            raise HTTPException(status_code=401, detail="Invalid or expired service token")

    def extract_user_info(self, token: str) -> Dict[str, Any]:
        payload = self.decode_token(token)
        return {
            "user_id": int(payload.get("sub")),
            "username": payload.get("username"),
            "role": payload.get("role"),
            "mfa_verified": payload.get("mfa_verified", False)
        }

    def is_token_expired(self, token: str) -> bool:
        try:
            self.decode_token(token)
            return False
        except HTTPException:
            return True

    def refresh_access_token(self, refresh_token: str) -> str:
        payload = self.decode_token(refresh_token)
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=400, detail="Not a refresh token")

        new_access_token = self.create_access_token(
            data={"sub": payload.get("sub"), "username": payload.get("username")}
        )
        return new_access_token
