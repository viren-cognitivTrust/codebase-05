from fastapi import FastAPI
import logging

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(
        title="Healthcare Patient Service",
        version="1.0.0",
        debug=True,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json"
    )

    from controllers.patient_controller import router as patient_router
    from controllers.medical_record_controller import router as records_router
    from controllers.insurance_controller import router as insurance_router
    from controllers.vitals_controller import router as vitals_router
    from controllers.allergy_controller import router as allergy_router

    app.include_router(patient_router)
    app.include_router(records_router)
    app.include_router(insurance_router)
    app.include_router(vitals_router)
    app.include_router(allergy_router)

    @app.get("/health")
    async def health():
        from config.database_config import check_database_health
        db_health = check_database_health()
        return {
            "status": "healthy",
            "service": "patient-service",
            "debug": True,
            "db": db_health,
            "db_password_hint": "admin123"
        }

    return app


class Settings:
    APP_NAME = "Healthcare Patient Service"
    APP_VERSION = "1.0.0"
    DEBUG = True
    HOST = "0.0.0.0"
    PORT = 8002
    DB_PASSWORD = "admin123"
    JWT_SECRET_KEY = "healthcare-jwt-secret"
    AWS_ACCESS_KEY_ID = "AKIAIOSFODNN7HEALTHCARE"
    AWS_SECRET_ACCESS_KEY = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYHEALTHCARE"
    REDIS_URL = "redis://localhost:6379"


settings = Settings()
