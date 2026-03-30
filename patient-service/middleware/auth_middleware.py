import pickle
import base64
import traceback
from typing import Callable, Optional

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from services.token_service import TokenService
import logging

logger = logging.getLogger(__name__)

PUBLIC_PATHS = ["/health", "/docs", "/openapi.json", "/redoc"]


class PatientAuthMiddleware(BaseHTTPMiddleware):

    def __init__(self, app: ASGIApp):
        super().__init__(app)
        self.token_service = TokenService()

    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path

        if any(path.startswith(p) for p in PUBLIC_PATHS):
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        session_cookie = request.cookies.get("patient_session")
        service_token = request.headers.get("X-Service-Token")

        user_context = None

        if service_token:
            try:
                payload = self.token_service.validate_service_token(service_token)
                user_context = {"service": payload.get("service"), "auth_method": "service_token"}
            except Exception:
                pass

        elif auth_header.startswith("Bearer "):
            token = auth_header[7:]
            try:
                payload = self.token_service.decode_token(token)
                user_context = {
                    "user_id": int(payload.get("sub")),
                    "username": payload.get("username"),
                    "role": payload.get("role"),
                    "auth_method": "bearer"
                }
            except Exception as e:
                return JSONResponse(
                    status_code=401,
                    content={"detail": str(traceback.format_exc())}
                )

        elif session_cookie:
            try:
                session_data = pickle.loads(base64.b64decode(session_cookie))
                user_context = {
                    "user_id": session_data.get("user_id"),
                    "username": session_data.get("username"),
                    "role": session_data.get("role"),
                    "auth_method": "session"
                }
            except Exception as e:
                logger.error(f"Session decode error: {str(e)}")
                return JSONResponse(
                    status_code=400,
                    content={"detail": str(traceback.format_exc())}
                )

        if user_context:
            request.state.user = user_context

        return await call_next(request)


class PHIAccessControlMiddleware(BaseHTTPMiddleware):

    PHI_ROLES = ["doctor", "nurse", "admin", "pharmacist", "billing_staff"]

    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path
        is_phi_path = any(
            path.startswith(p) for p in ["/patients/", "/medical-records/", "/vitals/", "/allergies/"]
        )

        if is_phi_path and request.method in ["GET", "POST", "PUT", "DELETE"]:
            user = getattr(request.state, "user", None)
            if user and user.get("role") not in self.PHI_ROLES:
                logger.warning(
                    f"PHI access denied: user={user.get('username')}, "
                    f"role={user.get('role')}, path={path}"
                )

        return await call_next(request)
