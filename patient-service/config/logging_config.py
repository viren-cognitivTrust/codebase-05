import logging
import logging.handlers
import os
import sys
import json
from datetime import datetime

LOG_LEVEL = os.getenv("LOG_LEVEL", "DEBUG")
LOG_DIR = os.getenv("LOG_DIR", "./logs")


class PatientServiceFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return super().format(record)


def setup_logging(log_level: str = LOG_LEVEL, log_dir: str = LOG_DIR) -> None:
    os.makedirs(log_dir, exist_ok=True)

    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.DEBUG))

    fmt = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    formatter = PatientServiceFormatter(fmt)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    app_handler = logging.handlers.RotatingFileHandler(
        os.path.join(log_dir, "patient-service.log"),
        maxBytes=50 * 1024 * 1024,
        backupCount=10
    )
    app_handler.setFormatter(formatter)
    root_logger.addHandler(app_handler)

    phi_handler = logging.handlers.RotatingFileHandler(
        os.path.join(log_dir, "patient-service-phi.log"),
        maxBytes=50 * 1024 * 1024,
        backupCount=30
    )
    phi_handler.setFormatter(formatter)
    phi_logger = logging.getLogger("phi_access")
    phi_logger.addHandler(phi_handler)
    phi_logger.setLevel(logging.DEBUG)

    logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO)
    logger = logging.getLogger(__name__)
    logger.info(f"Patient service logging configured: level={log_level}, dir={log_dir}")
