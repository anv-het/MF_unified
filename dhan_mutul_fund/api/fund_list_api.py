"""
Fund List API — fetches the complete paginated list of mutual funds
from the SearchScript endpoint.
"""

from typing import List, Dict, Any
from config.settings import (
    Endpoints, PAGE_SIZE, ENTITY_ID, SOURCE, TOKEN_ID,
)
from api.session_manager import SessionManager
from utils.logger import get_logger
from utils.delay import random_delay

logger = get_logger("fund_list_api")


def _build_search_payload(page: int, page_size: int, filter_dict: Dict[str, Any]) -> dict:
    """Build the SearchScript request payload for a given page with an optional filter."""
    return {
        "entity_id": ENTITY_ID,
        "source": SOURCE,
        "token_id": TOKEN_ID,
        "data": {
            "filedSearch": "",
            "search": "",
            "page": page,
            "fieldSearchValue": "",
            "filter": filter_dict,  # Use the provided filter_dict
            "size": page_size,
            "sort": {"dmfm_scheme_3_year_return": "desc"},
            "tags_needed": "",
        },
    }


def fetch_all_funds(
    session: SessionManager,
    page_size: int = PAGE_SIZE,
    filter_payload: Dict[str, Any] = None, # New argument for filtering
) -> List[Dict[str, Any]]:
    """
    Paginate through SearchScript to collect ALL mutual fund records.
    Optionally apply a filter to the search payload.
    Returns a list of fund dicts.
    """
    all_funds: List[Dict[str, Any]] = []
    page = 0
    filter_dict = filter_payload if filter_payload is not None else {}

    while True:
        payload = _build_search_payload(page, page_size, filter_dict) # Pass filter_dict here
        logger.info(f"Fetching fund list — page {page}  (collected so far: {len(all_funds)})")

        resp = session.post(Endpoints.SEARCH_SCRIPT, payload)

        if resp is None:
            logger.error(f"Failed to fetch page {page}. Stopping pagination.")
            break

        data = resp.get("data", [])
        if not data:
            logger.info(f"No more data on page {page}. Pagination complete.")
            break

        all_funds.extend(data)
        logger.info(f"Page {page}: received {len(data)} records")

        # If we got fewer than page_size, we've reached the last page
        if len(data) < page_size:
            logger.info("Last page reached (partial page).")
            break

        page += 1
        random_delay(1, 3)  # short delay between list pages

    logger.info(f"Total funds fetched: {len(all_funds)}")
    return all_funds


def extract_fund_identifiers(funds: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """
    Extract key identifiers from each fund record for downstream use.
    Returns list of dicts with isin_code, scheme_name, bse_scheme_code,
    cmots_scheme_code, seo_symbol, scheme_plan, subcategory_name, category_name.
    """
    identifiers = []
    for fund in funds:
        entry = {
            "isin_code": fund.get("dmfm_isin_code", ""),
            "scheme_name": fund.get("dmfm_scheme_name", "") or fund.get("dmfm_custom_scheme_name", ""),
            "bse_scheme_code": fund.get("dmfm_bse_scheme_code", ""),
            "cmots_scheme_code": fund.get("dmfm_cmots_scheme_code", ""),
            "seo_symbol": fund.get("dmfm_seo_symbol", ""),
            "scheme_plan": fund.get("dmfm_scheme_plan", ""),
            "subcategory_name": fund.get("dmfm_subcategory_name", ""),
            "category_name": fund.get("dmfm_category_name", ""),
        }
        identifiers.append(entry)
    return identifiers


# ─────────────────────────────────────────────────────────
# Smart Range Fetcher (only fetches pages needed)
# ─────────────────────────────────────────────────────────

def fetch_funds_range(
    session: SessionManager,
    start_idx: int,
    end_idx: int,
    page_size: int = PAGE_SIZE,
    filter_dict: Dict[str, Any] = None,
) -> List[Dict[str, Any]]:
    """
    Fetch ONLY the API pages needed to cover funds[start_idx:end_idx].
    Dramatically faster than fetch_all_funds when you only need a slice.

    E.g. start=425, end=430, page_size=15 → fetches page 28 only.
    """
    filter_dict = filter_dict or {}
    start_page = start_idx // page_size
    end_page = (end_idx - 1) // page_size if end_idx > 0 else 0

    logger.info(
        f"Smart pagination: fetching pages {start_page}–{end_page} "
        f"for fund range [{start_idx}:{end_idx}]"
    )

    all_page_data: List[Dict[str, Any]] = []

    for page_num in range(start_page, end_page + 1):
        payload = _build_search_payload(page_num, page_size, filter_dict)
        logger.info(f"Fetching page {page_num} ...")

        resp = session.post(Endpoints.SEARCH_SCRIPT, payload)
        if resp is None:
            logger.error(f"Failed to fetch page {page_num}")
            break

        data = resp.get("data", [])
        if not data:
            logger.info(f"No data on page {page_num}. Range may exceed total funds.")
            break

        all_page_data.extend(data)
        logger.info(f"Page {page_num}: received {len(data)} records")

        if len(data) < page_size:
            break

        if page_num < end_page:
            random_delay(1, 3)

    # Slice within the combined page data to get the exact range
    first_page_offset = start_idx - (start_page * page_size)
    desired_count = end_idx - start_idx
    result = all_page_data[first_page_offset : first_page_offset + desired_count]

    logger.info(
        f"Smart pagination complete: {len(result)} funds from "
        f"{end_page - start_page + 1} page(s)"
    )
    return result


# ─────────────────────────────────────────────────────────
# Name Search
# ─────────────────────────────────────────────────────────

def search_funds(
    session: SessionManager,
    query: str,
    page_size: int = PAGE_SIZE,
) -> List[Dict[str, Any]]:
    """
    Search funds by name using the API's 'search' parameter.
    Returns all matching fund records.
    """
    all_funds: List[Dict[str, Any]] = []
    page = 0

    while True:
        payload = _build_search_payload(page, page_size, {})
        payload["data"]["search"] = query  # inject the search term

        logger.info(f"Searching '{query}' — page {page} (found so far: {len(all_funds)})")
        resp = session.post(Endpoints.SEARCH_SCRIPT, payload)

        if resp is None:
            logger.error(f"Search failed on page {page}")
            break

        data = resp.get("data", [])
        if not data:
            break

        all_funds.extend(data)
        logger.info(f"Page {page}: received {len(data)} records")

        if len(data) < page_size:
            break

        page += 1
        random_delay(1, 3)

    logger.info(f"Search '{query}': total {len(all_funds)} funds found")
    return all_funds


# ─────────────────────────────────────────────────────────
# NFO Details
# ─────────────────────────────────────────────────────────

def fetch_nfo_list(session: SessionManager) -> List[Dict[str, Any]]:
    """Fetch all NFO (New Fund Offer) details."""
    payload = {
        "entity_id": ENTITY_ID,
        "source": SOURCE,
        "token_id": TOKEN_ID,
        "data": {},
    }
    logger.info("Fetching NFO details ...")
    resp = session.post(Endpoints.NFO_DETAILS, payload)

    if resp is None:
        logger.error("Failed to fetch NFO details")
        return []

    data = resp.get("data", [])
    logger.info(f"NFO: received {len(data)} records")
    return data


# ─────────────────────────────────────────────────────────
# Peer Comparison
# ─────────────────────────────────────────────────────────

def fetch_peer_comparison(
    session: SessionManager,
    subcategory: str,
) -> List[Dict[str, Any]]:
    """
    Fetch peer-comparison funds for a given subcategory.
    Uses SearchScript with subcategory filter and large page size,
    sorted by AUM descending.
    """
    payload = {
        "entity_id": "Dhanweb",
        "source": SOURCE,
        "data": {
            "filedSearch": "",
            "search": "",
            "page": 0,
            "fieldSearchValue": "",
            "filter": {"dmfm_subcategory_name": subcategory},
            "size": "1500",
            "sort": {"dmfm_scheme_aum": "desc"},
            "tags_needed": "",
        },
    }
    logger.info(f"Fetching peer comparison for: {subcategory}")
    resp = session.post(Endpoints.SEARCH_SCRIPT, payload)

    if resp is None:
        logger.error("Failed to fetch peer comparison")
        return []

    data = resp.get("data", [])
    logger.info(f"Peer comparison: received {len(data)} records for '{subcategory}'")
    return data
