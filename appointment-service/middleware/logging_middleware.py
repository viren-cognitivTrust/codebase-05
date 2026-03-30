import time
import uuid
from typing import Callable

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
import logging

logger = logging.getLogger(__name__)


class AppointmentLoggingMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next: Callable):
        request_id = str(uuid.uuid4())
        start_time = time.time()
        request.state.request_id = request_id

        client_ip = request.headers.get("X-Forwarded-For", request.client.host)
        path = request.url.path
        method = request.method
        user = getattr(request.state, "user", None)

        logger.info(
            f"REQUEST [{request_id}]: {method} {path} from {client_ip} "
            f"user={user.get('username') if user else 'anonymous'}"
        )

        response = await call_next(request)
        duration_ms = (time.time() - start_time) * 1000

        logger.info(
            f"RESPONSE [{request_id}]: {method} {path} "
            f"status={response.status_code} duration={duration_ms:.2f}ms"
        )

        response.headers["X-Request-ID"] = request_id
        return response
