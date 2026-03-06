"""
Dhan Fund Detail API — fetches all detailed data for a single mutual fund
by calling multiple Dhan endpoints using the fund's identifiers.
"""

from typing import Dict, Any, Optional
from config.settings import DhanEndpoints, DHAN_ENTITY_ID, DHAN_SOURCE, DHAN_TOKEN_ID
from api.dhan.session_manager import DhanSessionManager
from utils.logger import get_logger
from utils.delay import random_delay

logger = get_logger("dhan.fund_detail")


# ─────────────────────────────────────────────────────────
# Payload builders
# ─────────────────────────────────────────────────────────

def _payload_new_search(isin_code: str) -> dict:
    return {
        "entity_id": DHAN_ENTITY_ID,
        "source": DHAN_SOURCE,
        "token_id": DHAN_TOKEN_ID,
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
        "entity_id": DHAN_ENTITY_ID,
        "source": DHAN_SOURCE,
        "token_id": DHAN_TOKEN_ID,
        "iv": "",
        "data": {"coCode": bse_code},
        "aes_key": "",
        "ip": "",
    }


def _payload_sector_allocation(isin_code: str) -> dict:
    return {
        "entity_id": "DhanWeb",
        "source": DHAN_SOURCE,
        "token_id": DHAN_TOKEN_ID,
        "data": {"scheme_isin": isin_code},
    }


def _payload_chart(cmots_code: str, period: str = "max") -> dict:
    return {
        "entity_id": DHAN_ENTITY_ID,
        "source": DHAN_SOURCE,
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
        "source": DHAN_SOURCE,
        "entity_id": "dhanMF",
    }


def _payload_asset_data(isin_code: str) -> dict:
    return {
        "entity_id": "OpenWeb",
        "source": DHAN_SOURCE,
        "token_id": DHAN_TOKEN_ID,
        "iv": "",
        "data": {"scheme_isin": [isin_code]},
    }


# ─────────────────────────────────────────────────────────
# Fetch helpers
# ─────────────────────────────────────────────────────────

def _safe_fetch(session: DhanSessionManager, url: str, payload: dict, label: str) -> Optional[Any]:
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
    session: DhanSessionManager,
    isin_code: str,
    bse_scheme_code: str,
    cmots_scheme_code: str,
    scheme_name: str = "",
    inter_api_delay: tuple = (0.5, 1.5),
) -> Dict[str, Any]:
    """
    Fetch all available data for one fund from every Dhan API endpoint.
    Returns a merged dict keyed by API name.
    """
    fund_label = scheme_name or isin_code
    logger.info(f"Fetching Dhan details for: {fund_label}")

    result: Dict[str, Any] = {
        "source": "dhan",
        "isin_code": isin_code,
        "bse_scheme_code": bse_scheme_code,
        "cmots_scheme_code": cmots_scheme_code,
        "scheme_name": scheme_name,
    }

    # 1. NewSearchScript (full fund info)
    result["search_data"] = _safe_fetch(
        session, DhanEndpoints.NEW_SEARCH_SCRIPT,
        _payload_new_search(isin_code), f"[{fund_label}] NewSearchScript"
    )
    random_delay(*inter_api_delay)

    # 2. Regular Returns
    if bse_scheme_code:
        result["regular_returns"] = _safe_fetch(
            session, DhanEndpoints.REGULAR_RETURNS,
            _payload_regular_returns(bse_scheme_code), f"[{fund_label}] RegularReturns"
        )
        random_delay(*inter_api_delay)

    # 3. Sector Allocation
    result["sector_allocation"] = _safe_fetch(
        session, DhanEndpoints.SECTOR_ALLOCATION,
        _payload_sector_allocation(isin_code), f"[{fund_label}] SectorAllocation"
    )
    random_delay(*inter_api_delay)

    # 4. Chart (NAV history)
    if cmots_scheme_code:
        result["chart"] = _safe_fetch(
            session, DhanEndpoints.CHART,
            _payload_chart(cmots_scheme_code), f"[{fund_label}] Chart"
        )
        random_delay(*inter_api_delay)

    # 5. Monthly Returns
    if cmots_scheme_code:
        result["monthly_returns"] = _safe_fetch(
            session, DhanEndpoints.MONTHLY_RETURNS,
            _payload_monthly_returns(cmots_scheme_code), f"[{fund_label}] MonthlyReturns"
        )
        random_delay(*inter_api_delay)

    # 6. Yearly Returns
    if cmots_scheme_code:
        result["yearly_returns"] = _safe_fetch(
            session, DhanEndpoints.YEARLY_RETURNS,
            _payload_yearly_returns(cmots_scheme_code), f"[{fund_label}] YearlyReturns"
        )
        random_delay(*inter_api_delay)

    # 7. AUM Details
    if cmots_scheme_code:
        result["aum_details"] = _safe_fetch(
            session, DhanEndpoints.AUM_DETAILS,
            _payload_aum_details(cmots_scheme_code), f"[{fund_label}] AumDetails"
        )
        random_delay(*inter_api_delay)

    # 8. Asset Data
    result["asset_data"] = _safe_fetch(
        session, DhanEndpoints.ASSET_DATA,
        _payload_asset_data(isin_code), f"[{fund_label}] AssetData"
    )

    logger.info(f"Completed Dhan detail fetch for: {fund_label}")
    return result
