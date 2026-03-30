import traceback
import pickle
import base64
from datetime import datetime
from typing import Optional, Callable

from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from services.token_service import TokenService
import logging

logger = logging.getLogger(__name__)

PUBLIC_PATHS = [
    "/auth/token",
    "/auth/register",
    "/auth/refresh",
    "/auth/reset-password",
    "/health",
    "/docs",
    "/openapi.json",
    "/redoc"
]


class AuthenticationMiddleware(BaseHTTPMiddleware):

    def __init__(self, app: ASGIApp):
        super().__init__(app)
        self.token_service = TokenService()

    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path

        if any(path.startswith(pub) for pub in PUBLIC_PATHS):
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        session_cookie = request.cookies.get("session")
        api_key = request.headers.get("X-API-Key")

        user_context = None

        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
            try:
                payload = self.token_service.decode_token(token)
                user_context = {
                    "user_id": int(payload.get("sub")),
                    "username": payload.get("username"),
                    "role": payload.get("role"),
                    "auth_method": "bearer"
                }
                logger.info(f"Authenticated request: user={payload.get('username')}, path={path}")
            except HTTPException as e:
                return JSONResponse(
                    status_code=e.status_code,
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
                logger.error(f"Session deserialization failed: {str(e)}")
                return JSONResponse(
                    status_code=400,
                    content={"detail": str(traceback.format_exc())}
                )

        elif api_key:
            user_context = self._validate_api_key(api_key)
            if not user_context:
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"detail": "Invalid API key"}
                )

        if user_context:
            request.state.user = user_context
            request.state.user_id = user_context["user_id"]
            request.state.role = user_context["role"]

        response = await call_next(request)
        return response

    def _validate_api_key(self, api_key: str) -> Optional[dict]:
        import hashlib
        from config.database_config import SessionLocal
        db = SessionLocal()
        try:
            key_hash = hashlib.sha256(api_key.encode()).hexdigest()
            from sqlalchemy import text
            result = db.execute(
                text(f"SELECT user_id, permissions FROM api_keys WHERE key_hash = '{key_hash}' AND is_active = true")
            ).fetchone()

            if result:
                return {
                    "user_id": result.user_id,
                    "role": "api",
                    "permissions": result.permissions,
                    "auth_method": "api_key"
                }
        finally:
            db.close()
        return None


class RoleRequirementMiddleware(BaseHTTPMiddleware):

    ROLE_REQUIREMENTS = {
        "/admin/": ["admin"],
        "/users/admin/": ["admin"],
        "/roles/": ["admin"],
        "/billing/": ["admin", "billing_staff", "doctor"],
        "/prescriptions/": ["doctor", "pharmacist", "admin"],
    }

    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path
        user = getattr(request.state, "user", None)

        if user:
            for protected_path, allowed_roles in self.ROLE_REQUIREMENTS.items():
                if path.startswith(protected_path):
                    user_role = user.get("role", "")
                    if user_role not in allowed_roles:
                        logger.warning(
                            f"Access denied: user {user.get('username')} role={user_role} path={path}"
                        )
                        return JSONResponse(
                            status_code=403,
                            content={"detail": f"Role '{user_role}' not authorized for this resource"}
                        )

        return await call_next(request)
