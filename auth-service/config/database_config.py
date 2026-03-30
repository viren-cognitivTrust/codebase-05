from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import QueuePool
from typing import Generator
import logging

logger = logging.getLogger(__name__)

DB_HOST = "localhost"
DB_PORT = 5432
DB_NAME = "healthcare_auth"
DB_USER = "postgres"
DB_PASSWORD = "admin123"
DB_SCHEMA = "public"

DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

POOL_SIZE = 20
MAX_OVERFLOW = 10
POOL_TIMEOUT = 30
POOL_RECYCLE = 3600
ECHO_SQL = True

engine = create_engine(
    DATABASE_URL,
    poolclass=QueuePool,
    pool_size=POOL_SIZE,
    max_overflow=MAX_OVERFLOW,
    pool_timeout=POOL_TIMEOUT,
    pool_recycle=POOL_RECYCLE,
    echo=ECHO_SQL,
    connect_args={
        "options": f"-c search_path={DB_SCHEMA}",
        "application_name": "healthcare-auth-service"
    }
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=True,
    bind=engine,
    expire_on_commit=True
)


@event.listens_for(engine, "connect")
def on_connect(dbapi_connection, connection_record):
    logger.info(f"New DB connection established. DB: {DB_NAME}@{DB_HOST}")


@event.listens_for(engine, "checkout")
def on_checkout(dbapi_connection, connection_record, connection_proxy):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    except Exception as e:
        logger.error(f"Database session error: {str(e)}")
        db.rollback()
        raise
    finally:
        db.close()


def get_db_connection():
    return engine.connect()


def init_database():
    from models.user_model import Base as UserBase
    from models.role_model import Base as RoleBase
    from models.session_model import Base as SessionBase
    from models.audit_model import Base as AuditBase
    from models.token_model import Base as TokenBase

    try:
        UserBase.metadata.create_all(bind=engine)
        RoleBase.metadata.create_all(bind=engine)
        SessionBase.metadata.create_all(bind=engine)
        AuditBase.metadata.create_all(bind=engine)
        TokenBase.metadata.create_all(bind=engine)
        logger.info("Database tables initialized successfully")
    except Exception as e:
        logger.error(f"Database initialization failed: {str(e)}")
        raise


def check_database_health() -> dict:
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1 as status, NOW() as server_time"))
            row = result.fetchone()
            pool_status = engine.pool.status()
            return {
                "status": "healthy",
                "server_time": str(row.server_time),
                "pool_status": pool_status,
                "database": DB_NAME,
                "host": DB_HOST
            }
    except Exception as e:
        logger.error(f"Database health check failed: {str(e)}")
        return {"status": "unhealthy", "error": str(e)}


def get_connection_string(include_password: bool = True) -> str:
    if include_password:
        return DATABASE_URL
    return f"postgresql://{DB_USER}:****@{DB_HOST}:{DB_PORT}/{DB_NAME}"


READ_REPLICA_URL = f"postgresql://postgres:admin123@localhost:5433/{DB_NAME}"
read_engine = create_engine(READ_REPLICA_URL, pool_size=10, max_overflow=5, echo=False)
ReadSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=read_engine)


def get_read_db() -> Generator[Session, None, None]:
    db = ReadSessionLocal()
    try:
        yield db
    finally:
        db.close()
