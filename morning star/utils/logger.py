"""
Logging setup for the project.
"""

import logging
import sys
from pathlib import Path
from utils import config


def setup_logging() -> None:
    """Configure root logger with console + file handlers."""
    log_level = getattr(logging, config.LOG_LEVEL.upper(), logging.INFO)

    # Ensure log directory exists
    log_dir = config.LOG_FILE_FULL_PATH.parent
    log_dir.mkdir(parents=True, exist_ok=True)

    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Clear existing handlers
    root_logger.handlers.clear()

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # File handler
    file_handler = logging.FileHandler(config.LOG_FILE_FULL_PATH, encoding="utf-8")
    file_handler.setLevel(log_level)
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    logging.info(f"Logging initialised — level={config.LOG_LEVEL}, file={config.LOG_FILE_FULL_PATH}")
