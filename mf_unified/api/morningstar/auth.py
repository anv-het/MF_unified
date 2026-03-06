"""
Auto-refresh authentication — extracts bearer token from Morningstar using Selenium.
Automatically refreshes when token expires (401 errors).
"""

import logging
import time
import json
from typing import Optional

logger = logging.getLogger(__name__)


class TokenManager:
    """
    Manages Morningstar API authentication tokens.
    Uses Selenium to automatically extract tokens from browser network traffic.
    """

    def __init__(self):
        self.bearer_token: Optional[str] = None
        self.realtime_e: Optional[str] = None
        self.sal_content_type: str = "nNsGdN3REOnPMlKDShOYjlk6VYiEVLSdpfpXAm7o2Tk="
        self.driver = None
        self.token_expiry_time: Optional[float] = None
        self.token_lifetime = 3600  # Tokens typically last 1 hour

    def extract_tokens_from_browser(self, headless: bool = True) -> bool:
        """
        Launch browser, visit Morningstar, capture API request headers.
        """
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
        except ImportError:
            logger.error("Selenium not installed. Run: pip install selenium")
            return False

        logger.info("Launching browser to extract authentication tokens...")

        chrome_options = Options()
        if headless:
            chrome_options.add_argument("--headless=new")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")

        # Enable network logging
        chrome_options.set_capability("goog:loggingPrefs", {"performance": "ALL"})

        try:
            self.driver = webdriver.Chrome(options=chrome_options)
            logger.info("Browser launched")

            test_url = "https://www.morningstar.in/mutualfunds/f0gbr06s60/aditya-birla-sun-life-large-mid-cap-fund-growth/overview.aspx"
            logger.info(f"Navigating to: {test_url}")
            self.driver.get(test_url)

            logger.info("Waiting for API calls...")
            time.sleep(8)

            if self._extract_from_performance_logs():
                logger.info("Successfully extracted authentication tokens")
                self.token_expiry_time = time.time() + self.token_lifetime
                return True
            else:
                logger.error("Failed to extract tokens from browser logs")
                return False

        except Exception as e:
            logger.error(f"Error during token extraction: {e}")
            return False

        finally:
            if self.driver:
                self.driver.quit()
                self.driver = None
                logger.info("Browser closed")

    def _extract_from_performance_logs(self) -> bool:
        """Extract bearer token from Chrome performance logs."""
        try:
            logs = self.driver.get_log("performance")

            for entry in logs:
                log_data = json.loads(entry["message"])
                message = log_data.get("message", {})
                method = message.get("method", "")

                if method == "Network.requestWillBeSent":
                    params = message.get("params", {})
                    request = params.get("request", {})
                    url = request.get("url", "")
                    headers = request.get("headers", {})

                    if "us-api.morningstar.com" in url:
                        auth = headers.get("Authorization") or headers.get("authorization")
                        if auth and auth.startswith("Bearer "):
                            self.bearer_token = auth
                            logger.info(f"Extracted Bearer token: {auth[:50]}...")

                        realtime = headers.get("x-api-realtime-e")
                        if realtime:
                            self.realtime_e = realtime
                            logger.info(f"Extracted x-api-realtime-e: {realtime[:50]}...")

                        if self.bearer_token:
                            return True

            return False

        except Exception as e:
            logger.error(f"Error parsing performance logs: {e}")
            return False

    def is_token_expired(self) -> bool:
        if not self.bearer_token:
            return True
        if not self.token_expiry_time:
            return True
        return time.time() >= self.token_expiry_time

    def refresh_if_needed(self) -> bool:
        if self.is_token_expired():
            logger.warning("Token expired or missing — refreshing...")
            return self.extract_tokens_from_browser()
        return True

    def get_bearer_token(self) -> str:
        self.refresh_if_needed()
        return self.bearer_token or ""

    def get_realtime_e(self) -> str:
        return self.realtime_e or ""

    def get_sal_content_type(self) -> str:
        return self.sal_content_type

    def force_refresh(self) -> bool:
        logger.info("Forcing token refresh...")
        return self.extract_tokens_from_browser()


# Global token manager instance
_token_manager: Optional[TokenManager] = None


def get_token_manager() -> TokenManager:
    """Get or create the global token manager instance."""
    global _token_manager
    if _token_manager is None:
        _token_manager = TokenManager()
    return _token_manager


def ensure_valid_token() -> bool:
    """Ensure we have a valid authentication token."""
    manager = get_token_manager()
    return manager.refresh_if_needed()
