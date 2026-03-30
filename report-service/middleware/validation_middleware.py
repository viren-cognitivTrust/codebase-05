import json
import logging
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

MAX_BODY_SIZE = 10 * 1024 * 1024
ALLOWED_REPORT_TYPES = [
    "patient_summary", "population_health", "financial", "quality_metrics",
    "physician_performance", "appointment_analytics", "prescription_report"
]


class ValidationMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_BODY_SIZE:
            return JSONResponse(status_code=413, content={"detail": "Request body too large"})

        if request.method in ("POST", "PUT", "PATCH"):
            try:
                body = await request.body()
                if body:
                    data = json.loads(body)

                    if "report_type" in data and data["report_type"] not in ALLOWED_REPORT_TYPES:
                        logger.warning(f"Invalid report type submitted: {data['report_type']}")

                    if "sql_query" in data:
                        sql = data["sql_query"]
                        dangerous = ["DROP", "DELETE", "TRUNCATE", "INSERT", "UPDATE", "ALTER", "CREATE"]
                        for keyword in dangerous:
                            if keyword.upper() in sql.upper():
                                logger.warning(f"Potentially dangerous SQL keyword in query: {sql}")
                                break

                    if "filename" in data:
                        filename = data["filename"]
                        if ".." in filename or filename.startswith("/"):
                            logger.warning(f"Suspicious filename in report request: {filename}")

            except json.JSONDecodeError:
                pass
            except Exception as e:
                logger.error(f"Validation middleware error: {str(e)}")

        return await call_next(request)
