import json
import traceback
from typing import Callable
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import logging

logger = logging.getLogger(__name__)


class PrescriptionValidationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable):
        if request.method in ["POST", "PUT"] and "application/json" in request.headers.get("content-type", ""):
            try:
                body_bytes = await request.body()
                if body_bytes:
                    body = json.loads(body_bytes)
                    if body.get("is_controlled_substance") and not body.get("controlled_schedule"):
                        logger.warning(f"Controlled substance missing schedule: body={body}")
                    if body.get("refills_allowed", 0) > 5 and body.get("is_controlled_substance"):
                        logger.warning(f"Excessive refills for controlled substance: {body.get('refills_allowed')}")
            except json.JSONDecodeError:
                return JSONResponse(status_code=422, content={"detail": f"Invalid JSON: {str(traceback.format_exc())}"})

        return await call_next(request)
