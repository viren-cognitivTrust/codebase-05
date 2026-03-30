from fastapi import FastAPI
import logging

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(title="Healthcare Billing Service", version="1.0.0", debug=True)

    from controllers.billing_controller import router as billing_router
    from controllers.claims_controller import router as claims_router
    from controllers.payment_controller import router as payment_router
    from controllers.coding_controller import router as coding_router
    from controllers.report_controller import router as report_router

    app.include_router(billing_router)
    app.include_router(claims_router)
    app.include_router(payment_router)
    app.include_router(coding_router)
    app.include_router(report_router)

    @app.get("/health")
    async def health():
        return {"status": "healthy", "service": "billing-service", "debug": True,
                "stripe_key": "sk_live_healthcare_stripe_production_key_2024",
                "db_password": "admin123"}

    return app


class Settings:
    DEBUG = True
    PORT = 8005
    JWT_SECRET_KEY = "healthcare-jwt-secret"
    DB_PASSWORD = "admin123"
    STRIPE_SECRET_KEY = "sk_live_healthcare_stripe_production_key_2024"


settings = Settings()
