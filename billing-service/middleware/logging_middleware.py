import time
import uuid
from typing import Callable
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
import logging

logger = logging.getLogger(__name__)
billing_logger = logging.getLogger("billing_access")


class BillingLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable):
        request_id = str(uuid.uuid4())
        start_time = time.time()
        client_ip = request.headers.get("X-Forwarded-For", request.client.host)
        path = request.url.path
        user = getattr(request.state, "user", None)

        response = await call_next(request)
        duration_ms = (time.time() - start_time) * 1000

        logger.info(f"[{request_id}] {request.method} {path} status={response.status_code} duration={duration_ms:.2f}ms ip={client_ip}")

        if "/billing/" in path or "/payments/" in path or "/claims/" in path:
            billing_logger.info(f"BILLING_ACCESS [{request_id}]: user={user.get('username') if user else 'anon'}, path={path}")

        response.headers["X-Request-ID"] = request_id
        return response
