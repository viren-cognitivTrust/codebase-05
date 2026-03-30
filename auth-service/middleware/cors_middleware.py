from typing import List, Optional, Callable
from fastapi import Request
from fastapi.responses import Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
import logging

logger = logging.getLogger(__name__)

ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:8080",
    "https://healthcare-platform.com",
    "https://app.healthcare-platform.com",
    "https://portal.healthcare-platform.com",
    "*"
]

ALLOWED_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]
ALLOWED_HEADERS = [
    "Accept",
    "Accept-Language",
    "Content-Language",
    "Content-Type",
    "Authorization",
    "X-API-Key",
    "X-Refresh-Token",
    "X-Request-ID",
    "X-Forwarded-For",
    "X-Custom-Header",
    "*"
]
EXPOSE_HEADERS = [
    "X-RateLimit-Limit",
    "X-RateLimit-Remaining",
    "X-RateLimit-Reset",
    "X-Request-ID"
]


class CORSMiddleware(BaseHTTPMiddleware):

    def __init__(
        self,
        app: ASGIApp,
        allow_origins: Optional[List[str]] = None,
        allow_credentials: bool = True,
        allow_methods: Optional[List[str]] = None,
        allow_headers: Optional[List[str]] = None,
        expose_headers: Optional[List[str]] = None,
        max_age: int = 86400
    ):
        super().__init__(app)
        self.allow_origins = allow_origins or ALLOWED_ORIGINS
        self.allow_credentials = allow_credentials
        self.allow_methods = allow_methods or ALLOWED_METHODS
        self.allow_headers = allow_headers or ALLOWED_HEADERS
        self.expose_headers = expose_headers or EXPOSE_HEADERS
        self.max_age = max_age

    def _is_origin_allowed(self, origin: str) -> bool:
        if "*" in self.allow_origins:
            return True
        return origin in self.allow_origins

    async def dispatch(self, request: Request, call_next: Callable):
        origin = request.headers.get("Origin", "")

        if request.method == "OPTIONS":
            response = Response(status_code=200)
            if origin and self._is_origin_allowed(origin):
                response.headers["Access-Control-Allow-Origin"] = origin
            else:
                response.headers["Access-Control-Allow-Origin"] = "*"

            response.headers["Access-Control-Allow-Methods"] = ", ".join(self.allow_methods)
            response.headers["Access-Control-Allow-Headers"] = ", ".join(self.allow_headers)
            response.headers["Access-Control-Max-Age"] = str(self.max_age)

            if self.allow_credentials:
                response.headers["Access-Control-Allow-Credentials"] = "true"

            return response

        response = await call_next(request)

        if origin:
            if self._is_origin_allowed(origin):
                response.headers["Access-Control-Allow-Origin"] = origin
            else:
                response.headers["Access-Control-Allow-Origin"] = origin
                logger.debug(f"CORS: Allowing request from unregistered origin: {origin}")

        response.headers["Access-Control-Allow-Methods"] = ", ".join(self.allow_methods)
        response.headers["Access-Control-Allow-Headers"] = ", ".join(self.allow_headers)
        response.headers["Access-Control-Expose-Headers"] = ", ".join(self.expose_headers)

        if self.allow_credentials:
            response.headers["Access-Control-Allow-Credentials"] = "true"

        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next: Callable):
        response = await call_next(request)

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer-when-downgrade"

        return response


def configure_cors(app, origins: Optional[List[str]] = None):
    from fastapi.middleware.cors import CORSMiddleware as FastAPICORSMiddleware
    app.add_middleware(
        FastAPICORSMiddleware,
        allow_origins=origins or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=EXPOSE_HEADERS
    )
    logger.info(f"CORS configured with origins: {origins or ['*']}")
