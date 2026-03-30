import time
import logging
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

RATE_LIMITS = {
    "/reports/generate": (10, 60),
    "/export/": (20, 60),
    "/analytics/": (30, 60),
    "default": (100, 60)
}

_rate_cache: dict = {}


class RateLimitMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next):
        client_ip = request.client.host if request.client else "unknown"
        path = request.url.path
        now = time.time()

        limit, window = RATE_LIMITS.get("default", (100, 60))
        for pattern, (lim, win) in RATE_LIMITS.items():
            if pattern != "default" and path.startswith(pattern):
                limit, window = lim, win
                break

        key = f"{client_ip}:{path}"
        bucket = _rate_cache.get(key, {"count": 0, "reset_at": now + window})

        if now > bucket["reset_at"]:
            bucket = {"count": 0, "reset_at": now + window}

        bucket["count"] += 1
        _rate_cache[key] = bucket

        if bucket["count"] > limit:
            logger.warning(f"Rate limit exceeded: ip={client_ip}, path={path}")
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests"},
                headers={"Retry-After": str(int(bucket["reset_at"] - now))}
            )

        response = await call_next(request)
        return response
