"""
Fund Processor — orchestrates fetching details for each fund,
applying delay, index range, and saving results.
"""

from typing import List, Dict, Any
from config.settings import START_INDEX, END_INDEX
from api.session_manager import SessionManager
from api.fund_detail_api import fetch_fund_details
from services.json_saver import save_fund_detail
from services.mongo_service import upsert_fund
from utils.delay import random_delay
from utils.logger import get_logger

logger = get_logger("fund_processor")


def process_funds(
    session: SessionManager,
    identifiers: List[Dict[str, str]],
    start: int = None,
    end: int = None,
) -> Dict[str, Any]:
    """
    Process funds in the [start:end] range.

    Args:
        session: Active SessionManager instance.
        identifiers: List of fund identifier dicts from extract_fund_identifiers().
        start: Start index (defaults to .env START_INDEX).
        end: End index (defaults to .env END_INDEX).

    Returns:
        Summary dict with counts of successes and failures.
    """
    start_idx = start if start is not None else START_INDEX
    end_idx = end if end is not None else END_INDEX

    # Clamp to actual list size
    total_available = len(identifiers)
    end_idx = min(end_idx, total_available)
    start_idx = max(0, start_idx)

    subset = identifiers[start_idx:end_idx]
    total = len(subset)

    logger.info(
        f"Processing funds [{start_idx}:{end_idx}] — "
        f"{total} funds out of {total_available} available"
    )

    stats = {"total": total, "success": 0, "failed": 0, "failed_funds": []}

    for idx, fund_id in enumerate(subset):
        global_idx = start_idx + idx
        isin = fund_id.get("isin_code", "")
        name = fund_id.get("scheme_name", "")
        bse_code = fund_id.get("bse_scheme_code", "")
        cmots_code = fund_id.get("cmots_scheme_code", "")

        logger.info(
            f"[{global_idx + 1}/{total_available}] "
            f"({idx + 1}/{total}) Processing: {name or isin}"
        )

        if not isin:
            logger.warning(f"Skipping fund at index {global_idx} — no ISIN code")
            stats["failed"] += 1
            stats["failed_funds"].append({"index": global_idx, "name": name, "reason": "no_isin"})
            continue

        try:
            detail = fetch_fund_details(
                session=session,
                isin_code=isin,
                bse_scheme_code=bse_code,
                cmots_scheme_code=cmots_code,
                scheme_name=name,
            )

            # Save JSON
            save_fund_detail(detail, name or isin)

            # Save MongoDB
            upsert_fund(detail)

            stats["success"] += 1
            logger.info(f"✓ Completed: {name or isin}")

        except Exception as exc:
            stats["failed"] += 1
            stats["failed_funds"].append({
                "index": global_idx,
                "name": name,
                "reason": str(exc),
            })
            logger.error(f"✗ Failed: {name or isin} — {exc}")

        # Random delay between funds (except last one)
        if idx < total - 1:
            random_delay()

    logger.info(
        f"Processing complete — "
        f"Success: {stats['success']}, Failed: {stats['failed']}, Total: {stats['total']}"
    )
    return stats
