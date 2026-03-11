"""
JSON Saver — saves fund data to structured JSON files under data/.
"""

from pathlib import Path
from typing import Dict, Any, List, Optional
from config.settings import DATA_DIR, SAVE_JSON
from utils.helpers import sanitize_filename, save_json
from utils.logger import get_logger

logger = get_logger("json_saver")


def save_master_list(funds: List[Dict[str, Any]]) -> Optional[Path]:
    """Save the full list of all mutual funds to all_mutual_funds.json."""
    if not SAVE_JSON:
        logger.info("JSON saving disabled — skipping master list save")
        return None

    filepath = DATA_DIR / "all_mutual_funds.json"
    save_json(funds, filepath)
    logger.info(f"Master fund list saved → {filepath}  ({len(funds)} records)")
    return filepath


def save_fund_identifiers(identifiers: List[Dict[str, str]]) -> Optional[Path]:
    """Save extracted fund identifiers to fund_identifiers.json."""
    if not SAVE_JSON:
        return None

    filepath = DATA_DIR / "fund_identifiers.json"
    save_json(identifiers, filepath)
    logger.info(f"Fund identifiers saved → {filepath}  ({len(identifiers)} records)")
    return filepath


def save_fund_detail(fund_data: Dict[str, Any], scheme_name: str) -> Optional[Path]:
    """
    Save a single fund's detailed data to data/<fund_name>.json.
    """
    if not SAVE_JSON:
        logger.debug(f"JSON saving disabled — skipping {scheme_name}")
        return None

    safe_name = sanitize_filename(scheme_name) if scheme_name else "unknown_fund"
    # Limit filename length
    if len(safe_name) > 120:
        safe_name = safe_name[:120]

    funds_dir = DATA_DIR / "funds"
    funds_dir.mkdir(parents=True, exist_ok=True)

    filepath = funds_dir / f"{safe_name}.json"
    save_json(fund_data, filepath)
    logger.info(f"Fund detail saved → {filepath}")
    return filepath
