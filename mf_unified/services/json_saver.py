"""
JSON Saver — saves fund data to structured JSON files under data/.
"""

from pathlib import Path
from typing import Dict, Any, List, Optional
from config.settings import DATA_DIR, FUNDS_DIR, MERGED_FUNDS_DIR, SAVE_JSON
from utils.helpers import sanitize_filename, save_json
from utils.logger import get_logger

logger = get_logger("json_saver")


def save_master_list(funds: List[Dict[str, Any]], filename: str = "all_mutual_funds.json") -> Optional[Path]:
    """Save the full list of all mutual funds."""
    if not SAVE_JSON:
        logger.info("JSON saving disabled — skipping master list save")
        return None

    filepath = DATA_DIR / filename
    save_json(funds, filepath)
    logger.info(f"Master fund list saved → {filepath}  ({len(funds)} records)")
    return filepath


def save_fund_identifiers(identifiers: List[Dict[str, str]], filename: str = "fund_identifiers.json") -> Optional[Path]:
    """Save extracted fund identifiers."""
    if not SAVE_JSON:
        return None

    filepath = DATA_DIR / filename
    save_json(identifiers, filepath)
    logger.info(f"Fund identifiers saved → {filepath}  ({len(identifiers)} records)")
    return filepath


def save_fund_detail(fund_data: Dict[str, Any], scheme_name: str) -> Optional[Path]:
    """Save a single fund's detailed data to data/funds/<fund_name>.json."""
    if not SAVE_JSON:
        logger.debug(f"JSON saving disabled — skipping {scheme_name}")
        return None

    safe_name = sanitize_filename(scheme_name) if scheme_name else "unknown_fund"
    if len(safe_name) > 120:
        safe_name = safe_name[:120]

    filepath = FUNDS_DIR / f"{safe_name}.json"
    save_json(fund_data, filepath)
    logger.info(f"Fund detail saved → {filepath}")
    return filepath


def save_merged_fund(fund_data: Dict[str, Any], fund_name: str) -> Optional[Path]:
    """Save a merged unified fund document to data/merged/<NAME>.json."""
    if not SAVE_JSON:
        logger.debug(f"JSON saving disabled — skipping merged {fund_name}")
        return None

    safe_name = sanitize_filename(fund_name) if fund_name else "unknown_fund"
    if len(safe_name) > 120:
        safe_name = safe_name[:120]

    filepath = MERGED_FUNDS_DIR / f"{safe_name}.json"
    save_json(fund_data, filepath)
    logger.info(f"Merged fund saved → {filepath}")
    return filepath
