"""
Persistent Fund List Store — incremental append-only storage for Dhan & MS fund lists.

Instead of fetching the entire fund list from scratch each run, this module
maintains a persistent JSON file per source.  New funds are appended;
existing funds (keyed by ISIN or fund_code) are never duplicated.

Files created:
  data/dhan_fund_list.json        — [{…}, {…}, …]  (raw Dhan records)
  data/ms_fund_list.json          — [{…}, {…}, …]  (parsed MS CSV rows)
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Tuple

from utils.logger import get_logger

logger = get_logger("fund_list_store")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
# Use a top-level `fund_list` folder for persistent lists (create when writing)
FUND_LIST_DIR = PROJECT_ROOT / "fund_list"

# Primary persistent storage paths (always point to FUND_LIST_DIR)
DHAN_LIST_PATH = FUND_LIST_DIR / "dhan_fund_list.json"
MS_LIST_PATH   = FUND_LIST_DIR / "ms_fund_list.json"


# ─────────────────────────────────────────────────────────────────
# Generic helpers
# ─────────────────────────────────────────────────────────────────

def _load_json_list(path: Path) -> List[Dict[str, Any]]:
    """Load a JSON array from *path*, or return [] if missing / invalid."""
    if not path.exists():
        return []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, list):
            return data
        logger.warning(f"{path.name}: expected list, got {type(data).__name__}")
        return []
    except Exception as exc:
        logger.warning(f"{path.name}: failed to load — {exc}")
        return []


def _save_json_list(path: Path, data: List[Dict[str, Any]]) -> None:
    """Atomically write *data* as a JSON array."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)


# ─────────────────────────────────────────────────────────────────
# DHAN  —  keyed by  dmfm_isin_code
# ─────────────────────────────────────────────────────────────────

def load_dhan_fund_list() -> List[Dict[str, Any]]:
    """Return the persisted Dhan fund list (may be empty on first run)."""
    data = _load_json_list(DHAN_LIST_PATH)
    if data:
        logger.info(f"Dhan persistent list loaded: {len(data)} funds")
    return data


def merge_dhan_funds(
    existing: List[Dict[str, Any]],
    fresh: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Merge *fresh* API records into *existing* persistent list.

    Returns:
        (merged_list, new_count)  — full list + how many were truly new.
    """
    seen_isins: set = {
        r.get("dmfm_isin_code", "")
        for r in existing
        if r.get("dmfm_isin_code")
    }

    new_funds: List[Dict[str, Any]] = []
    for fund in fresh:
        isin = fund.get("dmfm_isin_code", "")
        if isin and isin not in seen_isins:
            new_funds.append(fund)
            seen_isins.add(isin)

    merged = existing + new_funds
    return merged, len(new_funds)


def save_dhan_fund_list(data: List[Dict[str, Any]]) -> None:
    """Persist the merged Dhan fund list."""
    _save_json_list(DHAN_LIST_PATH, data)
    logger.info(f"Dhan persistent list saved: {len(data)} funds → {DHAN_LIST_PATH.name}")


def sync_dhan_fund_list(fresh: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    """
    One-call convenience: load existing → merge fresh → save → return.
    Returns (full_list, new_count).
    """
    existing = load_dhan_fund_list()
    merged, new_count = merge_dhan_funds(existing, fresh)
    if new_count > 0:
        save_dhan_fund_list(merged)
        logger.info(f"Dhan list: {new_count} new fund(s) appended (total: {len(merged)})")
    else:
        logger.info(f"Dhan list: no new funds (total: {len(merged)})")
    return merged, new_count


# ─────────────────────────────────────────────────────────────────
# MORNINGSTAR  —  keyed by  fund_code  (e.g. F00000PCZ4)
# ─────────────────────────────────────────────────────────────────

def load_ms_fund_list() -> List[Dict[str, str]]:
    """Return the persisted Morningstar fund list (may be empty on first run)."""
    data = _load_json_list(MS_LIST_PATH)
    if data:
        logger.info(f"MS persistent list loaded: {len(data)} funds")
    return data


def merge_ms_funds(
    existing: List[Dict[str, str]],
    fresh: List[Dict[str, str]],
) -> Tuple[List[Dict[str, str]], int]:
    """
    Merge *fresh* CSV rows into *existing* persistent list.

    Returns:
        (merged_list, new_count)
    """
    seen_codes: set = {
        r.get("fund_code", "")
        for r in existing
        if r.get("fund_code")
    }

    new_funds: List[Dict[str, str]] = []
    for fund in fresh:
        code = fund.get("fund_code", "")
        if code and code not in seen_codes:
            new_funds.append(fund)
            seen_codes.add(code)

    merged = existing + new_funds
    return merged, len(new_funds)


def save_ms_fund_list(data: List[Dict[str, str]]) -> None:
    """Persist the merged Morningstar fund list."""
    _save_json_list(MS_LIST_PATH, data)
    logger.info(f"MS persistent list saved: {len(data)} funds → {MS_LIST_PATH.name}")


def sync_ms_fund_list(fresh: List[Dict[str, str]]) -> Tuple[List[Dict[str, str]], int]:
    """
    One-call convenience: load existing → merge fresh → save → return.
    Returns (full_list, new_count).
    """
    existing = load_ms_fund_list()
    merged, new_count = merge_ms_funds(existing, fresh)
    if new_count > 0:
        save_ms_fund_list(merged)
        logger.info(f"MS list: {new_count} new fund(s) appended (total: {len(merged)})")
    else:
        logger.info(f"MS list: no new funds (total: {len(merged)})")
    return merged, new_count
