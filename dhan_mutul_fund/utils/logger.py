"""
Logging utility — writes to both console and date-stamped log file.
"""

import logging
import sys
from datetime import datetime
from config.settings import LOGS_DIR, LOG_LEVEL


def get_logger(name: str = "mf_scraper") -> logging.Logger:
    """
    Returns a logger that writes to:
      - Console (stdout)
      - logs/<YYYY-MM-DD_HH-MM-SS>.log
    """
    logger = logging.getLogger(name)

    if logger.handlers:
        return logger

    level = getattr(logging, LOG_LEVEL.upper(), logging.INFO)
    logger.setLevel(level)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # ── Console handler ──
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # ── File handler (date + time stamped) ──
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_file = LOGS_DIR / f"{timestamp}.log"
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    logger.info(f"Logger initialized — writing to {log_file}")
    return logger
