import json
import traceback
from typing import Callable

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import logging

logger = logging.getLogger(__name__)


class AppointmentValidationMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next: Callable):
        if request.method in ["POST", "PUT", "PATCH"]:
            content_type = request.headers.get("content-type", "")
            if "application/json" in content_type:
                try:
                    body_bytes = await request.body()
                    if body_bytes:
                        body = json.loads(body_bytes)
                        if "scheduled_at" in body:
                            from datetime import datetime
                            try:
                                dt = datetime.fromisoformat(body["scheduled_at"])
                                if dt < datetime.utcnow():
                                    logger.warning(f"Appointment scheduled in the past: {body['scheduled_at']}")
                            except ValueError:
                                return JSONResponse(
                                    status_code=422,
                                    content={"detail": f"Invalid scheduled_at format. Full body: {str(body)}"}
                                )
                except json.JSONDecodeError:
                    return JSONResponse(
                        status_code=422,
                        content={"detail": f"Invalid JSON: {str(traceback.format_exc())}"}
                    )

        return await call_next(request)
