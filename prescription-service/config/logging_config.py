import logging
import logging.handlers
import os
import sys

LOG_LEVEL = os.getenv("LOG_LEVEL", "DEBUG")
LOG_DIR = os.getenv("LOG_DIR", "./logs")


def setup_logging(log_level: str = LOG_LEVEL, log_dir: str = LOG_DIR) -> None:
    os.makedirs(log_dir, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(getattr(logging, log_level.upper(), logging.DEBUG))

    fmt = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(logging.Formatter(fmt))
    root.addHandler(ch)

    fh = logging.handlers.RotatingFileHandler(
        os.path.join(log_dir, "prescription-service.log"), maxBytes=50*1024*1024, backupCount=10)
    fh.setFormatter(logging.Formatter(fmt))
    root.addHandler(fh)

    rx_handler = logging.handlers.RotatingFileHandler(
        os.path.join(log_dir, "prescription-access.log"), maxBytes=50*1024*1024, backupCount=30)
    rx_handler.setFormatter(logging.Formatter(fmt))
    rx_logger = logging.getLogger("prescription_access")
    rx_logger.addHandler(rx_handler)

    logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO)
