"""
JSON Saver — saves fund data to structured JSON files under data/.
"""

from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime
from config.settings import DATA_DIR, FUNDS_DIR, MERGED_FUNDS_DIR, SAVE_JSON
from utils.helpers import sanitize_filename, save_json
from utils.logger import get_logger

logger = get_logger("json_saver")

# Session-scoped merged folder (set at pipeline start)
_session_merged_folder: Optional[Path] = None


def set_session_merged_folder(folder: Optional[Path] = None) -> Path:
    """
    Set or create the merged folder for this processing session.
    If folder is None, creates a dated folder: data/merged/YYYY-MM-DD/
    Returns the folder path.
    """
    global _session_merged_folder
    
    if folder is None:
        # Create dated folder
        date_str = datetime.now().strftime("%Y-%m-%d")
        folder = MERGED_FUNDS_DIR / date_str
    
    folder.mkdir(parents=True, exist_ok=True)
    _session_merged_folder = folder
    logger.info(f"Session merged folder set to: {folder}")
    return folder


def get_session_merged_folder() -> Path:
    """
    Get the current session's merged folder.
    If not set, creates a dated one.
    """
    global _session_merged_folder
    if _session_merged_folder is None:
        _session_merged_folder = set_session_merged_folder()
    return _session_merged_folder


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
    """Save a merged unified fund document to session folder (data/merged/YYYY-MM-DD/<NAME>.json)."""
    if not SAVE_JSON:
        logger.debug(f"JSON saving disabled — skipping merged {fund_name}")
        return None

    safe_name = sanitize_filename(fund_name) if fund_name else "unknown_fund"
    if len(safe_name) > 120:
        safe_name = safe_name[:120]

    session_folder = get_session_merged_folder()
    filepath = session_folder / f"{safe_name}.json"
    save_json(fund_data, filepath)
    logger.info(f"Merged fund saved → {filepath}")
    return filepath
