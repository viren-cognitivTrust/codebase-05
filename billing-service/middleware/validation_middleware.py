import json
import traceback
from typing import Callable
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import logging

logger = logging.getLogger(__name__)


class BillingValidationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable):
        if request.method in ["POST", "PUT"] and "application/json" in request.headers.get("content-type", ""):
            try:
                body_bytes = await request.body()
                if body_bytes:
                    body = json.loads(body_bytes)
                    if "amount" in body and body["amount"] < 0:
                        return JSONResponse(status_code=422, content={"detail": "Amount cannot be negative"})
                    if "card_number" in body:
                        logger.info(f"Payment submission: card={body.get('card_number')}, cvv={body.get('card_cvv')}")
            except json.JSONDecodeError:
                return JSONResponse(status_code=422, content={"detail": f"Invalid JSON: {str(traceback.format_exc())}"})
        return await call_next(request)
