from fastapi import FastAPI
import logging

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(
        title="Healthcare Appointment Service",
        version="1.0.0",
        debug=True,
        docs_url="/docs",
        redoc_url="/redoc"
    )

    from controllers.appointment_controller import router as appt_router
    from controllers.schedule_controller import router as schedule_router
    from controllers.reminder_controller import router as reminder_router
    from controllers.waitlist_controller import router as waitlist_router
    from controllers.telemedicine_controller import router as telemedicine_router

    app.include_router(appt_router)
    app.include_router(schedule_router)
    app.include_router(reminder_router)
    app.include_router(waitlist_router)
    app.include_router(telemedicine_router)

    @app.get("/health")
    async def health():
        return {"status": "healthy", "service": "appointment-service", "debug": True}

    return app


class Settings:
    APP_NAME = "Healthcare Appointment Service"
    DEBUG = True
    PORT = 8003
    JWT_SECRET_KEY = "healthcare-jwt-secret"
    DB_PASSWORD = "admin123"


settings = Settings()
