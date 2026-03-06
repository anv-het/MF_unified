"""
Session manager - creates and configures requests.Session with auth headers.
Supports auto-refresh when tokens expire.
"""

import logging
import time
from typing import Optional
import requests
from utils import config

logger = logging.getLogger(__name__)

# Token manager is imported lazily to avoid circular dependency
_token_manager = None


def _get_token_manager():
    """Lazy import token manager to avoid circular dependency."""
    global _token_manager
    if _token_manager is None:
        from utils.auth import get_token_manager
        _token_manager = get_token_manager()
    return _token_manager


def create_session(auto_refresh: Optional[bool] = None) -> requests.Session:
    """
    Create a requests.Session pre-configured with Morningstar API headers.
    
    Args:
        auto_refresh: Enable auto token refresh. If None, uses config.AUTO_REFRESH_TOKEN.
    
    Returns:
        Configured requests.Session ready for API calls.
    """
    if auto_refresh is None:
        auto_refresh = config.AUTO_REFRESH_TOKEN

    session = requests.Session()

    # --- Standard headers matching browser requests ---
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

    # --- Auth token ---
    if auto_refresh:
        logger.info("Auto-refresh mode enabled — extracting tokens from browser...")
        token_mgr = _get_token_manager()
        if token_mgr.refresh_if_needed():
            session.headers["Authorization"] = token_mgr.get_bearer_token()
            if token_mgr.get_realtime_e():
                session.headers["x-api-realtime-e"] = token_mgr.get_realtime_e()
            logger.info("✓ Tokens loaded from browser")
        else:
            logger.error("Failed to extract tokens from browser")
    else:
        # Manual mode - use tokens from .env
        if config.API_BEARER_TOKEN:
            session.headers["Authorization"] = config.API_BEARER_TOKEN
        else:
            logger.warning("No API_BEARER_TOKEN set — API calls will likely fail.")

        if config.API_REALTIME_E:
            session.headers["x-api-realtime-e"] = config.API_REALTIME_E

    # --- Morningstar-specific headers ---
    if config.API_SAL_CONTENT_TYPE:
        session.headers["x-sal-contenttype"] = config.API_SAL_CONTENT_TYPE

    logger.info("Session created with auth headers.")
    return session


def make_request(
    session: requests.Session,
    url: str,
    params: Optional[dict] = None,
    x_requested_with: Optional[dict] = None,
) -> Optional[dict]:
    """
    Make a GET request with retry logic.

    Args:
        session: Configured requests.Session.
        url: Full API URL.
        params: Optional query parameters.
        x_requested_with: Optional x-requested-with JSON header override.

    Returns:
        Parsed JSON response dict, or None on failure.
    """
    headers = {}
    if x_requested_with:
        import json
        headers["x-requested-with"] = json.dumps(x_requested_with)

    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            resp = session.get(
                url,
                params=params,
                headers=headers,
                timeout=config.REQUEST_TIMEOUT,
            )

            if resp.status_code == 200:
                return resp.json()

            # --- HTTP 204 No Content ---
            # Server says "success but nothing to return".
            # This is NOT a transient error — retrying won't help.
            # Common for factorProfile on Indian funds that lack factor data.
            if resp.status_code == 204:
                logger.debug(f"HTTP 204 No Content for {url} — no data available (not retrying)")
                return None

            # --- HTTP 206 Partial Content ---
            # Server returned partial data or an error message in the body.
            # Capture whatever was sent and return it.
            if resp.status_code == 206:
                body = resp.text.strip() if resp.text else ""
                if body:
                    logger.info(f"HTTP 206 for {url} — partial/message: {body[:200]}")
                    # Try to parse as JSON first
                    try:
                        return resp.json()
                    except Exception:
                        return {"_partial_response": True, "_status": 206, "_body": body}
                else:
                    logger.debug(f"HTTP 206 No body for {url}")
                    return None

            if resp.status_code == 401:
                logger.warning("401 Unauthorized — token expired")
                
                # Try to auto-refresh token if enabled
                if config.AUTO_REFRESH_TOKEN:
                    logger.info("Attempting auto-refresh...")
                    token_mgr = _get_token_manager()
                    if token_mgr.force_refresh():
                        # Update session with new token
                        session.headers["Authorization"] = token_mgr.get_bearer_token()
                        if token_mgr.get_realtime_e():
                            session.headers["x-api-realtime-e"] = token_mgr.get_realtime_e()
                        logger.info("Token refreshed — retrying request")
                        continue  # Retry with new token
                    else:
                        logger.error("Auto-refresh failed")
                        return None
                else:
                    logger.error("Token expired. Enable AUTO_REFRESH_TOKEN=true in .env or update API_BEARER_TOKEN manually")
                    return None

            if resp.status_code == 429:
                wait = config.RETRY_DELAY * attempt
                logger.warning(f"Rate limited (429). Waiting {wait}s before retry {attempt}/{config.MAX_RETRIES}")
                time.sleep(wait)
                continue

            logger.warning(
                f"HTTP {resp.status_code} for {url} (attempt {attempt}/{config.MAX_RETRIES})"
            )

        except requests.exceptions.Timeout:
            logger.warning(f"Timeout for {url} (attempt {attempt}/{config.MAX_RETRIES})")
        except requests.exceptions.ConnectionError:
            logger.warning(f"Connection error for {url} (attempt {attempt}/{config.MAX_RETRIES})")
        except requests.exceptions.RequestException as e:
            logger.error(f"Request error: {e}")
            return None

        if attempt < config.MAX_RETRIES:
            time.sleep(config.RETRY_DELAY)

    logger.error(f"All {config.MAX_RETRIES} attempts failed for {url}")
    return None
