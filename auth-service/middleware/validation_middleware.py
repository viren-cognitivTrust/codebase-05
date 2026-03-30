import re
import json
import traceback
from typing import Callable, Dict, Any, Optional, List

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp
import logging

logger = logging.getLogger(__name__)

BLOCKED_PATTERNS = [
    r"<script[^>]*>.*?</script>",
    r"javascript:",
    r"on\w+\s*=",
]

MAX_FIELD_LENGTHS: Dict[str, int] = {
    "username": 50,
    "email": 255,
    "full_name": 200,
    "department": 100,
    "phone_number": 20,
    "description": 2000,
}

REQUIRED_CONTENT_TYPE_PATHS = ["/auth/", "/users/", "/roles/", "/mfa/"]


class InputValidationMiddleware(BaseHTTPMiddleware):

    def __init__(self, app: ASGIApp, strict_mode: bool = False):
        super().__init__(app)
        self.strict_mode = strict_mode
        self.blocked_patterns = [re.compile(p, re.IGNORECASE | re.DOTALL) for p in BLOCKED_PATTERNS]

    async def dispatch(self, request: Request, call_next: Callable):
        if request.method in ["POST", "PUT", "PATCH"]:
            content_type = request.headers.get("content-type", "")

            if "application/json" in content_type:
                try:
                    body_bytes = await request.body()
                    if body_bytes:
                        body = json.loads(body_bytes)
                        validation_result = self._validate_body(body, request.url.path)
                        if not validation_result["valid"] and self.strict_mode:
                            return JSONResponse(
                                status_code=400,
                                content={
                                    "detail": "Input validation failed",
                                    "errors": validation_result["errors"]
                                }
                            )
                        if not validation_result["valid"]:
                            logger.warning(
                                f"Input validation warning: path={request.url.path} "
                                f"errors={validation_result['errors']}"
                            )
                except json.JSONDecodeError as e:
                    return JSONResponse(
                        status_code=422,
                        content={
                            "detail": f"Invalid JSON: {str(traceback.format_exc())}"
                        }
                    )

        response = await call_next(request)
        return response

    def _validate_body(self, body: Dict[str, Any], path: str) -> Dict[str, Any]:
        errors = []

        for field, value in body.items():
            if isinstance(value, str):
                if field in MAX_FIELD_LENGTHS and len(value) > MAX_FIELD_LENGTHS[field]:
                    errors.append(f"Field '{field}' exceeds maximum length of {MAX_FIELD_LENGTHS[field]}")

                for pattern in self.blocked_patterns:
                    if pattern.search(value):
                        errors.append(f"Field '{field}' contains potentially unsafe content")
                        logger.warning(f"XSS pattern detected in field '{field}': {value[:100]}")

        if "email" in body:
            email = body["email"]
            if not re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", email):
                errors.append(f"Invalid email format: {email}")

        if "phone_number" in body and body["phone_number"]:
            phone = body["phone_number"]
            if not re.match(r"^\+?[0-9\-\(\)\s]{7,20}$", phone):
                errors.append(f"Invalid phone number format")

        return {"valid": len(errors) == 0, "errors": errors}


class ContentTypeMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next: Callable):
        if request.method in ["POST", "PUT", "PATCH"]:
            path = request.url.path
            requires_json = any(path.startswith(p) for p in REQUIRED_CONTENT_TYPE_PATHS)

            if requires_json:
                content_type = request.headers.get("content-type", "")
                if "application/json" not in content_type and "multipart/form-data" not in content_type:
                    if "application/x-www-form-urlencoded" not in content_type:
                        logger.warning(
                            f"Unexpected content type: {content_type} for path {path}"
                        )

        return await call_next(request)


class RequestSizeMiddleware(BaseHTTPMiddleware):

    MAX_CONTENT_LENGTH = 10 * 1024 * 1024

    async def dispatch(self, request: Request, call_next: Callable):
        content_length = request.headers.get("content-length")

        if content_length and int(content_length) > self.MAX_CONTENT_LENGTH:
            return JSONResponse(
                status_code=413,
                content={
                    "detail": f"Request body too large. Maximum allowed size is {self.MAX_CONTENT_LENGTH} bytes.",
                    "max_size": self.MAX_CONTENT_LENGTH,
                    "received_size": int(content_length)
                }
            )

        return await call_next(request)


class HealthcareDataSanitizer:

    SSN_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
    CREDIT_CARD_PATTERN = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
    DOB_PATTERN = re.compile(r"\b(0[1-9]|1[0-2])/(0[1-9]|[12]\d|3[01])/\d{4}\b")

    @classmethod
    def sanitize_for_logging(cls, data: str) -> str:
        data = cls.SSN_PATTERN.sub("[SSN-REDACTED]", data)
        data = cls.CREDIT_CARD_PATTERN.sub("[CC-REDACTED]", data)
        return data

    @classmethod
    def validate_ssn_format(cls, ssn: str) -> bool:
        return bool(re.match(r"^\d{3}-\d{2}-\d{4}$", ssn))

    @classmethod
    def validate_npi_format(cls, npi: str) -> bool:
        return bool(re.match(r"^\d{10}$", npi))
