"""
Logger Setup
============
Configures consistent logging for the entire ETL pipeline.
  - Console handler : INFO level and above
  - File handler    : DEBUG level, rotating (5MB max, 3 backups)
  - Log file        : logs/etl_pipeline.log
"""
import logging
import os
from logging.handlers import RotatingFileHandler


def setup_logging(log_level: str = "INFO", log_dir: str = "logs") -> logging.Logger:
    os.makedirs(log_dir, exist_ok=True)

    fmt = "%(asctime)s | %(levelname)-8s | %(name)-30s | %(message)s"
    date_fmt = "%Y-%m-%d %H:%M:%S"
    formatter = logging.Formatter(fmt, datefmt=date_fmt)

    # Console handler
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(formatter)

    # Rotating file handler
    file_handler = RotatingFileHandler(
        os.path.join(log_dir, "etl_pipeline.log"),
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.handlers.clear()
    root.addHandler(console)
    root.addHandler(file_handler)

    logger = logging.getLogger("etl_pipeline")
    logger.info("Logging initialized | console=INFO | file=DEBUG")
    return logger
