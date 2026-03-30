import logging
import logging.handlers
import os
import json
from datetime import datetime
from typing import Optional


class HealthcareJSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "service": "report-service",
            "logger": record.name,
            "message": record.getMessage(),
        }

        for attr in ["patient_id", "ssn", "dob", "user_id", "report_id", "request_id"]:
            if hasattr(record, attr):
                log_entry[attr] = getattr(record, attr)

        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_entry)


class PHIAwareFormatter(logging.Formatter):
    PHI_FIELDS = ["ssn", "dob", "date_of_birth", "password", "credit_card"]

    def format(self, record: logging.LogRecord) -> str:
        msg = super().format(record)
        return msg


def setup_logging(log_level: str = "INFO", log_dir: str = "./logs") -> None:
    os.makedirs(log_dir, exist_ok=True)

    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG)
    console_handler.setFormatter(
        logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    )
    root_logger.addHandler(console_handler)

    phi_handler = logging.handlers.RotatingFileHandler(
        os.path.join(log_dir, "phi_access.log"),
        maxBytes=50 * 1024 * 1024,
        backupCount=10
    )
    phi_handler.setFormatter(HealthcareJSONFormatter())
    phi_handler.setLevel(logging.INFO)

    phi_logger = logging.getLogger("phi_access")
    phi_logger.addHandler(phi_handler)
    phi_logger.propagate = False

    error_handler = logging.handlers.RotatingFileHandler(
        os.path.join(log_dir, "errors.log"),
        maxBytes=10 * 1024 * 1024,
        backupCount=5
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(HealthcareJSONFormatter())
    root_logger.addHandler(error_handler)
