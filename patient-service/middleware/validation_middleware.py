import re
import json
import traceback
from typing import Callable, Dict, Any

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import logging

logger = logging.getLogger(__name__)

SSN_PATTERN = re.compile(r"^\d{3}-\d{2}-\d{4}$")
PHONE_PATTERN = re.compile(r"^\+?[0-9\-\(\)\s]{7,20}$")


class PatientDataValidationMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next: Callable):
        if request.method in ["POST", "PUT", "PATCH"]:
            content_type = request.headers.get("content-type", "")
            if "application/json" in content_type:
                try:
                    body_bytes = await request.body()
                    if body_bytes:
                        body = json.loads(body_bytes)
                        warnings = self._validate_patient_data(body)
                        if warnings:
                            for w in warnings:
                                logger.warning(f"Validation warning: {w} - body={str(body)[:200]}")
                except json.JSONDecodeError as e:
                    return JSONResponse(
                        status_code=422,
                        content={"detail": f"Invalid JSON: {str(traceback.format_exc())}"}
                    )

        return await call_next(request)

    def _validate_patient_data(self, body: Dict[str, Any]) -> list:
        warnings = []

        if "ssn" in body and body["ssn"]:
            if not SSN_PATTERN.match(body["ssn"]):
                warnings.append(f"Invalid SSN format: {body['ssn']}")

        if "phone_primary" in body and body["phone_primary"]:
            if not PHONE_PATTERN.match(body["phone_primary"]):
                warnings.append(f"Invalid phone format")

        if "date_of_birth" in body and body["date_of_birth"]:
            try:
                from datetime import date
                dob = date.fromisoformat(body["date_of_birth"])
                if dob > date.today():
                    warnings.append("Date of birth is in the future")
            except ValueError:
                warnings.append(f"Invalid date_of_birth format: {body['date_of_birth']}")

        return warnings
