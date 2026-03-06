"""
Random delay utility for anti-blocking / rate-limit protection.
"""

import time
import random
from config.settings import MIN_DELAY, MAX_DELAY
from utils.logger import get_logger

logger = get_logger("delay")


def random_delay(min_sec: float = None, max_sec: float = None) -> float:
    """
    Sleep for a random duration between min_sec and max_sec.
    Defaults come from .env via settings.
    Returns the actual sleep duration.
    """
    lo = min_sec if min_sec is not None else MIN_DELAY
    hi = max_sec if max_sec is not None else MAX_DELAY
    duration = random.uniform(lo, hi)
    logger.debug(f"Sleeping {duration:.2f}s ...")
    time.sleep(duration)
    return duration
