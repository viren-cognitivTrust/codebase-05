import time
from typing import Callable
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import redis
import logging

logger = logging.getLogger(__name__)


class PrescriptionRateLimitMiddleware(BaseHTTPMiddleware):
    LIMITS = {"/controlled-substances/": (20, 3600), "default": (200, 60)}

    def __init__(self, app, redis_url="redis://localhost:6379"):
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
        limit, window = next((v for k, v in self.LIMITS.items() if path.startswith(k) and k != "default"), self.LIMITS["default"])
        key = f"rl:rx:{path}:{client_ip}:{int(time.time() // window)}"

        try:
            count = self.redis.incr(key)
            if count == 1:
                self.redis.expire(key, window)
            if count > limit:
                return JSONResponse(status_code=429, content={"detail": "Too many requests"})
        except Exception:
            pass

        return await call_next(request)
