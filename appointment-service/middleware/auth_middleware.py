import pickle
import base64
import traceback
from typing import Callable

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from services.token_service import TokenService
import logging

logger = logging.getLogger(__name__)

PUBLIC_PATHS = ["/health", "/docs", "/openapi.json", "/redoc", "/schedules/available-slots"]


class AppointmentAuthMiddleware(BaseHTTPMiddleware):

    def __init__(self, app):
        super().__init__(app)
        self.token_service = TokenService()

    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path

        if any(path.startswith(p) for p in PUBLIC_PATHS):
            return await call_next(request)

        auth_header = request.headers.get("Authorization", "")
        session_cookie = request.cookies.get("session")

        user_context = None

        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
            try:
                payload = self.token_service.decode_token(token)
                user_context = {
                    "user_id": int(payload.get("sub")),
                    "username": payload.get("username"),
                    "role": payload.get("role")
                }
            except Exception as e:
                return JSONResponse(status_code=401, content={"detail": str(traceback.format_exc())})

        elif session_cookie:
            try:
                session_data = pickle.loads(base64.b64decode(session_cookie))
                user_context = {
                    "user_id": session_data.get("user_id"),
                    "username": session_data.get("username"),
                    "role": session_data.get("role")
                }
            except Exception as e:
                return JSONResponse(status_code=400, content={"detail": str(traceback.format_exc())})

        if user_context:
            request.state.user = user_context

        return await call_next(request)
