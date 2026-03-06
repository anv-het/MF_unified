"""
API Caller - orchestrates calling all enabled Morningstar APIs for a fund.
"""

import logging
import re
import time
import json
from pathlib import Path
from typing import Optional, List, Dict, Set

import requests

from utils import config
from utils.session import make_request
from api.endpoints import (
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
    Fetch all enabled API data for a single fund.

    Args:
        session: Authenticated requests.Session.
        sec_id: Morningstar Security ID (e.g. F0GBR06S60).
        fund_name: Human-readable fund name.
        fund_code: Fund code from CSV.
        slug: URL slug from CSV.
        fund_house: Fund house name.
        category: Fund category from factsheet (e.g. Equity - Other).
        latest_nav: Latest NAV value from factsheet.
        nav_date: NAV date from factsheet (e.g. Feb 26, 2026).

    Returns:
        Dict with fund metadata + nested API response data.
    """
    fund_data = {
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

    enabled_apis = config.get_enabled_apis()
    total = len(enabled_apis)

    for idx, api_name in enumerate(enabled_apis, 1):
        logger.info(f"  [{idx}/{total}] Calling {api_name} for {sec_id}...")

        try:
            # Special handling for market_volatility — call for multiple years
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

        # Rate-limit delay between API calls
        if idx < total:
            time.sleep(config.REQUEST_DELAY)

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

    return make_request(session, url, params=params, x_requested_with=x_req)


def _fetch_market_volatility_multi_year(
    session: requests.Session, sec_id: str
) -> dict:
    """
    Fetch market volatility data for each configured year (3, 5, 10).
    Returns dict keyed by year.
    """
    results = {}
    for year in config.MARKET_VOLATILITY_YEARS:
        url = get_url("market_volatility", sec_id)
        params = get_params("market_volatility", sec_id, year=str(year))
        x_req = get_x_requested_with("market_volatility")

        data = make_request(session, url, params=params, x_requested_with=x_req)
        if data is not None:
            results[f"year_{year}"] = data
        else:
            results[f"year_{year}"] = {"error": "No data returned"}

        time.sleep(config.REQUEST_DELAY)

    return results


def sanitize_filename(name: str) -> str:
    """
    Sanitize a fund name into a safe filename.
    - Replace characters invalid on Windows/Linux with underscores.
    - Collapse multiple underscores/spaces into a single underscore.
    - Strip leading/trailing whitespace and dots.
    - Truncate to 200 chars to avoid OS path limits.
    """
    # Replace characters that are illegal in filenames
    safe = re.sub(r'[<>:"/\\|?*]', '_', name)
    # Replace multiple spaces/underscores with single underscore
    safe = re.sub(r'[\s_]+', '_', safe)
    # Strip leading/trailing dots, underscores, spaces
    safe = safe.strip('. _')
    # Truncate to 200 chars
    if len(safe) > 200:
        safe = safe[:200]
    return safe


def get_fund_filename(fund_data: dict) -> str:
    """
    Build the JSON filename for a fund: uses fund_name if available, else fund_code.
    Returns filename WITHOUT .json extension.
    """
    name = fund_data.get("fund_name", "").strip()
    if name:
        return sanitize_filename(name)
    code = fund_data.get("fund_code", fund_data.get("sec_id", "unknown"))
    return sanitize_filename(code)


def get_completed_fund_codes(output_dir: Optional[Path] = None) -> Set[str]:
    """
    Scan the output/funds/ directory and return a set of fund_codes
    that have already been successfully saved (by reading the JSON files).
    """
    if output_dir is None:
        output_dir = config.OUTPUT_FULL_PATH / "funds"

    completed = set()
    if not output_dir.exists():
        return completed

    for json_file in output_dir.glob("*.json"):
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            code = data.get("fund_code", "") or data.get("sec_id", "")
            if code:
                completed.add(code)
        except Exception:
            # Skip corrupt / unreadable files
            continue

    return completed


def save_fund_json(fund_data: dict, output_dir: Optional[Path] = None) -> Path:
    """
    Save a single fund's complete data to a JSON file.
    Filename is the sanitized fund name (e.g. "HDFC_Top_100_Fund_Growth.json").

    Args:
        fund_data: Complete fund data dict from fetch_fund_data.
        output_dir: Directory to save in. Defaults to config OUTPUT_DIR/funds/.

    Returns:
        Path to saved file.
    """
    if output_dir is None:
        output_dir = config.OUTPUT_FULL_PATH / "funds"

    output_dir.mkdir(parents=True, exist_ok=True)

    # Use sanitized fund name as filename
    filename = get_fund_filename(fund_data)
    filepath = output_dir / f"{filename}.json"

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(fund_data, f, indent=2, ensure_ascii=False)

    logger.info(f"  Saved: {filepath}")
    return filepath


def save_all_funds_json(all_funds_data: List[dict], output_dir: Optional[Path] = None) -> Path:
    """
    Save a combined JSON with ALL funds' data.

    Args:
        all_funds_data: List of fund data dicts.
        output_dir: Directory to save in.

    Returns:
        Path to saved combined file.
    """
    if output_dir is None:
        output_dir = config.OUTPUT_FULL_PATH

    output_dir.mkdir(parents=True, exist_ok=True)

    filepath = output_dir / "morningstar_all_funds_data.json"

    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(all_funds_data, f, indent=2, ensure_ascii=False)

    logger.info(f"Saved combined data: {filepath} ({len(all_funds_data)} funds)")
    return filepath
