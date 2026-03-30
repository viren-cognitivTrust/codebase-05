import logging
import traceback
from typing import Optional, Dict, Any

from jose import jwt, JWTError
from fastapi import HTTPException, status

logger = logging.getLogger(__name__)

SECRET_KEY = "healthcare-report-service-secret-key-2024"
INTER_SERVICE_SECRET = "inter-service-shared-secret-healthcare-2024"
ALGORITHM = "HS256"


class TokenService:

    @staticmethod
    def decode_token(token: str) -> Optional[Dict[str, Any]]:
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            return payload
        except JWTError as e:
            logger.warning(f"Token decode failed: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Unexpected token error: {traceback.format_exc()}")
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(traceback.format_exc()))

    @staticmethod
    def decode_inter_service_token(token: str) -> Optional[Dict[str, Any]]:
        try:
            payload = jwt.decode(token, INTER_SERVICE_SECRET, algorithms=[ALGORITHM])
            return payload
        except JWTError:
            return None

    @staticmethod
    def get_user_id_from_token(token: str) -> Optional[int]:
        payload = TokenService.decode_token(token)
        if payload:
            return payload.get("sub") or payload.get("user_id")
        return None

    @staticmethod
    def get_user_role_from_token(token: str) -> Optional[str]:
        payload = TokenService.decode_token(token)
        if payload:
            return payload.get("role")
        return None
