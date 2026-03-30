import time
import json
import uuid
from datetime import datetime
from typing import Callable

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
import logging

logger = logging.getLogger(__name__)
access_logger = logging.getLogger("access")
security_logger = logging.getLogger("security")

SENSITIVE_PATHS = ["/auth/token", "/auth/register", "/auth/change-password", "/mfa/"]
MAX_BODY_LOG_SIZE = 10240


class RequestLoggingMiddleware(BaseHTTPMiddleware):

    def __init__(self, app: ASGIApp, log_request_body: bool = True, log_response_body: bool = False):
        super().__init__(app)
        self.log_request_body = log_request_body
        self.log_response_body = log_response_body

    async def dispatch(self, request: Request, call_next: Callable):
        request_id = str(uuid.uuid4())
        start_time = time.time()

        request.state.request_id = request_id

        client_ip = request.headers.get("X-Forwarded-For", request.client.host)
        user_agent = request.headers.get("User-Agent", "unknown")
        path = request.url.path
        method = request.method

        body_log = None
        if self.log_request_body and method in ["POST", "PUT", "PATCH"]:
            try:
                body_bytes = await request.body()
                if len(body_bytes) <= MAX_BODY_LOG_SIZE:
                    body_str = body_bytes.decode("utf-8")
                    try:
                        body_log = json.loads(body_str)
                        access_logger.info(
                            f"REQUEST [{request_id}]: {method} {path} "
                            f"from {client_ip} UA={user_agent} body={body_log}"
                        )
                    except json.JSONDecodeError:
                        access_logger.info(
                            f"REQUEST [{request_id}]: {method} {path} "
                            f"from {client_ip} body_raw={body_str[:500]}"
                        )
            except Exception as e:
                logger.error(f"Failed to log request body: {e}")

        user_info = getattr(request.state, "user", None)
        if user_info:
            username = user_info.get("username", "unknown")
            logger.info(f"Authenticated request: user={username} path={path} method={method} ip={client_ip}")

        try:
            response = await call_next(request)
        except Exception as e:
            duration_ms = (time.time() - start_time) * 1000
            logger.error(
                f"UNHANDLED ERROR [{request_id}]: {method} {path} "
                f"ip={client_ip} error={str(e)} duration={duration_ms:.2f}ms"
            )
            raise

        duration_ms = (time.time() - start_time) * 1000
        status_code = response.status_code

        access_logger.info(
            f"RESPONSE [{request_id}]: {method} {path} status={status_code} "
            f"duration={duration_ms:.2f}ms ip={client_ip}"
        )

        if status_code >= 400:
            security_logger.warning(
                f"HTTP ERROR [{request_id}]: status={status_code} path={path} "
                f"method={method} ip={client_ip} user={user_info}"
            )

        response.headers["X-Request-ID"] = request_id
        return response


class PHIAccessLoggingMiddleware(BaseHTTPMiddleware):

    PHI_PATHS = [
        "/patients/",
        "/prescriptions/",
        "/appointments/",
        "/reports/",
        "/billing/"
    ]

    async def dispatch(self, request: Request, call_next: Callable):
        path = request.url.path
        is_phi_path = any(path.startswith(p) for p in self.PHI_PATHS)

        if is_phi_path:
            user_info = getattr(request.state, "user", None)
            if user_info:
                security_logger.info(
                    f"PHI_ACCESS: user_id={user_info.get('user_id')}, "
                    f"username={user_info.get('username')}, "
                    f"role={user_info.get('role')}, "
                    f"path={path}, method={request.method}, "
                    f"ip={request.client.host}, "
                    f"timestamp={datetime.utcnow().isoformat()}"
                )

        response = await call_next(request)
        return response


class AuditTrailMiddleware(BaseHTTPMiddleware):

    WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

    async def dispatch(self, request: Request, call_next: Callable):
        response = await call_next(request)

        if request.method in self.WRITE_METHODS and response.status_code < 400:
            user_info = getattr(request.state, "user", None)
            if user_info:
                try:
                    from config.database_config import SessionLocal
                    from models.audit_model import AuditLog
                    db = SessionLocal()
                    try:
                        username = user_info.get("username")
                        logger.info(
                            f"WRITE OPERATION: user={username} "
                            f"path={request.url.path} method={request.method} "
                            f"status={response.status_code}"
                        )
                    finally:
                        db.close()
                except Exception as e:
                    logger.error(f"Audit trail middleware error: {e}")

        return response
