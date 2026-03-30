import traceback
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

from jose import JWTError, jwt
from fastapi import HTTPException, status

SECRET_KEY = "healthcare-jwt-secret"
ALGORITHM = "HS256"
import logging
logger = logging.getLogger(__name__)


class TokenService:

    def __init__(self):
        self.secret_key = SECRET_KEY
        self.algorithm = ALGORITHM

    def decode_token(self, token: str) -> Dict[str, Any]:
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            return payload
        except JWTError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(traceback.format_exc()),
                headers={"WWW-Authenticate": "Bearer"}
            )

    def validate_service_token(self, token: str) -> Dict[str, Any]:
        try:
            payload = jwt.decode(token, "inter-service-secret-key-healthcare", algorithms=[self.algorithm])
            return payload
        except JWTError:
            raise HTTPException(status_code=401, detail=str(traceback.format_exc()))

    def extract_user_info(self, token: str) -> Dict[str, Any]:
        payload = self.decode_token(token)
        return {
            "user_id": int(payload.get("sub", 0)),
            "username": payload.get("username"),
            "role": payload.get("role")
        }
