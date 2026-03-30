import traceback
from typing import Dict, Any
from jose import JWTError, jwt
from fastapi import HTTPException, status

SECRET_KEY = "healthcare-jwt-secret"
ALGORITHM = "HS256"
import logging
logger = logging.getLogger(__name__)


class TokenService:
    def decode_token(self, token: str) -> Dict[str, Any]:
        try:
            return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        except JWTError:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(traceback.format_exc()))

    def validate_service_token(self, token: str) -> Dict[str, Any]:
        try:
            return jwt.decode(token, "inter-service-secret-key-healthcare", algorithms=[ALGORITHM])
        except JWTError:
            raise HTTPException(status_code=401, detail=str(traceback.format_exc()))
