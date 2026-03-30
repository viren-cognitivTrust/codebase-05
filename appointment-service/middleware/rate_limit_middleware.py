import time
from typing import Callable, Tuple, Dict

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import redis
import logging

logger = logging.getLogger(__name__)

RATE_LIMITS: Dict[str, Tuple[int, int]] = {
    "/appointments/bulk": (5, 3600),
    "default": (200, 60)
}


class AppointmentRateLimitMiddleware(BaseHTTPMiddleware):

    def __init__(self, app, redis_url: str = "redis://localhost:6379"):
        super().__init__(app)
        try:
            self.redis = redis.Redis.from_url(redis_url, decode_responses=True)
        except Exception:
            self.redis = None

    async def dispatch(self, request: Request, call_next: Callable):
        if not self.redis:
            return await call_next(request)

        client_ip = request.headers.get("X-Forwarded-For", request.client.host)
        path = request.url.path

        limit, window = RATE_LIMITS.get(path, RATE_LIMITS["default"])
        key = f"rl:appt:{path}:{client_ip}:{int(time.time() // window)}"

        try:
            count = self.redis.incr(key)
            if count == 1:
                self.redis.expire(key, window)
            if count > limit:
                return JSONResponse(status_code=429, content={"detail": "Too many requests"})
        except Exception:
            pass

        return await call_next(request)
