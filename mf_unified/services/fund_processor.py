"""
Fund Processor — orchestrates fetching details for each fund from
the chosen source (Dhan or Morningstar), with automatic fallback
when data completeness falls below the configured threshold.

NEW: Merged pipeline — fetches ALL funds from both sources, maps by
ISIN, transforms to unified schema, and merges into one comprehensive
record per fund.
"""

from typing import List, Dict, Any, Optional
from datetime import datetime
from pathlib import Path
from config.settings import (
    START_INDEX, END_INDEX, PRIMARY_SOURCE,
    FALLBACK_ENABLED, FALLBACK_THRESHOLD,
)
from services.json_saver import save_fund_detail, save_merged_fund, set_session_merged_folder
from services.unified_transformer import UnifiedFundTransformer
from services.unified_merger import UnifiedFundMerger
from services.mongo_service import upsert_fund, upsert_merged_fund
from utils.delay import random_delay
from utils.logger import get_logger

logger = get_logger("fund_processor")

# Shared transformer & merger instances
_transformer = UnifiedFundTransformer()
_merger = UnifiedFundMerger()


class MorningstarAuthExpired(Exception):
    """Raised when Morningstar token refresh fails and session must be recreated."""


def _fetch_with_ms_session_recreate(
    ms_session,
    fetch_fn,
    *args,
    **kwargs,
):
    """
    Fetch via Morningstar and, if auth refresh fails, recreate session once and retry.

    Returns (result, potentially_updated_session).
    """
    from api.morningstar.session_manager import consume_auth_failure_flag, create_ms_session

    # Clear stale marker from a previous call before starting this fetch.
    consume_auth_failure_flag()

    try:
        result = fetch_fn(ms_session, *args, **kwargs)
    except MorningstarAuthExpired:
        result = None
    if consume_auth_failure_flag():
        logger.warning("Morningstar auth refresh failed; recreating session and retrying once")
        try:
            ms_session = create_ms_session()
            result = fetch_fn(ms_session, *args, **kwargs)
            if consume_auth_failure_flag():
                raise MorningstarAuthExpired("Morningstar token refresh failed after session recreate")
        except MorningstarAuthExpired:
            raise
        except Exception as exc:
            raise MorningstarAuthExpired(f"Could not recreate Morningstar session: {exc}") from exc

    return result, ms_session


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

    data = fetch_fund_data(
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

    return data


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

            # Persist Morningstar-only runs in the same unified format
            # used by merged mode.
            if detail.get("source") == "dhan":
                d_uni = _transformer.transform_dhan(detail)
                merged = _merger.merge(d_uni, None)
            else:
                m_uni = _transformer.transform_morningstar(detail)
                merged = _merger.merge(None, m_uni)

            fund_key = (
                merged.get("fund_basic_info", {}).get("fund_name")
                or fund_name
                or fund_code
            )
            save_merged_fund(merged, fund_key)
            upsert_merged_fund(merged)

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


# ═══════════════════════════════════════════════════════════════
# MERGED PIPELINE — fetches from BOTH sources, maps by ISIN,
# transforms, and merges into one comprehensive document.
# ═══════════════════════════════════════════════════════════════

# Module-level cache for Morningstar fund list → avoids reloading CSV
_ms_fund_cache: Optional[List[Dict[str, str]]] = None
_ms_isin_cache: Dict[str, Dict] = {}  # isin → ms fund dict (resolved lazily)
_ms_name_index: Dict[str, Dict] = {}  # normalized name → ms fund dict


def _load_ms_fund_list(refresh: bool = False) -> List[Dict[str, str]]:
    """Load Morningstar fund list — from persistent JSON (fast) or CSV → sync."""
    global _ms_fund_cache, _ms_name_index
    if _ms_fund_cache is None:
        from services.fund_list_store import load_ms_fund_list, sync_ms_fund_list

        existing = load_ms_fund_list()
        if existing and not refresh:
            # Fast path: reuse cached persistent JSON
            _ms_fund_cache = existing
            logger.info(
                f"MS list loaded from cache: {len(_ms_fund_cache)} funds"
            )
        else:
            # Slow path: load CSV → sync new funds into persistent JSON
                from api.morningstar.fund_scraper import load_funds_from_csv
                from services.fund_list_store import FUND_LIST_DIR

                # Prefer CSV in `fund_list/` if present, otherwise use configured path
                csv_path = None
                candidate = FUND_LIST_DIR / "morningstar_all_funds_selenium.csv"
                if candidate.exists():
                    csv_path = candidate
                csv_funds = load_funds_from_csv(csv_path)
                logger.info(f"Morningstar CSV: {len(csv_funds)} funds loaded (from {csv_path or 'configured path'})")
                _ms_fund_cache, new_count = sync_ms_fund_list(csv_funds)
                logger.info(
                    f"MS persistent list: {len(_ms_fund_cache)} total, "
                    f"{new_count} newly appended"
                )

        # Build name → fund index for fuzzy matching
        for f in _ms_fund_cache:
            norm = _normalize_fund_name(f.get("fund_name", ""))
            if norm:
                _ms_name_index[norm] = f
    return _ms_fund_cache


def _load_isin_secid_cache() -> Dict[str, str]:
    """Load the persistent ISIN → sec_id mapping cache."""
    from pathlib import Path
    cache_path = Path("data") / "isin_secid_map.json"
    if cache_path.exists():
        try:
            import json
            with open(cache_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
                logger.info(f"ISIN→secId cache loaded: {len(data)} entries")
                return data
        except Exception:
            pass
    return {}


def _save_isin_secid_cache(cache: Dict[str, str]):
    """Persist the ISIN → sec_id cache to disk."""
    from pathlib import Path
    import json
    cache_path = Path("data") / "isin_secid_map.json"
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with open(cache_path, "w", encoding="utf-8") as fh:
        json.dump(cache, fh, indent=2)


def _normalize_fund_name(name: str) -> str:
    """
    Normalize a fund name for fuzzy matching.
    Lowercases, strips punctuation, removes common suffixes,
    normalises abbreviations.
    """
    import re
    if not name:
        return ""
    s = name.lower()
    # Common abbreviation expansions
    s = s.replace("fof", "fund of fund").replace("f.o.f", "fund of fund")
    # Remove noise words
    for word in ("option", "scheme", "omni", "-", "(", ")", ".", ",", "'", "|"):
        s = s.replace(word, " ")
    # Collapse whitespace
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _name_similarity(a: str, b: str) -> float:
    """Token overlap similarity between two normalised names (0..1)."""
    if not a or not b:
        return 0.0
    ta = set(a.split())
    tb = set(b.split())
    if not ta or not tb:
        return 0.0
    overlap = ta & tb
    return len(overlap) / max(len(ta), len(tb))


def _find_ms_fund_by_name(dhan_name: str) -> Optional[Dict]:
    """
    Find a Morningstar fund by fuzzy name match.
    Returns the best matching MS fund dict or None.
    """
    if not _ms_name_index:
        _load_ms_fund_list()

    norm_dhan = _normalize_fund_name(dhan_name)
    if not norm_dhan:
        return None

    # Exact normalised match
    if norm_dhan in _ms_name_index:
        return _ms_name_index[norm_dhan]

    # Token-overlap search — find best match above 0.75 threshold
    best_score = 0.0
    best_fund = None
    for norm_ms, fund in _ms_name_index.items():
        score = _name_similarity(norm_dhan, norm_ms)
        if score > best_score:
            best_score = score
            best_fund = fund

    if best_score >= 0.75:
        logger.debug(
            f"Name match ({best_score:.0%}): "
            f"'{dhan_name}' → '{best_fund.get('fund_name')}'"
        )
        return best_fund

    return None


def _fetch_ms_fund_data(ms_session, fund: Dict) -> Optional[Dict[str, Any]]:
    """Call Morningstar fetch_fund_data for a given MS fund dict."""
    from api.morningstar.caller import fetch_fund_data
    data = fetch_fund_data(
        session=ms_session,
        sec_id=fund.get("fund_code", ""),
        fund_name=fund.get("fund_name", ""),
        fund_code=fund.get("fund_code", ""),
        slug=fund.get("slug", ""),
        fund_house=fund.get("fund_house", ""),
        category=fund.get("category", ""),
        latest_nav=fund.get("latest_nav", ""),
        nav_date=fund.get("nav_date", ""),
    )

    return data


# Persistent ISIN → sec_id cache
_isin_secid_map: Optional[Dict[str, str]] = None


def _load_already_merged_keys() -> set:
    """
    Collect identifiers already present in data/merged/ (from ALL dated folders and root).

    Returns a set containing any discovered values from:
    - _id
    - fund_identifier.isin
    - fund_identifier.sec_id
    - fund_identifier.fund_code
    """
    import json

    merged_dir = Path("data") / "merged"
    already_done: set = set()

    if not merged_dir.exists():
        return already_done

    # Search in root merged_dir and all dated subdirectories
    if merged_dir.is_dir():
        for item in merged_dir.iterdir():
            if item.is_dir():
                # Dated subfolder - search recursively
                for jf in item.glob("*.json"):
                    _load_fund_identifiers_from_file(jf, already_done)
            elif item.suffix == ".json":
                # Root level JSON
                _load_fund_identifiers_from_file(item, already_done)

    return already_done


def _load_fund_identifiers_from_file(filepath: Path, already_done: set) -> None:
    """Load identifiers from a single JSON file into the set."""
    import json
    try:
        with open(filepath, "r", encoding="utf-8") as fh:
            data = json.load(fh)

        fund_id = data.get("fund_identifier", {})
        for key in (
            data.get("_id", ""),
            fund_id.get("isin", ""),
            fund_id.get("sec_id", ""),
            fund_id.get("fund_code", ""),
        ):
            value = (key or "").strip()
            if value:
                already_done.add(value)
    except Exception:
        pass


def _fetch_morningstar_by_isin(
    ms_session, isin: str, dhan_name: str = ""
) -> Optional[Dict[str, Any]]:
    """
    Find and fetch a matching Morningstar fund for a Dhan ISIN.

    Matching strategy (in order):
    1. ISIN → sec_id cache file (built from past runs)
    2. In-memory ISIN cache (from current session)
    3. Normalised fund-name similarity (≥75% token overlap)
    """
    global _isin_secid_map
    dhan_isin = (isin or "").upper().strip()
    if not dhan_isin:
        return None

    # ── 1. Persistent ISIN cache ──
    if _isin_secid_map is None:
        _isin_secid_map = _load_isin_secid_cache()

    if dhan_isin in _isin_secid_map:
        sec_id = _isin_secid_map[dhan_isin]
        # Find the MS fund dict by sec_id
        ms_funds = _load_ms_fund_list()
        for f in ms_funds:
            if f.get("fund_code", "") == sec_id:
                logger.debug(f"ISIN cache hit: {dhan_isin} → {sec_id}")
                return _fetch_ms_fund_data(ms_session, f)

    # ── 2. In-memory ISIN cache ──
    if dhan_isin in _ms_isin_cache:
        fund = _ms_isin_cache[dhan_isin]
        logger.debug(f"Memory ISIN cache hit: {dhan_isin}")
        return _fetch_ms_fund_data(ms_session, fund)

    # ── 3. Name-based matching ──
    if dhan_name:
        matched = _find_ms_fund_by_name(dhan_name)
        if matched:
            logger.info(
                f"  MS name match: '{dhan_name}' → "
                f"'{matched.get('fund_name')}' ({matched.get('fund_code')})"
            )
            result = _fetch_ms_fund_data(ms_session, matched)

            # Extract ISIN from fetched data and cache it
            if result:
                api_data = result.get("api_data", {})
                fq = api_data.get("fund_quote", {})
                ms_isin = (fq.get("isin") or "").upper().strip()
                if ms_isin:
                    _ms_isin_cache[ms_isin] = matched
                    _isin_secid_map[ms_isin] = matched.get("fund_code", "")
                    # Also map the Dhan ISIN (might differ for regular/direct)
                    if dhan_isin and dhan_isin != ms_isin:
                        _isin_secid_map[dhan_isin] = matched.get("fund_code", "")
                    _save_isin_secid_cache(_isin_secid_map)

            return result

    logger.debug(f"No MS match for ISIN {isin}")
    return None


def process_merged_single_fund(
    dhan_session,
    ms_session,
    isin_code: str,
    push_sql: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Scrape a SINGLE fund from both Dhan and Morningstar by ISIN,
    transform, merge, and save.

    Returns the merged unified dict, or None on failure.
    """
    from api.dhan.fund_list_api import fetch_all_funds, extract_fund_identifiers

    logger.info(f"{'═' * 60}")
    logger.info(f"  MERGED SINGLE FUND — ISIN: {isin_code}")
    logger.info(f"{'═' * 60}")

    # Initialize session merged folder with current date
    session_folder = set_session_merged_folder()
    logger.info(f"Processing session folder: {session_folder}")

    if push_sql:
        try:
            from services.db_push_service import ensure_tables
            ensure_tables()
        except Exception as exc:
            logger.warning(f"  relational table setup failed: {exc}")

    dhan_raw = None
    ms_raw = None

    # ── Fetch from Dhan ──
    try:
        search_result = fetch_all_funds(
            dhan_session, 15, {"dmfm_isin_code": isin_code}, max_funds=1
        )
        if search_result:
            ids = extract_fund_identifiers(search_result)
            if ids:
                dhan_raw = _process_fund_dhan(dhan_session, ids[0])
                if dhan_raw:
                    logger.info(f"  Dhan data ✓")
    except Exception as exc:
        logger.warning(f"  Dhan fetch failed: {exc}")

    # ── Fetch from Morningstar ──
    # Extract a human-readable name from Dhan data for name-based matching
    dhan_name = ""
    if dhan_raw:
        sd = dhan_raw.get("search_data", [{}])
        if sd:
            direct = sd[0].get("DIRECT", {})
            dhan_name = (
                direct.get("dmfm_custom_scheme_name")
                or direct.get("dmfm_scheme_name")
                or ""
            )
    try:
        if ms_session:
            ms_raw, ms_session = _fetch_with_ms_session_recreate(
                ms_session,
                _fetch_morningstar_by_isin,
                isin_code,
                dhan_name,
            )
            if ms_raw:
                logger.info(f"  Morningstar data ✓")
    except MorningstarAuthExpired as exc:
        logger.warning(f"  Morningstar auth recovery failed: {exc}")
    except Exception as exc:
        logger.warning(f"  Morningstar fetch failed: {exc}")

    if not dhan_raw and not ms_raw:
        logger.error(f"  No data from either source for {isin_code}")
        return None

    # ── Transform ──
    dhan_unified = _transformer.transform_dhan(dhan_raw) if dhan_raw else None
    ms_unified = _transformer.transform_morningstar(ms_raw) if ms_raw else None

    # ── Merge ──
    merged = _merger.merge(dhan_unified, ms_unified)

    # ── Save ──
    fund_name = (
        merged.get("fund_basic_info", {}).get("fund_name")
        or merged.get("fund_identifier", {}).get("isin")
        or isin_code
    )
    save_merged_fund(merged, fund_name)
    upsert_merged_fund(merged)

    if push_sql:
        try:
            from services.db_push_service import push_fund_to_databases
            sql_result = push_fund_to_databases(merged)
            logger.info(f"    DB push: {sql_result}")
        except Exception as exc:
            logger.warning(f"    DB push failed: {exc}")

    score = merged.get("metadata", {}).get("data_quality", {}).get("completeness_score", 0)
    sources = merged.get("metadata", {}).get("data_sources", {})
    primary = sources.get("primary", "?")
    logger.info(f"  ✓ {fund_name}")
    logger.info(f"    Completeness: {score:.1f}%  |  Primary: {primary}")
    logger.info(f"{'═' * 60}")

    return merged


def process_merged_all_funds(
    dhan_session,
    ms_session,
    start: int = 0,
    end: int = None,
    skip_ms_only: bool = False,
    refresh_lists: bool = False,
    full_refresh: bool = False,
    push_sql: bool = False,
    ms_only_start: int = None,
    ms_only_end: int = None,
) -> Dict[str, Any]:
    """
    Full merged pipeline:
      1. Fetch ALL Dhan fund identifiers
      2. Load Morningstar fund list from CSV
      3. For each Dhan fund in [start:end]:
         a. Fetch Dhan raw data
         b. Try matching Morningstar fund (by ISIN)
         c. Transform both → merge → save
      4. Process remaining Morningstar-only funds (unless skip_ms_only)

    When full_refresh=True, reprocesses ALL funds (ignores already-merged state).

    Returns a summary stats dict.
    """
    from api.dhan.fund_list_api import fetch_all_funds, extract_fund_identifiers
    from api.morningstar.caller import fetch_fund_data

    logger.info("═" * 60)
    logger.info("  MERGED PIPELINE — Starting")
    logger.info("═" * 60)
    logger.info("  STAGE 1/2: Dhan + Morningstar (Merged)")
    logger.info("  STAGE 2/2: Morningstar-only (remaining)")
    logger.info("═" * 60)

    # Initialize session merged folder with current date
    session_folder = set_session_merged_folder()
    logger.info(f"Processing session folder: {session_folder}")

    if push_sql:
        try:
            from services.db_push_service import ensure_tables
            ensure_tables()
        except Exception as exc:
            logger.warning(f"Relational table setup failed: {exc}")

    stats = {
        "total_dhan": 0,
        "total_ms": 0,
        "merged_both": 0,
        "dhan_only": 0,
        "ms_only": 0,
        "skipped": 0,
        "failed": 0,
        "failed_funds": [],
    }

    # Resume support: skip funds already present in data/merged (unless full_refresh)
    if full_refresh:
        already_done = set()
        logger.info("Full refresh mode: reprocessing ALL funds (ignoring already-merged state)")
    else:
        already_done = _load_already_merged_keys()
        logger.info(f"Resume checkpoint: {len(already_done)} existing merged identifiers")

    # ── 1. Fetch FULL Dhan fund list (incremental — append-only) ──
    from services.fund_list_store import sync_dhan_fund_list, load_dhan_fund_list

    existing_dhan = load_dhan_fund_list()
    if existing_dhan and not refresh_lists:
        # Fast path: reuse cached list, skip API call
        dhan_all = existing_dhan
        new_count = 0
        logger.info(
            f"Step 1/4: Loaded Dhan fund list from cache "
            f"({len(dhan_all)} funds)"
        )
    else:
        # Slow path: fetch from API + merge into persistent file
        logger.info("Step 1/4: Fetching full Dhan fund list from API …")
        dhan_api_funds = fetch_all_funds(dhan_session, 15, {}, max_funds=0)
        dhan_all, new_count = sync_dhan_fund_list(dhan_api_funds or [])
        logger.info(
            f"  Dhan API: {len(dhan_all)} funds "
            f"({new_count} newly appended)"
        )
    dhan_ids = extract_fund_identifiers(dhan_all) if dhan_all else []
    stats["total_dhan"] = len(dhan_ids)
    logger.info(f"  Dhan: {len(dhan_ids)} funds")

    # ── 2. Load Morningstar fund list ──
    ms_funds = []
    if ms_session:
        logger.info("Step 2/4: Loading Morningstar fund list …")
        ms_funds = _load_ms_fund_list(refresh=refresh_lists)
        stats["total_ms"] = len(ms_funds)
        logger.info(f"  Morningstar: {len(ms_funds)} funds")

    # Track which MS fund_codes have been used (avoid double-processing)
    ms_used_codes: set = set()

    # ── 3. Process Dhan funds (with optional MS enrichment) ──
    end_idx = end if end is not None else len(dhan_ids)
    start_idx = max(0, start)
    end_idx = min(end_idx, len(dhan_ids))
    subset = dhan_ids[start_idx:end_idx]
    total = len(subset)

    logger.info(f"Step 3/4: Processing {total} Dhan funds [{start_idx}:{end_idx}] …")
    logger.info("────────────────────────────────────────────────────")
    logger.info("🔵 STAGE 1: Dhan + Morningstar (MERGED)")
    logger.info("────────────────────────────────────────────────────")

    for idx, fund_id in enumerate(subset):
        isin = fund_id.get("isin_code", "")
        name = fund_id.get("scheme_name", "") or isin
        global_idx = start_idx + idx

        logger.info(
            f"  [{global_idx + 1}/{len(dhan_ids)}] "
            f"({idx + 1}/{total}) {name}"
        )

        # Skip if this Dhan fund was already merged in a previous run.
        if isin and isin in already_done:
            stats["skipped"] += 1
            logger.info(f"    ↷ Skipped (already merged): {isin}")
            continue

        try:
            # Fetch Dhan
            dhan_raw = _process_fund_dhan(dhan_session, fund_id)

            # Try Morningstar
            ms_raw = None
            dhan_scheme = ""
            if dhan_raw:
                sd = dhan_raw.get("search_data", [{}])
                if sd:
                    d = sd[0].get("DIRECT", {})
                    dhan_scheme = (
                        d.get("dmfm_custom_scheme_name")
                        or d.get("dmfm_scheme_name")
                        or name
                    )
            if ms_session and (isin or dhan_scheme):
                ms_raw, ms_session = _fetch_with_ms_session_recreate(
                    ms_session,
                    _fetch_morningstar_by_isin,
                    isin,
                    dhan_scheme or name,
                )
                if ms_raw:
                    code = ms_raw.get("_ms_fund_code",
                                      ms_raw.get("fund_code", ""))
                    ms_used_codes.add(code)

            # Transform
            d_uni = _transformer.transform_dhan(dhan_raw) if dhan_raw else None
            m_uni = _transformer.transform_morningstar(ms_raw) if ms_raw else None

            # Merge
            merged = _merger.merge(d_uni, m_uni)

            if d_uni and m_uni:
                stats["merged_both"] += 1
            elif d_uni:
                stats["dhan_only"] += 1

            # Save
            fund_key = (
                merged.get("fund_basic_info", {}).get("fund_name")
                or name
            )
            save_merged_fund(merged, fund_key)
            upsert_merged_fund(merged)

            merged_id = merged.get("_id", "")
            merged_ident = merged.get("fund_identifier", {})
            for key in (
                merged_id,
                merged_ident.get("isin", ""),
                merged_ident.get("sec_id", ""),
                merged_ident.get("fund_code", ""),
            ):
                value = (key or "").strip()
                if value:
                    already_done.add(value)

            if push_sql:
                try:
                    from services.db_push_service import push_fund_to_databases
                    sql_result = push_fund_to_databases(merged)
                    logger.info(f"    DB: {sql_result}")
                except Exception as exc:
                    logger.warning(f"    DB push failed: {exc}")

            score = merged.get("metadata", {}).get(
                "data_quality", {}
            ).get("completeness_score", 0)
            logger.info(f"    ✓ {score:.1f}% complete")

        except Exception as exc:
            stats["failed"] += 1
            stats["failed_funds"].append({
                "index": global_idx,
                "name": name,
                "reason": str(exc),
            })
            logger.error(f"    ✗ {name} — {exc}")

        if idx < total - 1:
            random_delay()

    # ── 4. Process Morningstar-only funds ──
    if ms_session and not skip_ms_only:
        logger.info("\n" * 2)
        logger.info("════════════════════════════════════════════════════")
        logger.info("🟢 STAGE 2: Morningstar-only (REMAINING MS FUNDS)")
        logger.info("════════════════════════════════════════════════════")
        
        remaining = [
            f for f in ms_funds
            if f.get("fund_code", "") not in ms_used_codes
            and f.get("fund_code", "") not in already_done
            and f.get("isin", "") not in already_done
        ]
        
        # Apply MS-only range if specified
        ms_only_start_idx = ms_only_start if ms_only_start is not None else 0
        ms_only_end_idx = ms_only_end if ms_only_end is not None else len(remaining)
        ms_only_subset = remaining[max(0, ms_only_start_idx):min(ms_only_end_idx, len(remaining))]
        
        logger.info(
            f"Step 4/4: Processing [{ms_only_start_idx}:{ms_only_end_idx}] → {len(ms_only_subset)} "
            f"of {len(remaining)} Morningstar-only funds …"
        )

        for idx, ms_fund in enumerate(ms_only_subset):
            fund_code = ms_fund.get("fund_code", "")
            fund_name = ms_fund.get("fund_name", "")

            try:
                ms_raw, ms_session = _fetch_with_ms_session_recreate(
                    ms_session,
                    _process_fund_morningstar,
                    ms_fund,
                )
                if ms_raw:
                    m_uni = _transformer.transform_morningstar(ms_raw)
                    merged = _merger.merge(None, m_uni)

                    save_merged_fund(merged, fund_name or fund_code)
                    upsert_merged_fund(merged)

                    merged_id = merged.get("_id", "")
                    merged_ident = merged.get("fund_identifier", {})
                    for key in (
                        merged_id,
                        merged_ident.get("isin", ""),
                        merged_ident.get("sec_id", ""),
                        merged_ident.get("fund_code", ""),
                    ):
                        value = (key or "").strip()
                        if value:
                            already_done.add(value)

                    if push_sql:
                        try:
                            from services.db_push_service import push_fund_to_databases
                            sql_result = push_fund_to_databases(merged)
                            logger.info(f"    DB: {sql_result}")
                        except Exception as exc:
                            logger.warning(f"    DB push failed: {exc}")

                    stats["ms_only"] += 1
                    score = merged.get("metadata", {}).get(
                        "data_quality", {}
                    ).get("completeness_score", 0)
                    logger.info(
                        f"    ✓ [MS-only {ms_only_start_idx + idx + 1}] "
                        f"{fund_name} — {score:.1f}%"
                    )

            except MorningstarAuthExpired as exc:
                stats["failed"] += 1
                stats["failed_funds"].append({
                    "index": f"ms_{idx}",
                    "name": fund_name,
                    "reason": str(exc),
                })
                logger.error(f"    ✗ [MS-only] {fund_name} — auth recovery failed: {exc}")
            except Exception as exc:
                stats["failed"] += 1
                stats["failed_funds"].append({
                    "index": f"ms_{idx}",
                    "name": fund_name,
                    "reason": str(exc),
                })
                logger.error(f"    ✗ [MS-only] {fund_name} — {exc}")

            if idx < len(remaining) - 1:
                random_delay()
    else:
        logger.info("Step 4/4: Skipping Morningstar-only funds")

    # ── Summary ──
    ok = stats["merged_both"] + stats["dhan_only"] + stats["ms_only"]
    logger.info("═" * 60)
    logger.info("  MERGED PIPELINE — Complete")
    logger.info(f"  Dhan + MS merged : {stats['merged_both']}")
    logger.info(f"  Dhan only        : {stats['dhan_only']}")
    logger.info(f"  MS only          : {stats['ms_only']}")
    logger.info(f"  Skipped (resume) : {stats['skipped']}")
    logger.info(f"  Total success    : {ok}")
    logger.info(f"  Failed           : {stats['failed']}")
    logger.info("═" * 60)

    return stats


def process_ms_only_funds(
    ms_session,
    start: int = 0,
    end: int = None,
    push_sql: bool = False,
    refresh_lists: bool = False,
    full_refresh: bool = False,
) -> Dict[str, Any]:
    """
    Process ONLY the Morningstar-only funds (skip Dhan entirely).
    Useful for processing the ~12,000 MS funds not in Dhan.
    Skips funds whose sec_id/ISIN already exists in data/merged/ (unless full_refresh).

    When full_refresh=True, reprocesses ALL MS-only funds (ignores already-merged state).

    Returns a summary stats dict.
    """
    logger.info("═" * 60)
    logger.info("  MS-ONLY PIPELINE — Starting")
    logger.info("═" * 60)

    # Initialize session merged folder with current date
    session_folder = set_session_merged_folder()
    logger.info(f"Processing session folder: {session_folder}")

    stats = {"total": 0, "success": 0, "skipped": 0, "failed": 0, "failed_funds": []}

    # Load MS fund list
    ms_funds = _load_ms_fund_list(refresh=refresh_lists)
    if not ms_funds:
        logger.error("No Morningstar funds loaded.")
        return stats
    logger.info(f"Loaded {len(ms_funds)} Morningstar funds")

    # Collect already-merged identifiers to skip (unless full_refresh)
    if full_refresh:
        already_done = set()
        remaining = ms_funds
        logger.info("Full refresh mode: reprocessing ALL MS-only funds (ignoring already-merged state)")
    else:
        already_done = _load_already_merged_keys()
        logger.info(f"Already merged: {len(already_done)} funds (will skip)")

        # Filter to only unprocessed funds
        remaining = [
            f for f in ms_funds
            if f.get("fund_code", "") not in already_done
            and f.get("isin", "") not in already_done
        ]
        logger.info(f"Remaining to process: {len(remaining)} funds")

    # Apply start/end slice
    end_idx = end if end is not None else len(remaining)
    subset = remaining[max(0, start):min(end_idx, len(remaining))]
    stats["total"] = len(subset)
    logger.info(f"Processing [{start}:{end_idx}] → {len(subset)} funds")

    if push_sql:
        try:
            from services.db_push_service import ensure_tables
            ensure_tables()
        except Exception as exc:
            logger.warning(f"Relational table setup failed: {exc}")

    for idx, ms_fund in enumerate(subset):
        fund_code = ms_fund.get("fund_code", "")
        fund_name = ms_fund.get("fund_name", "")
        logger.info(f"  [{idx + 1}/{len(subset)}] {fund_name}")

        try:
            ms_raw, ms_session = _fetch_with_ms_session_recreate(
                ms_session,
                _process_fund_morningstar,
                ms_fund,
            )
            if ms_raw:
                m_uni = _transformer.transform_morningstar(ms_raw)
                merged = _merger.merge(None, m_uni)

                save_merged_fund(merged, fund_name or fund_code)
                upsert_merged_fund(merged)

                merged_id = merged.get("_id", "")
                merged_ident = merged.get("fund_identifier", {})
                for key in (
                    merged_id,
                    merged_ident.get("isin", ""),
                    merged_ident.get("sec_id", ""),
                    merged_ident.get("fund_code", ""),
                ):
                    value = (key or "").strip()
                    if value:
                        already_done.add(value)

                if push_sql:
                    try:
                        from services.db_push_service import push_fund_to_databases
                        sql_result = push_fund_to_databases(merged)
                        logger.info(f"    DB: {sql_result}")
                    except Exception as exc:
                        logger.warning(f"    DB push failed: {exc}")

                stats["success"] += 1
                score = merged.get("metadata", {}).get("data_quality", {}).get("completeness_score", 0)
                logger.info(f"    ✓ {score:.1f}% complete")
            else:
                stats["skipped"] += 1
                logger.warning(f"    ✗ No data returned")

        except MorningstarAuthExpired as exc:
            stats["failed"] += 1
            stats["failed_funds"].append({"index": idx, "name": fund_name, "reason": str(exc)})
            logger.error(f"    ✗ {fund_name} — auth recovery failed: {exc}")
        except Exception as exc:
            stats["failed"] += 1
            stats["failed_funds"].append({"index": idx, "name": fund_name, "reason": str(exc)})
            logger.error(f"    ✗ {fund_name} — {exc}")

        if idx < len(subset) - 1:
            random_delay()

    logger.info("═" * 60)
    logger.info("  MS-ONLY PIPELINE — Complete")
    logger.info(f"  Total     : {stats['total']}")
    logger.info(f"  Success   : {stats['success']}")
    logger.info(f"  Skipped   : {stats['skipped']} (already merged)")
    logger.info(f"  Failed    : {stats['failed']}")
    logger.info("═" * 60)

    return stats
