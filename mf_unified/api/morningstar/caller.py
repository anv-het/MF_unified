"""
Morningstar API Caller — orchestrates calling all enabled APIs for a fund.
"""

import logging
import re
import time
import json
from pathlib import Path
from typing import Optional, List, Dict, Set

import requests

from config import settings as config
from api.morningstar.session_manager import ms_make_request
from api.morningstar.endpoints import (
    ENDPOINTS,
    get_url,
    get_params,
    get_x_requested_with,
)

logger = logging.getLogger(__name__)


def fetch_fund_data(
    session: requests.Session,
    sec_id: str,
    fund_name: str = "",
    fund_code: str = "",
    slug: str = "",
    fund_house: str = "",
    category: str = "",
    latest_nav: str = "",
    nav_date: str = "",
) -> dict:
    """
    Fetch all enabled Morningstar API data for a single fund.
    """
    fund_data = {
        "source": "morningstar",
        "fund_name": fund_name,
        "fund_code": fund_code,
        "sec_id": sec_id,
        "slug": slug,
        "fund_house": fund_house,
        "category": category,
        "latest_nav": latest_nav,
        "nav_date": nav_date,
        "api_data": {},
        "api_errors": {},
    }

    enabled_apis = config.ms_get_enabled_apis()
    total = len(enabled_apis)

    for idx, api_name in enumerate(enabled_apis, 1):
        logger.info(f"  [{idx}/{total}] Calling {api_name} for {sec_id}...")

        try:
            if api_name == "market_volatility":
                fund_data["api_data"][api_name] = _fetch_market_volatility_multi_year(
                    session, sec_id
                )
            else:
                result = _call_api(session, api_name, sec_id)
                if result is not None:
                    fund_data["api_data"][api_name] = result
                else:
                    fund_data["api_errors"][api_name] = "No data returned"

        except Exception as e:
            logger.error(f"  Error calling {api_name}: {e}")
            fund_data["api_errors"][api_name] = str(e)

        if idx < total:
            time.sleep(config.MS_REQUEST_DELAY)

    success_count = len(fund_data["api_data"])
    error_count = len(fund_data["api_errors"])
    logger.info(
        f"  Completed {sec_id}: {success_count} OK, {error_count} errors out of {total} APIs"
    )

    return fund_data


def _call_api(session: requests.Session, api_name: str, sec_id: str) -> Optional[dict]:
    """Call a single API endpoint."""
    url = get_url(api_name, sec_id)
    params = get_params(api_name, sec_id)
    x_req = get_x_requested_with(api_name)
    return ms_make_request(session, url, params=params, x_requested_with=x_req)


def _fetch_market_volatility_multi_year(
    session: requests.Session, sec_id: str
) -> dict:
    """Fetch market volatility data for each configured year (3, 5, 10)."""
    results = {}
    for year in config.MS_MARKET_VOLATILITY_YEARS:
        url = get_url("market_volatility", sec_id)
        params = get_params("market_volatility", sec_id, year=str(year))
        x_req = get_x_requested_with("market_volatility")

        data = ms_make_request(session, url, params=params, x_requested_with=x_req)
        if data is not None:
            results[f"year_{year}"] = data
        else:
            results[f"year_{year}"] = {"error": "No data returned"}

        time.sleep(config.MS_REQUEST_DELAY)

    return results


def get_completed_fund_codes(output_dir: Optional[Path] = None) -> Set[str]:
    """
    Scan the data/funds/ directory and return a set of fund_codes
    that have already been successfully saved.
    """
    if output_dir is None:
        output_dir = config.FUNDS_DIR

    completed = set()
    if not output_dir.exists():
        return completed

    for json_file in output_dir.glob("*.json"):
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            code = data.get("fund_code", "") or data.get("sec_id", "") or data.get("isin_code", "")
            if code:
                completed.add(code)
        except Exception:
            continue

    return completed
