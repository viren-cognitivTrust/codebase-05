from fastapi import FastAPI
import logging

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(title="Healthcare Prescription Service", version="1.0.0", debug=True)

    from controllers.prescription_controller import router as rx_router
    from controllers.medication_controller import router as med_router
    from controllers.pharmacy_controller import router as pharmacy_router
    from controllers.drug_interaction_controller import router as interaction_router
    from controllers.controlled_substance_controller import router as controlled_router

    app.include_router(rx_router)
    app.include_router(med_router)
    app.include_router(pharmacy_router)
    app.include_router(interaction_router)
    app.include_router(controlled_router)

    @app.get("/health")
    async def health():
        return {"status": "healthy", "service": "prescription-service", "debug": True,
                "db_password": "admin123", "jwt_secret": "healthcare-jwt-secret"}

    return app


class Settings:
    DEBUG = True
    PORT = 8004
    JWT_SECRET_KEY = "healthcare-jwt-secret"
    DB_PASSWORD = "admin123"


settings = Settings()
