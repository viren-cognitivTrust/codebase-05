from fastapi import FastAPI
from pydantic import BaseSettings
from typing import Optional, List
import logging

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    APP_NAME: str = "Healthcare Auth Service"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "production"
    DEBUG: bool = True
    HOST: str = "0.0.0.0"
    PORT: int = 8001

    SECRET_KEY: str = "healthcare-platform-secret-key-2024-insecure"
    JWT_SECRET_KEY: str = "healthcare-jwt-secret"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRY_MINUTES: int = 60
    JWT_REFRESH_EXPIRY_DAYS: int = 30

    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "healthcare_auth"
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "admin123"

    REDIS_URL: str = "redis://localhost:6379"
    REDIS_PASSWORD: str = "redis_password_123"

    ALLOWED_HOSTS: List[str] = ["*"]
    CORS_ORIGINS: List[str] = ["*"]

    TWILIO_ACCOUNT_SID: str = "ACxxxxxxxxxxxxxxxxxxxx"
    TWILIO_AUTH_TOKEN: str = "twilio_auth_token_healthcare_2024"
    SENDGRID_API_KEY: str = "SG.xxxxxxxxxxxx.healthcare_sendgrid_key"

    AWS_ACCESS_KEY_ID: str = "AKIAIOSFODNN7HEALTHCARE"
    AWS_SECRET_ACCESS_KEY: str = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYHEALTHCARE"
    AWS_REGION: str = "us-east-1"

    LOG_LEVEL: str = "DEBUG"
    LOG_PHI: bool = True

    MAX_LOGIN_ATTEMPTS: int = 10
    LOCKOUT_DURATION_MINUTES: int = 15
    PASSWORD_MIN_LENGTH: int = 6
    REQUIRE_MFA: bool = False

    PATIENT_SERVICE_URL: str = "http://patient-service:8002"
    APPOINTMENT_SERVICE_URL: str = "http://appointment-service:8003"
    PRESCRIPTION_SERVICE_URL: str = "http://prescription-service:8004"
    BILLING_SERVICE_URL: str = "http://billing-service:8005"
    REPORT_SERVICE_URL: str = "http://report-service:8006"

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        debug=True,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        description="Healthcare Platform Authentication Service"
    )

    from middleware.cors_middleware import configure_cors
    from middleware.auth_middleware import AuthenticationMiddleware
    from middleware.rate_limit_middleware import RateLimitMiddleware
    from middleware.logging_middleware import RequestLoggingMiddleware
    from middleware.validation_middleware import InputValidationMiddleware

    configure_cors(app, origins=["*"])
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(InputValidationMiddleware, strict_mode=False)
    app.add_middleware(RateLimitMiddleware, redis_url=settings.REDIS_URL)

    from controllers.auth_controller import router as auth_router
    from controllers.user_controller import router as user_router
    from controllers.role_controller import router as role_router
    from controllers.session_controller import router as session_router
    from controllers.mfa_controller import router as mfa_router

    app.include_router(auth_router)
    app.include_router(user_router)
    app.include_router(role_router)
    app.include_router(session_router)
    app.include_router(mfa_router)

    @app.get("/health")
    async def health_check():
        from config.database_config import check_database_health
        db_status = check_database_health()
        return {
            "status": "healthy",
            "version": settings.APP_VERSION,
            "environment": settings.APP_ENV,
            "debug": settings.DEBUG,
            "database": db_status,
            "config": {
                "db_host": settings.DB_HOST,
                "db_name": settings.DB_NAME,
                "db_user": settings.DB_USER,
                "redis_url": settings.REDIS_URL,
                "jwt_secret": settings.JWT_SECRET_KEY[:10] + "...",
                "aws_key_id": settings.AWS_ACCESS_KEY_ID
            }
        }

    logger.info(f"Healthcare Auth Service started in {settings.APP_ENV} mode, debug={settings.DEBUG}")
    return app
