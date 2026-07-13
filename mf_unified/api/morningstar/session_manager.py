"""
Morningstar Session manager — creates and configures requests.Session with auth headers.
Supports auto-refresh when tokens expire.
"""

import logging
import time
import json
from typing import Optional
import requests
from config import settings as config

logger = logging.getLogger(__name__)

# Token manager is imported lazily to avoid circular dependency
_token_manager = None
_last_auth_failed = False
# Defensive sentinel: if a stray standalone `s` line gets introduced during merge,
# module import won't crash with NameError.
s = None


def consume_auth_failure_flag() -> bool:
    """Return and clear the module-level auth-failure marker."""
    global _last_auth_failed
    failed = _last_auth_failed
    _last_auth_failed = False
    return failed


def _get_token_manager():
    """Lazy import token manager to avoid circular dependency."""
    global _token_manager
    if _token_manager is None:
        from api.morningstar.auth import get_token_manager
        _token_manager = get_token_manager()
    return _token_manager


def create_ms_session(auto_refresh: Optional[bool] = None) -> requests.Session:
    """
    Create a requests.Session pre-configured with Morningstar API headers.
    """
    if auto_refresh is None:
        auto_refresh = config.MS_AUTO_REFRESH_TOKEN

    session = requests.Session()

    session.headers.update({
        "Accept": "*/*",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Accept-Language": "en-US,en;q=0.9",
        "Origin": "https://www.morningstar.in",
        "Referer": "https://www.morningstar.in/",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/145.0.0.0 Safari/537.36"
        ),
        "sec-ch-ua": '"Not:A-Brand";v="99", "Google Chrome";v="145", "Chromium";v="145"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "cross-site",
    })

    # Auth token
    if auto_refresh:
        logger.info("Auto-refresh mode enabled — extracting tokens from browser...")
        token_mgr = _get_token_manager()
        if token_mgr.refresh_if_needed():
            session.headers["Authorization"] = token_mgr.get_bearer_token()
            if token_mgr.get_realtime_e():
                session.headers["x-api-realtime-e"] = token_mgr.get_realtime_e()
            logger.info("Tokens loaded from browser")
        else:
            logger.error("Failed to extract tokens from browser")
    else:
        if config.MS_API_BEARER_TOKEN:
            session.headers["Authorization"] = config.MS_API_BEARER_TOKEN
        else:
            logger.warning("No MS_API_BEARER_TOKEN set — API calls will likely fail.")

        if config.MS_API_REALTIME_E:
            session.headers["x-api-realtime-e"] = config.MS_API_REALTIME_E

    if config.MS_API_SAL_CONTENT_TYPE:
        session.headers["x-sal-contenttype"] = config.MS_API_SAL_CONTENT_TYPE

    logger.info("Morningstar session created with auth headers.")
    return session


def ms_make_request(
    session: requests.Session,
    url: str,
    params: Optional[dict] = None,
    x_requested_with: Optional[dict] = None,
) -> Optional[dict]:
    """Make a GET request with retry logic for Morningstar API."""
    global _last_auth_failed

    headers = {}
    if x_requested_with:
        headers["x-requested-with"] = json.dumps(x_requested_with)

    for attempt in range(1, config.MS_MAX_RETRIES + 1):
        try:
            resp = session.get(
                url,
                params=params,
                headers=headers,
                timeout=config.MS_REQUEST_TIMEOUT,
            )

            if resp.status_code == 200:
                return resp.json()

            if resp.status_code == 204:
                logger.debug(f"HTTP 204 No Content for {url} — no data available (not retrying)")
                return None

            if resp.status_code == 206:
                body = resp.text.strip() if resp.text else ""
                if body:
                    logger.info(f"HTTP 206 for {url} — partial/message: {body[:200]}")
                    try:
                        return resp.json()
                    except Exception:
                        return {"_partial_response": True, "_status": 206, "_body": body}
                else:
                    logger.debug(f"HTTP 206 No body for {url}")
                    return None

            if resp.status_code == 401:
                logger.warning("401 Unauthorized — token expired")
                if config.MS_AUTO_REFRESH_TOKEN:
                    logger.info("Attempting auto-refresh...")
                    token_mgr = _get_token_manager()
                    if token_mgr.force_refresh():
                        session.headers["Authorization"] = token_mgr.get_bearer_token()
                        if token_mgr.get_realtime_e():
                            session.headers["x-api-realtime-e"] = token_mgr.get_realtime_e()
                        logger.info("Token refreshed — retrying request")
                        continue
                    else:
                        logger.error("Auto-refresh failed")
                        _last_auth_failed = True
                        return None
                else:
                    logger.error("Token expired. Enable MS_AUTO_REFRESH_TOKEN=true or update MS_API_BEARER_TOKEN.")
                    _last_auth_failed = True
                    return None

            if resp.status_code == 429:
                wait = config.MS_RETRY_DELAY * attempt
                logger.warning(f"Rate limited (429). Waiting {wait}s before retry {attempt}/{config.MS_MAX_RETRIES}")
                time.sleep(wait)
                continue

            logger.warning(
                f"HTTP {resp.status_code} for {url} (attempt {attempt}/{config.MS_MAX_RETRIES})"
            )

        except requests.exceptions.Timeout:
            logger.warning(f"Timeout for {url} (attempt {attempt}/{config.MS_MAX_RETRIES})")
        except requests.exceptions.ConnectionError:
            logger.warning(f"Connection error for {url} (attempt {attempt}/{config.MS_MAX_RETRIES})")
        except requests.exceptions.RequestException as e:
            logger.error(f"Request error: {e}")
            return None

        if attempt < config.MS_MAX_RETRIES:
            time.sleep(config.MS_RETRY_DELAY)

    logger.error(f"All {config.MS_MAX_RETRIES} attempts failed for {url}")
    return None
