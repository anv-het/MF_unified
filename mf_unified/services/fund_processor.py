"""
Fund Processor — orchestrates fetching details for each fund from
the chosen source (Dhan or Morningstar), with automatic fallback
when data completeness falls below the configured threshold.
"""

from typing import List, Dict, Any, Optional
from config.settings import (
    START_INDEX, END_INDEX, PRIMARY_SOURCE,
    FALLBACK_ENABLED, FALLBACK_THRESHOLD,
)
from services.json_saver import save_fund_detail
from services.mongo_service import upsert_fund
from utils.delay import random_delay
from utils.logger import get_logger

logger = get_logger("fund_processor")


# ─────────────────────────────────────────────────────────
# Data completeness check
# ─────────────────────────────────────────────────────────

def _compute_data_completeness(detail: Dict[str, Any]) -> float:
    """
    Compute what percentage of expected data fields are present / non-None.
    Returns a float 0–100.

    For Dhan: checks the 8 known API data keys.
    For Morningstar: checks api_data dict size vs enabled APIs.
    """
    source = detail.get("source", "")

    if source == "dhan":
        expected_keys = [
            "search_data", "regular_returns", "sector_allocation",
            "chart", "monthly_returns", "yearly_returns",
            "aum_details", "asset_data",
        ]
        filled = sum(1 for k in expected_keys if detail.get(k) is not None)
        return (filled / len(expected_keys)) * 100

    elif source == "morningstar":
        api_data = detail.get("api_data", {})
        api_errors = detail.get("api_errors", {})
        total_called = len(api_data) + len(api_errors)
        if total_called == 0:
            return 0.0
        return (len(api_data) / total_called) * 100

    # Unknown source — consider fully complete
    return 100.0


# ─────────────────────────────────────────────────────────
# Dhan fund processor
# ─────────────────────────────────────────────────────────

def _process_fund_dhan(dhan_session, fund_id: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """Fetch full details for one fund from Dhan API."""
    from api.dhan.fund_detail_api import fetch_fund_details

    isin = fund_id.get("isin_code", "")
    name = fund_id.get("scheme_name", "")
    bse_code = fund_id.get("bse_scheme_code", "")
    cmots_code = fund_id.get("cmots_scheme_code", "")

    if not isin:
        logger.warning(f"Skipping — no ISIN code for {name}")
        return None

    return fetch_fund_details(
        session=dhan_session,
        isin_code=isin,
        bse_scheme_code=bse_code,
        cmots_scheme_code=cmots_code,
        scheme_name=name,
    )


# ─────────────────────────────────────────────────────────
# Morningstar fund processor
# ─────────────────────────────────────────────────────────

def _process_fund_morningstar(ms_session, fund_info: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """Fetch full details for one fund from Morningstar API."""
    from api.morningstar.caller import fetch_fund_data

    fund_code = fund_info.get("fund_code", "")
    if not fund_code:
        logger.warning(f"Skipping — no fund_code for {fund_info.get('fund_name', '?')}")
        return None

    return fetch_fund_data(
        session=ms_session,
        sec_id=fund_code,
        fund_name=fund_info.get("fund_name", ""),
        fund_code=fund_code,
        slug=fund_info.get("slug", ""),
        fund_house=fund_info.get("fund_house", ""),
        category=fund_info.get("category", ""),
        latest_nav=fund_info.get("latest_nav", ""),
        nav_date=fund_info.get("nav_date", ""),
    )


# ─────────────────────────────────────────────────────────
# Main Processor (with fallback)
# ─────────────────────────────────────────────────────────

def process_funds_dhan(
    dhan_session,
    identifiers: List[Dict[str, str]],
    ms_session=None,
    start: int = None,
    end: int = None,
) -> Dict[str, Any]:
    """
    Process Dhan funds in the [start:end] range.
    If FALLBACK_ENABLED and data < threshold, attempt Morningstar fallback.

    Args:
        dhan_session: Active DhanSessionManager.
        identifiers: Fund identifier dicts from extract_fund_identifiers().
        ms_session: Optional Morningstar session for fallback.
        start/end: Pipeline indices.

    Returns:
        Summary dict with counts.
    """
    start_idx = start if start is not None else START_INDEX
    end_idx = end if end is not None else END_INDEX

    total_available = len(identifiers)
    end_idx = min(end_idx, total_available)
    start_idx = max(0, start_idx)

    subset = identifiers[start_idx:end_idx]
    total = len(subset)

    logger.info(
        f"Processing Dhan funds [{start_idx}:{end_idx}] — "
        f"{total} funds out of {total_available} available"
    )

    stats = {
        "total": total, "success": 0, "failed": 0,
        "fallback_used": 0, "failed_funds": [],
    }

    for idx, fund_id in enumerate(subset):
        global_idx = start_idx + idx
        name = fund_id.get("scheme_name", "") or fund_id.get("isin_code", "")

        logger.info(
            f"[{global_idx + 1}/{total_available}] "
            f"({idx + 1}/{total}) Processing: {name}"
        )

        try:
            detail = _process_fund_dhan(dhan_session, fund_id)
            if detail is None:
                raise ValueError("No data returned from Dhan")

            # Check completeness & fallback
            completeness = _compute_data_completeness(detail)
            logger.info(f"Data completeness: {completeness:.1f}%")

            if completeness < FALLBACK_THRESHOLD and FALLBACK_ENABLED and ms_session:
                logger.warning(
                    f"Data completeness {completeness:.1f}% < {FALLBACK_THRESHOLD}% — "
                    f"attempting Morningstar fallback..."
                )
                # Build a Morningstar-compatible lookup (by fund name)
                ms_info = {
                    "fund_code": fund_id.get("isin_code", ""),
                    "fund_name": name,
                }
                ms_detail = _process_fund_morningstar(ms_session, ms_info)
                if ms_detail:
                    ms_completeness = _compute_data_completeness(ms_detail)
                    logger.info(f"Morningstar fallback completeness: {ms_completeness:.1f}%")
                    if ms_completeness > completeness:
                        # Merge: keep Morningstar as primary, attach Dhan as extra
                        ms_detail["dhan_data"] = detail
                        detail = ms_detail
                        stats["fallback_used"] += 1
                        logger.info("Using Morningstar data (better completeness)")

            # Save
            save_fund_detail(detail, name)
            upsert_fund(detail)

            stats["success"] += 1
            logger.info(f"Completed: {name}")

        except Exception as exc:
            stats["failed"] += 1
            stats["failed_funds"].append({
                "index": global_idx,
                "name": name,
                "reason": str(exc),
            })
            logger.error(f"Failed: {name} — {exc}")

        if idx < total - 1:
            random_delay()

    logger.info(
        f"Processing complete — "
        f"Success: {stats['success']}, Failed: {stats['failed']}, "
        f"Fallback: {stats['fallback_used']}, Total: {stats['total']}"
    )
    return stats


def process_funds_morningstar(
    ms_session,
    funds: List[Dict[str, str]],
    dhan_session=None,
    start: int = None,
    end: int = None,
) -> Dict[str, Any]:
    """
    Process Morningstar funds in the [start:end] range.
    If FALLBACK_ENABLED and data < threshold, attempt Dhan fallback.
    """
    start_idx = start if start is not None else 0
    end_idx = end if end is not None else len(funds)

    total_available = len(funds)
    end_idx = min(end_idx, total_available)
    start_idx = max(0, start_idx)

    subset = funds[start_idx:end_idx]
    total = len(subset)

    logger.info(
        f"Processing Morningstar funds [{start_idx}:{end_idx}] — "
        f"{total} funds out of {total_available} available"
    )

    stats = {
        "total": total, "success": 0, "failed": 0,
        "fallback_used": 0, "failed_funds": [],
    }

    for idx, fund_info in enumerate(subset):
        global_idx = start_idx + idx
        fund_code = fund_info.get("fund_code", "")
        fund_name = fund_info.get("fund_name", "")

        logger.info(f"[{global_idx + 1}/{total_available}] ({idx + 1}/{total}) {fund_name} ({fund_code})")

        try:
            detail = _process_fund_morningstar(ms_session, fund_info)
            if detail is None:
                raise ValueError("No data returned from Morningstar")

            completeness = _compute_data_completeness(detail)
            logger.info(f"Data completeness: {completeness:.1f}%")

            if completeness < FALLBACK_THRESHOLD and FALLBACK_ENABLED and dhan_session:
                logger.warning(
                    f"Data completeness {completeness:.1f}% < {FALLBACK_THRESHOLD}% — "
                    f"attempting Dhan fallback..."
                )
                # Try to look up by fund name in Dhan
                from api.dhan.fund_list_api import search_funds, extract_fund_identifiers
                dhan_results = search_funds(dhan_session, fund_name)
                if dhan_results:
                    dhan_ids = extract_fund_identifiers(dhan_results)
                    if dhan_ids:
                        dhan_detail = _process_fund_dhan(dhan_session, dhan_ids[0])
                        if dhan_detail:
                            dhan_completeness = _compute_data_completeness(dhan_detail)
                            logger.info(f"Dhan fallback completeness: {dhan_completeness:.1f}%")
                            if dhan_completeness > completeness:
                                dhan_detail["morningstar_data"] = detail
                                detail = dhan_detail
                                stats["fallback_used"] += 1
                                logger.info("Using Dhan data (better completeness)")

            save_fund_detail(detail, fund_name or fund_code)
            upsert_fund(detail)

            stats["success"] += 1
            logger.info(f"Completed: {fund_name}")

        except Exception as exc:
            stats["failed"] += 1
            stats["failed_funds"].append({
                "index": global_idx,
                "name": fund_name,
                "reason": str(exc),
            })
            logger.error(f"Failed: {fund_name} — {exc}")

        if idx < total - 1:
            random_delay()

    logger.info(
        f"Processing complete — "
        f"Success: {stats['success']}, Failed: {stats['failed']}, "
        f"Fallback: {stats['fallback_used']}, Total: {stats['total']}"
    )
    return stats
