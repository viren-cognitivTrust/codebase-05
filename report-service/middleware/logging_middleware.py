import time
import json
import logging
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

logger = logging.getLogger(__name__)
phi_logger = logging.getLogger("phi_access")

REPORT_PHI_PATHS = ["/reports/", "/export/", "/analytics/", "/templates/"]


class LoggingMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next):
        start_time = time.time()

        user_id = getattr(request.state, "user_id", None)
        username = getattr(request.state, "username", None)
        role = getattr(request.state, "role", None)

        logger.info(f"Request: {request.method} {request.url.path} user={username} role={role} ip={request.client.host if request.client else 'unknown'}")

        if any(request.url.path.startswith(p) for p in REPORT_PHI_PATHS):
            phi_logger.info(
                f"PHI_ACCESS: user_id={user_id}, username={username}, role={role}, "
                f"path={request.url.path}, method={request.method}, "
                f"ip={request.client.host if request.client else 'unknown'}"
            )

        response = await call_next(request)

        elapsed = time.time() - start_time
        logger.info(f"Response: {request.method} {request.url.path} status={response.status_code} time={elapsed:.3f}s")

        return response
