"""
Fund Detail API — fetches all detailed data for a single mutual fund
by calling multiple Dhan endpoints using the fund's identifiers
(ISIN code, BSE scheme code, CMOTS scheme code, etc.).
"""

from typing import Dict, Any, Optional
from config.settings import Endpoints, ENTITY_ID, SOURCE, TOKEN_ID
from api.session_manager import SessionManager
from utils.logger import get_logger
from utils.delay import random_delay

logger = get_logger("fund_detail_api")


# ─────────────────────────────────────────────────────────
# Payload builders
# ─────────────────────────────────────────────────────────

def _payload_new_search(isin_code: str) -> dict:
    return {
        "entity_id": ENTITY_ID,
        "source": SOURCE,
        "token_id": TOKEN_ID,
        "data": {
            "filedSearch": "",
            "search": "",
            "page": 0,
            "fieldSearchValue": "",
            "filter": {"dmfm_isin_code": isin_code},
            "sort": {"dmfm_scheme_3_year_return": "desc"},
            "tags_needed": "",
        },
    }


def _payload_regular_returns(bse_code: str) -> dict:
    return {
        "entity_id": ENTITY_ID,
        "source": SOURCE,
        "token_id": TOKEN_ID,
        "iv": "",
        "data": {"coCode": bse_code},
        "aes_key": "",
        "ip": "",
    }


def _payload_sector_allocation(isin_code: str) -> dict:
    return {
        "entity_id": "DhanWeb",
        "source": SOURCE,
        "token_id": TOKEN_ID,
        "data": {"scheme_isin": isin_code},
    }


def _payload_chart(cmots_code: str, period: str = "max") -> dict:
    return {
        "entity_id": ENTITY_ID,
        "source": SOURCE,
        "data": {
            "client_id": "",
            "sCode": cmots_code,
            "period": period,
        },
        "aes_key": "",
        "ip": "",
    }


def _payload_monthly_returns(cmots_code: str) -> dict:
    return {"data": {"mf_schcode": cmots_code}}


def _payload_yearly_returns(cmots_code: str) -> dict:
    return {"data": {"mf_schcode": cmots_code}}


def _payload_aum_details(cmots_code: str) -> dict:
    return {
        "token_id": "",
        "data": {"schemeCode": cmots_code},
        "source": SOURCE,
        "entity_id": "dhanMF",
    }


def _payload_asset_data(isin_code: str) -> dict:
    return {
        "entity_id": "OpenWeb",
        "source": SOURCE,
        "token_id": TOKEN_ID,
        "iv": "",
        "data": {"scheme_isin": [isin_code]},
    }


def _payload_nfo_details() -> dict:
    return {
        "entity_id": ENTITY_ID,
        "source": SOURCE,
        "token_id": TOKEN_ID,
        "data": {},
    }


def _payload_peer_comparison(subcategory: str) -> dict:
    return {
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


# ─────────────────────────────────────────────────────────
# Fetch helpers
# ─────────────────────────────────────────────────────────

def _safe_fetch(session: SessionManager, url: str, payload: dict, label: str) -> Optional[Any]:
    """POST and return the 'data' key, or None on failure."""
    resp = session.post(url, payload)
    if resp is None:
        logger.warning(f"{label}: request failed")
        return None
    if resp.get("status") == "success" or resp.get("data"):
        return resp.get("data")
    logger.warning(f"{label}: unexpected response — {resp.get('message', '')}")
    return resp.get("data")


# ─────────────────────────────────────────────────────────
# Main detail fetcher
# ─────────────────────────────────────────────────────────

def fetch_fund_details(
    session: SessionManager,
    isin_code: str,
    bse_scheme_code: str,
    cmots_scheme_code: str,
    scheme_name: str = "",
    inter_api_delay: tuple = (0.5, 1.5),
) -> Dict[str, Any]:
    """
    Fetch all available data for one fund from every API endpoint.
    Returns a merged dict keyed by API name.
    """
    fund_label = scheme_name or isin_code
    logger.info(f"Fetching details for: {fund_label}")

    result: Dict[str, Any] = {
        "isin_code": isin_code,
        "bse_scheme_code": bse_scheme_code,
        "cmots_scheme_code": cmots_scheme_code,
        "scheme_name": scheme_name,
    }

    # 1. NewSearchScript (full fund info — REGULAR + DIRECT)
    result["search_data"] = _safe_fetch(
        session, Endpoints.NEW_SEARCH_SCRIPT,
        _payload_new_search(isin_code), f"[{fund_label}] NewSearchScript"
    )
    random_delay(*inter_api_delay)

    # 2. Regular Returns
    if bse_scheme_code:
        result["regular_returns"] = _safe_fetch(
            session, Endpoints.REGULAR_RETURNS,
            _payload_regular_returns(bse_scheme_code), f"[{fund_label}] RegularReturns"
        )
        random_delay(*inter_api_delay)

    # 3. Sector Allocation
    result["sector_allocation"] = _safe_fetch(
        session, Endpoints.SECTOR_ALLOCATION,
        _payload_sector_allocation(isin_code), f"[{fund_label}] SectorAllocation"
    )
    random_delay(*inter_api_delay)

    # 4. Chart (NAV history)
    if cmots_scheme_code:
        result["chart"] = _safe_fetch(
            session, Endpoints.CHART,
            _payload_chart(cmots_scheme_code), f"[{fund_label}] Chart"
        )
        random_delay(*inter_api_delay)

    # 5. Monthly Returns
    if cmots_scheme_code:
        result["monthly_returns"] = _safe_fetch(
            session, Endpoints.MONTHLY_RETURNS,
            _payload_monthly_returns(cmots_scheme_code), f"[{fund_label}] MonthlyReturns"
        )
        random_delay(*inter_api_delay)

    # 6. Yearly Returns
    if cmots_scheme_code:
        result["yearly_returns"] = _safe_fetch(
            session, Endpoints.YEARLY_RETURNS,
            _payload_yearly_returns(cmots_scheme_code), f"[{fund_label}] YearlyReturns"
        )
        random_delay(*inter_api_delay)

    # 7. AUM Details
    if cmots_scheme_code:
        result["aum_details"] = _safe_fetch(
            session, Endpoints.AUM_DETAILS,
            _payload_aum_details(cmots_scheme_code), f"[{fund_label}] AumDetails"
        )
        random_delay(*inter_api_delay)

    # 8. Asset Data
    result["asset_data"] = _safe_fetch(
        session, Endpoints.ASSET_DATA,
        _payload_asset_data(isin_code), f"[{fund_label}] AssetData"
    )

    logger.info(f"Completed detail fetch for: {fund_label}")
    return result
