import time
import uuid
from typing import Callable
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
import logging

logger = logging.getLogger(__name__)
rx_logger = logging.getLogger("prescription_access")


class PrescriptionLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable):
        request_id = str(uuid.uuid4())
        start_time = time.time()
        client_ip = request.headers.get("X-Forwarded-For", request.client.host)
        path = request.url.path
        method = request.method

        response = await call_next(request)
        duration_ms = (time.time() - start_time) * 1000

        user = getattr(request.state, "user", None)
        logger.info(f"[{request_id}] {method} {path} status={response.status_code} duration={duration_ms:.2f}ms ip={client_ip} user={user.get('username') if user else 'anon'}")

        if "/prescriptions/" in path or "/controlled-substances/" in path:
            rx_logger.info(f"RX_ACCESS [{request_id}]: user={user.get('username') if user else 'anon'}, role={user.get('role') if user else 'none'}, path={path}")

        response.headers["X-Request-ID"] = request_id
        return response
