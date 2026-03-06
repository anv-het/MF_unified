"""
Dhan Session manager — creates and maintains a requests.Session that
mimics a real Chrome browser to avoid API blocking.
"""

from typing import Optional

import requests
from config.settings import DHAN_BASE_URL
from utils.logger import get_logger

logger = get_logger("dhan.session")

# ── Default Chrome-like headers ──
DEFAULT_HEADERS = {
    "Accept": "*/*",
    "Accept-Encoding": "gzip, deflate, br, zstd",
    "Accept-Language": "en-US,en;q=0.9",
    "Content-Type": "application/json; charset=UTF-8",
    "Origin": "https://dhan.co",
    "Referer": "https://dhan.co/",
    "Sec-CH-UA": '"Not:A-Brand";v="99", "Google Chrome";v="145", "Chromium";v="145"',
    "Sec-CH-UA-Mobile": "?0",
    "Sec-CH-UA-Platform": '"Windows"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-site",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/145.0.0.0 Safari/537.36"
    ),
}

# ── Retry / timeout config ──
MAX_RETRIES = 3
REQUEST_TIMEOUT = 30  # seconds


class DhanSessionManager:
    """
    Manages a persistent requests.Session with Chrome-like headers,
    cookie persistence, retry logic, and timeout handling.
    """

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        logger.info("Dhan session created with Chrome-like headers")

    # ──────────────────────────────────────────────
    def _warm_up(self) -> None:
        """
        Hit the dhan.co homepage once so the session picks up
        any cookies that the API might expect.
        """
        try:
            resp = self.session.get(
                "https://dhan.co/mutual-funds/",
                timeout=REQUEST_TIMEOUT,
            )
            logger.info(f"Warm-up GET status: {resp.status_code}")
        except requests.RequestException as exc:
            logger.warning(f"Warm-up request failed (non-fatal): {exc}")

    # ──────────────────────────────────────────────
    def post(self, url: str, payload: dict, retries: int = MAX_RETRIES) -> Optional[dict]:
        """
        POST JSON to *url* with automatic retry.
        Returns parsed JSON dict on success, None on failure.
        """
        for attempt in range(1, retries + 1):
            try:
                resp = self.session.post(
                    url,
                    json=payload,
                    timeout=REQUEST_TIMEOUT,
                )
                resp.raise_for_status()
                data = resp.json()
                logger.debug(f"POST {url} → {resp.status_code} (attempt {attempt})")
                return data

            except requests.exceptions.HTTPError as exc:
                logger.warning(
                    f"HTTP error {resp.status_code} on {url} "
                    f"(attempt {attempt}/{retries}): {exc}"
                )
            except requests.exceptions.ConnectionError as exc:
                logger.warning(
                    f"Connection error on {url} (attempt {attempt}/{retries}): {exc}"
                )
            except requests.exceptions.Timeout:
                logger.warning(
                    f"Timeout on {url} (attempt {attempt}/{retries})"
                )
            except requests.exceptions.RequestException as exc:
                logger.error(
                    f"Request failed on {url} (attempt {attempt}/{retries}): {exc}"
                )
            except ValueError:
                logger.error(f"Invalid JSON response from {url}")

        logger.error(f"All {retries} attempts failed for {url}")
        return None

    # ──────────────────────────────────────────────
    def close(self) -> None:
        """Close the underlying session."""
        self.session.close()
        logger.info("Dhan session closed")


def create_dhan_session(warm_up: bool = True) -> DhanSessionManager:
    """Factory helper – create a Dhan session, optionally warm it up."""
    sm = DhanSessionManager()
    if warm_up:
        sm._warm_up()
    return sm
