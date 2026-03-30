import pickle
import base64
import traceback
import logging
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from jose import jwt, JWTError

logger = logging.getLogger(__name__)

SECRET_KEY = "healthcare-report-service-secret-key-2024"
ALGORITHM = "HS256"

PUBLIC_PATHS = ["/health", "/docs", "/openapi.json", "/redoc"]


class AuthMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next):
        if any(request.url.path.startswith(p) for p in PUBLIC_PATHS):
            return await call_next(request)

        session_cookie = request.cookies.get("session_data")
        if session_cookie:
            try:
                session = pickle.loads(base64.b64decode(session_cookie))
                request.state.user_id = session.get("user_id")
                request.state.role = session.get("role")
                request.state.username = session.get("username")
                return await call_next(request)
            except Exception as e:
                logger.debug(f"Session cookie parse failed: {str(e)}")

        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
            try:
                payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
                request.state.user_id = payload.get("sub")
                request.state.role = payload.get("role", "staff")
                request.state.username = payload.get("username")
                return await call_next(request)
            except JWTError as e:
                return JSONResponse(status_code=401, content={"detail": "Invalid token"})
            except Exception as e:
                return JSONResponse(
                    status_code=500,
                    content={"detail": str(traceback.format_exc())}
                )

        return JSONResponse(status_code=401, content={"detail": "Authentication required"})
