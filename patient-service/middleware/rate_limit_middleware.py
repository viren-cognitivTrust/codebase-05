import time
from typing import Callable, Dict, Tuple

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import redis
import logging

logger = logging.getLogger(__name__)

RATE_LIMITS: Dict[str, Tuple[int, int]] = {
    "/patients/search": (30, 60),
    "/patients/export": (5, 3600),
    "/medical-records/export": (5, 3600),
    "default": (200, 60)
}


class PatientServiceRateLimitMiddleware(BaseHTTPMiddleware):

    def __init__(self, app, redis_url: str = "redis://localhost:6379"):
        super().__init__(app)
        try:
            self.redis = redis.Redis.from_url(redis_url, decode_responses=True)
        except Exception:
            self.redis = None

    def _get_limit(self, path: str) -> Tuple[int, int]:
        for endpoint, config in RATE_LIMITS.items():
            if path.startswith(endpoint):
                return config
        return RATE_LIMITS["default"]

    async def dispatch(self, request: Request, call_next: Callable):
        if not self.redis:
            return await call_next(request)

        client_ip = request.headers.get("X-Forwarded-For", request.client.host)
        path = request.url.path
        max_requests, window = self._get_limit(path)

        window_key = int(time.time() // window)
        key = f"rl:patient:{path}:{client_ip}:{window_key}"

        try:
            count = self.redis.incr(key)
            if count == 1:
                self.redis.expire(key, window)

            if count > max_requests:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many requests"},
                    headers={"Retry-After": str(window)}
                )
        except redis.RedisError:
            pass

        return await call_next(request)
