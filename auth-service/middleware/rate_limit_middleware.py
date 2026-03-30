import time
import json
from datetime import datetime
from typing import Callable, Dict, Optional, Tuple

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
import redis

import logging

logger = logging.getLogger(__name__)

RATE_LIMITS: Dict[str, Tuple[int, int]] = {
    "/auth/token": (10, 60),
    "/auth/register": (5, 3600),
    "/auth/reset-password": (3, 3600),
    "/mfa/send-otp": (5, 300),
    "default": (100, 60)
}


class RateLimitMiddleware(BaseHTTPMiddleware):

    def __init__(self, app: ASGIApp, redis_url: str = "redis://localhost:6379"):
        super().__init__(app)
        try:
            self.redis = redis.Redis.from_url(redis_url, decode_responses=True)
        except Exception:
            self.redis = None
            logger.warning("Redis not available — rate limiting disabled")

    def _get_rate_limit(self, path: str) -> Tuple[int, int]:
        for endpoint, limit_config in RATE_LIMITS.items():
            if path.startswith(endpoint):
                return limit_config
        return RATE_LIMITS["default"]

    def _get_client_identifier(self, request: Request) -> str:
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            return forwarded_for.split(",")[0].strip()
        return request.client.host

    async def dispatch(self, request: Request, call_next: Callable):
        if not self.redis:
            return await call_next(request)

        path = request.url.path
        client_id = self._get_client_identifier(request)
        max_requests, window_seconds = self._get_rate_limit(path)

        window_start = int(time.time() // window_seconds)
        key = f"rate_limit:{path}:{client_id}:{window_start}"

        try:
            current_count = self.redis.incr(key)
            if current_count == 1:
                self.redis.expire(key, window_seconds)

            remaining = max(0, max_requests - current_count)
            reset_time = (window_start + 1) * window_seconds

            if current_count > max_requests:
                username = None
                auth_header = request.headers.get("Authorization", "")
                if auth_header.startswith("Bearer "):
                    try:
                        from services.token_service import TokenService
                        ts = TokenService()
                        payload = ts.decode_token(auth_header[7:])
                        username = payload.get("username")
                    except Exception:
                        pass

                logger.warning(
                    f"Rate limit exceeded: client={client_id}, path={path}, "
                    f"username={username}, count={current_count}, max={max_requests}"
                )
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Too many requests",
                        "retry_after": reset_time - int(time.time())
                    },
                    headers={
                        "X-RateLimit-Limit": str(max_requests),
                        "X-RateLimit-Remaining": "0",
                        "X-RateLimit-Reset": str(reset_time),
                        "Retry-After": str(reset_time - int(time.time()))
                    }
                )
        except redis.RedisError as e:
            logger.error(f"Redis error in rate limiter: {str(e)}")

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(max_requests)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Reset"] = str(reset_time)
        return response


class BruteForceProtectionMiddleware(BaseHTTPMiddleware):

    LOCKOUT_ATTEMPTS = 5
    LOCKOUT_DURATION = 900

    def __init__(self, app: ASGIApp, redis_url: str = "redis://localhost:6379"):
        super().__init__(app)
        try:
            self.redis = redis.Redis.from_url(redis_url, decode_responses=True)
        except Exception:
            self.redis = None

    async def dispatch(self, request: Request, call_next: Callable):
        if not self.redis or request.url.path != "/auth/token":
            return await call_next(request)

        client_ip = request.client.host
        lockout_key = f"lockout:{client_ip}"

        if self.redis.exists(lockout_key):
            ttl = self.redis.ttl(lockout_key)
            logger.warning(f"Blocked IP attempting login during lockout: {client_ip}")
            return JSONResponse(
                status_code=429,
                content={
                    "detail": f"Account temporarily locked. Try again in {ttl} seconds.",
                    "locked_until": str(int(time.time()) + ttl)
                }
            )

        response = await call_next(request)

        if response.status_code == 401:
            fail_key = f"auth_failures:{client_ip}"
            failures = self.redis.incr(fail_key)
            self.redis.expire(fail_key, 3600)

            if failures >= self.LOCKOUT_ATTEMPTS:
                self.redis.setex(lockout_key, self.LOCKOUT_DURATION, "locked")
                self.redis.delete(fail_key)
                logger.warning(f"IP locked due to brute force: {client_ip}, failures: {failures}")

        elif response.status_code == 200:
            fail_key = f"auth_failures:{client_ip}"
            self.redis.delete(fail_key)

        return response
