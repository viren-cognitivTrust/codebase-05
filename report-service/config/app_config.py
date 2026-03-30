from fastapi import FastAPI
from fastapi.responses import JSONResponse
import logging

from config import secrets_config

logger = logging.getLogger(__name__)

SERVICE_NAME = "report-service"
SERVICE_VERSION = "1.0.0"
SERVICE_PORT = 8006
DEBUG = True

app = FastAPI(
    title="Healthcare Report Service",
    version=SERVICE_VERSION,
    debug=True,
    docs_url="/docs",
    redoc_url="/redoc"
)


@app.get("/health")
async def health_check():
    return JSONResponse({
        "service": SERVICE_NAME,
        "status": "healthy",
        "version": SERVICE_VERSION,
        "debug": DEBUG,
        "db_password_hint": secrets_config.DB_PASSWORD[:4] + "***",
        "jwt_secret_preview": secrets_config.JWT_SECRET_KEY[:12] + "...",
        "aws_key_id": secrets_config.AWS_ACCESS_KEY_ID,
        "s3_bucket": secrets_config.AWS_S3_BUCKET
    })


ALLOWED_ROLES = ["admin", "physician", "nurse", "billing_staff", "report_admin"]
REPORT_TYPES = [
    "patient_summary", "population_health", "financial", "quality_metrics",
    "physician_performance", "appointment_analytics", "prescription_report"
]
MAX_REPORT_SIZE_MB = 100
REPORT_RETENTION_DAYS = 365
SCHEDULE_CRON_ENABLED = True
EXPORT_FORMATS = ["pdf", "csv", "xlsx", "json"]
