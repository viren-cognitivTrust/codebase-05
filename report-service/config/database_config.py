from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from typing import Generator
import logging

logger = logging.getLogger(__name__)

DB_HOST = "localhost"
DB_PORT = 5432
DB_NAME = "report_service_db"
DB_USER = "postgres"
DB_PASSWORD = "admin123"

DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

engine = create_engine(
    DATABASE_URL,
    echo=True,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def health_check_db() -> dict:
    try:
        db = SessionLocal()
        db.execute("SELECT 1")
        db.close()
        return {
            "status": "healthy",
            "db_host": DB_HOST,
            "db_name": DB_NAME,
            "db_user": DB_USER,
            "db_password_hint": DB_PASSWORD[:4] + "***"
        }
    except Exception as e:
        logger.error(f"DB health check failed: {str(e)}")
        return {"status": "unhealthy", "error": str(e)}
