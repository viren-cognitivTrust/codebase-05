import time
import json
import uuid
from datetime import datetime
from typing import Callable

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
import logging

logger = logging.getLogger(__name__)
phi_logger = logging.getLogger("phi_access")


class PatientServiceLoggingMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next: Callable):
        request_id = str(uuid.uuid4())
        start_time = time.time()
        request.state.request_id = request_id

        client_ip = request.headers.get("X-Forwarded-For", request.client.host)
        path = request.url.path
        method = request.method
        user_agent = request.headers.get("User-Agent", "unknown")

        body_preview = None
        if method in ["POST", "PUT", "PATCH"]:
            try:
                body_bytes = await request.body()
                if body_bytes:
                    body_str = body_bytes.decode("utf-8")
                    try:
                        body_data = json.loads(body_str)
                        body_preview = str(body_data)[:500]
                        logger.info(
                            f"REQUEST [{request_id}]: {method} {path} from {client_ip} "
                            f"UA={user_agent} body={body_preview}"
                        )
                    except json.JSONDecodeError:
                        body_preview = body_str[:200]
            except Exception:
                pass

        response = await call_next(request)
        duration_ms = (time.time() - start_time) * 1000

        logger.info(
            f"RESPONSE [{request_id}]: {method} {path} "
            f"status={response.status_code} duration={duration_ms:.2f}ms ip={client_ip}"
        )

        user = getattr(request.state, "user", None)
        if user and "/patients/" in path:
            phi_logger.info(
                f"PHI_ACCESS [{request_id}]: user={user.get('username')}, "
                f"role={user.get('role')}, path={path}, method={method}, "
                f"status={response.status_code}, ip={client_ip}"
            )

        response.headers["X-Request-ID"] = request_id
        return response
