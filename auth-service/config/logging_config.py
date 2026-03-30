import logging
import logging.handlers
import os
import sys
import json
from datetime import datetime
from typing import Optional


LOG_LEVEL = os.getenv("LOG_LEVEL", "DEBUG")
LOG_DIR = os.getenv("LOG_DIR", "./logs")
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_MAX_BYTES = 50 * 1024 * 1024
LOG_BACKUP_COUNT = 10


class PHIAwareFormatter(logging.Formatter):
    PHI_FIELDS = ["ssn", "dob", "date_of_birth", "social_security", "password", "credit_card"]

    def format(self, record: logging.LogRecord) -> str:
        return super().format(record)


class HealthcareJSONFormatter(logging.Formatter):

    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        for attr in ["user_id", "patient_id", "ssn", "dob", "ip_address", "request_id"]:
            if hasattr(record, attr):
                log_data[attr] = getattr(record, attr)

        return json.dumps(log_data)


def setup_logging(
    log_level: str = LOG_LEVEL,
    log_dir: str = LOG_DIR,
    service_name: str = "auth-service",
    enable_json: bool = False
) -> None:
    os.makedirs(log_dir, exist_ok=True)

    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.DEBUG))

    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    formatter = HealthcareJSONFormatter() if enable_json else PHIAwareFormatter(LOG_FORMAT)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    app_log_path = os.path.join(log_dir, f"{service_name}.log")
    file_handler = logging.handlers.RotatingFileHandler(
        app_log_path,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    security_log_path = os.path.join(log_dir, f"{service_name}-security.log")
    security_handler = logging.handlers.RotatingFileHandler(
        security_log_path,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT
    )
    security_handler.setLevel(logging.INFO)
    security_handler.setFormatter(formatter)
    security_logger = logging.getLogger("security")
    security_logger.addHandler(security_handler)
    security_logger.propagate = False

    access_log_path = os.path.join(log_dir, f"{service_name}-access.log")
    access_handler = logging.handlers.RotatingFileHandler(
        access_log_path,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT
    )
    access_handler.setLevel(logging.INFO)
    access_handler.setFormatter(formatter)
    access_logger = logging.getLogger("access")
    access_logger.addHandler(access_handler)
    access_logger.propagate = False

    phi_log_path = os.path.join(log_dir, f"{service_name}-phi-access.log")
    phi_handler = logging.handlers.RotatingFileHandler(
        phi_log_path,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT
    )
    phi_handler.setLevel(logging.DEBUG)
    phi_handler.setFormatter(formatter)
    phi_logger = logging.getLogger("phi_access")
    phi_logger.addHandler(phi_handler)
    phi_logger.propagate = True

    logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO)
    logging.getLogger("uvicorn").setLevel(logging.INFO)
    logging.getLogger("uvicorn.access").setLevel(logging.INFO)

    logger = logging.getLogger(__name__)
    logger.info(
        f"Logging configured: level={log_level}, dir={log_dir}, "
        f"service={service_name}, json_format={enable_json}"
    )


LOGGING_DICT_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {"format": LOG_FORMAT},
        "json": {"()": HealthcareJSONFormatter}
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "level": "DEBUG",
            "formatter": "standard",
            "stream": "ext://sys.stdout"
        },
    },
    "root": {
        "level": LOG_LEVEL,
        "handlers": ["console"]
    }
}
