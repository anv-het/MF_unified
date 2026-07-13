"""
MF Unified Scraper - Entry Point
Combines Dhan + Morningstar with automatic fallback
NEW: --merged mode for unified merged pipeline
NEW: --push-mongo for MongoDB parallel upsert

Modes:
    python main.py                                  # Default: merged pipeline (Dhan + matched MS + remaining MS-only)
    python main.py --source dhan                    # Force Dhan as source
    python main.py --source morningstar             # Force Morningstar as source
    python main.py --source dhan --start 0 --end 50 # Dhan smart pagination
    python main.py --source morningstar --limit 10  # Morningstar first 10 funds
    python main.py --search "HDFC"                  # Search via Dhan and scrape
    python main.py --isin INF767K01GW5              # One fund by ISIN (Dhan)

    # Merged Mode (NEW)
    python main.py --merged                         # Merged pipeline: all Dhan + Morningstar
    python main.py --merged --start 0 --end 50      # Merged: first 50 Dhan funds + Morningstar match
    python main.py --merged-isin INF767K01GW5       # Merged: single fund from both sources

    python main.py --list-only                      # Fetch list only, no detail scrape
    python main.py --dry-run                        # Show config without API calls
    python main.py --scrape                         # Run Morningstar Selenium scraper

    # MongoDB / SQL Push (NEW)
    python main.py --push-mongo                     # Push all merged JSONs to MongoDB in parallel
    python main.py --push-mongo --mongo-workers 8   # Push with 8 parallel workers
    python main.py --push-sql                       # Push all merged JSONs to SQL Server
"""

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

from config.settings import (
    PRIMARY_SOURCE, FALLBACK_ENABLED, FALLBACK_THRESHOLD,
    START_INDEX, END_INDEX, SAVE_JSON, SAVE_MONGO,
    DHAN_PAGE_SIZE, DATA_DIR, print_config_summary,
)
from health.bootstrap import start_health_api_if_enabled
from utils.logger import get_logger
from utils.helpers import save_json, load_json

logger = get_logger("main")


# -------------------------------------------------------------
# CLI
# -------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(
        description="MF Unified Scraper - Dhan + Morningstar with Fallback",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    %(prog)s                                        Default merged pipeline (Dhan + matched MS + remaining MS-only)
  %(prog)s --source dhan --start 0 --end 50       Dhan smart pagination
  %(prog)s --source morningstar --limit 10         Morningstar first 10
  %(prog)s --search "HDFC"                         Search by name (Dhan)
  %(prog)s --isin INF767K01GW5                     Single fund by ISIN
  %(prog)s --merged                                Merged pipeline (all sources)
  %(prog)s --merged --start 0 --end 50             Merged first 50 Dhan + Morningstar match
  %(prog)s --merged-isin INF767K01GW5              Single fund merged from both sources
  %(prog)s --scrape                                Selenium scraper (Morningstar)
  %(prog)s --list-only                             Fetch fund list only
  %(prog)s --dry-run                               Show config, no API calls
  %(prog)s --push-mongo                            Push all merged JSONs to MongoDB in parallel
  %(prog)s --push-mongo --mongo-workers 8          Push to MongoDB with 8 workers
  %(prog)s --push-sql                              Push all merged JSONs to SQL Server
        """,
    )

    # -- Merged pipeline (NEW) --
    merged = parser.add_argument_group("Merged pipeline options")
    merged.add_argument("--merged", action="store_true",
                        help="Run merged pipeline: both Dhan + Morningstar -> unified format")
    merged.add_argument("--merged-isin", type=str, metavar="ISIN",
                        help="Merge a single fund by ISIN from both sources")
    merged.add_argument("--ms-only", action="store_true",
                        help="Process only MS-only funds (skip Dhan), skip already-merged funds")
    merged.add_argument("--skip-ms-only", action="store_true",
                        help="In merged mode, skip Morningstar-only funds (process Dhan + matched only)")
    merged.add_argument("--push-sql-live", dest="push_sql_live", action="store_true", default=True,
                        help="Push each merged fund to SQL Server in real-time during pipeline run (default: enabled)")
    merged.add_argument("--no-push-sql-live", dest="push_sql_live", action="store_false",
                        help="Disable live SQL push during merged pipeline run")
    merged.add_argument("--refresh-lists", action="store_true",
                        help="Force re-fetch fund lists from API/CSV instead of using cached JSON")
    merged.add_argument("--full-refresh", action="store_true",
                        help="Force reprocessing ALL funds (ignore already-merged state in data/merged/)")
    merged.add_argument("--schedule", action="store_true",
                        help="Run the twice-monthly scheduler loop instead of a one-shot scrape")

    # -- Source --
    parser.add_argument("--source", type=str, choices=["dhan", "morningstar"],
                        default=None,
                        help="Override PRIMARY_SOURCE from .env")

    # -- Dhan modes --
    dhan = parser.add_argument_group("Dhan-specific options")
    dhan.add_argument("--search", type=str, metavar="QUERY",
                      help="Search funds by name (Dhan)")
    dhan.add_argument("--isin", type=str,
                      help="Fetch one fund by ISIN code (Dhan)")
    dhan.add_argument("--subcategory", type=str, metavar="CAT",
                      help="Filter by subcategory (Dhan)")
    dhan.add_argument("--nfo", action="store_true",
                      help="Fetch NFO details (Dhan)")
    dhan.add_argument("--peer", type=str, metavar="CAT",
                      help="Peer comparison for subcategory (Dhan)")
    dhan.add_argument("--filter-key", type=str,
                      help="Generic API filter key (Dhan)")
    dhan.add_argument("--filter-value", type=str,
                      help="Generic API filter value (Dhan)")

    # -- Morningstar modes --
    ms = parser.add_argument_group("Morningstar-specific options")
    ms.add_argument("--scrape", action="store_true",
                    help="Run Selenium scraper for Morningstar fund list")
    ms.add_argument("--fund", type=str, default="",
                    help="Process single fund by secId (Morningstar)")
    ms.add_argument("--filter-year", type=str, default="2026",
                    help="Only process funds with NAV date in this year (Morningstar)")
    ms.add_argument("--start-from", type=int, default=1,
                    help="Resume scraping from fund house # (with --scrape)")
    ms.add_argument("--resume", action="store_true",
                    help="Skip funds already saved as JSON")

    # -- Common --
    parser.add_argument("--start", type=int, default=None,
                        help="Start fund index (for merged pipeline or MS-only when --ms-only flag used)")
    parser.add_argument("--end", type=int, default=None,
                        help="End fund index (for merged pipeline or MS-only when --ms-only flag used)")
    parser.add_argument("--ms-only-start", type=int, default=None,
                        help="Start MS-only fund index (during merged pipeline's MS-only stage)")
    parser.add_argument("--ms-only-end", type=int, default=None,
                        help="End MS-only fund index (during merged pipeline's MS-only stage)")
    parser.add_argument("--limit", type=int, default=0,
                        help="Limit number of funds (0=all)")
    parser.add_argument("--list-only", action="store_true",
                        help="Fetch list only - skip detail scraping")
    parser.add_argument("--use-cache", action="store_true",
                        help="Use cached fund_identifiers.json")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show config, no API calls")
    parser.add_argument("--no-db", action="store_true",
                        help="Skip MongoDB even if SAVE_MONGO=true")
    parser.add_argument("--no-fallback", action="store_true",
                        help="Disable automatic fallback for this run")
    parser.add_argument("--no-health-server", action="store_true",
                        help=argparse.SUPPRESS)

    # -- Scheduler --
    scheduler_grp = parser.add_argument_group("Scheduler options")
    scheduler_grp.add_argument("--check-interval", type=int, default=60,
                               metavar="MINUTES",
                               help="How often scheduler mode checks for an active window")
    scheduler_grp.add_argument("--force-run", action="store_true",
                               help="Scheduler mode only: run scraper immediately and exit")

    # -- SQL Server push --
    sql_grp = parser.add_argument_group("SQL Server options")
    sql_grp.add_argument("--push-sql", action="store_true",
                         help="Push all merged JSONs from data/merged/ into the primary SQL Server tables")

    # -- PostgreSQL push --
    postgres_grp = parser.add_argument_group("PostgreSQL options")
    postgres_grp.add_argument("--push-postgres", action="store_true",
                              help="Push all merged JSONs from data/merged/ into PostgreSQL tables")

    # -- MongoDB push --
    mongo_grp = parser.add_argument_group("MongoDB options")
    mongo_grp.add_argument("--push-mongo", action="store_true",
                          help="Push all merged JSONs from data/merged/ to MongoDB (per-ISIN upsert in parallel)")
    mongo_grp.add_argument("--mongo-workers", type=int, default=4,
                          help="Number of parallel workers for MongoDB push (default: 4)")

    return parser.parse_args()


# -------------------------------------------------------------
# Banner / Summary
# -------------------------------------------------------------

def _banner(source: str, mode_label: str, start_idx=None, end_idx=None):
    logger.info("=" * 60)
    logger.info("  MF Unified Scraper - Starting")
    logger.info(f"  Timestamp       : {datetime.now().isoformat()}")
    logger.info(f"  Primary Source  : {source.upper()}")
    logger.info(f"  Mode            : {mode_label}")
    logger.info(f"  Fallback        : {'ON' if FALLBACK_ENABLED else 'OFF'} (threshold: {FALLBACK_THRESHOLD}%)")
    logger.info(f"  SAVE_JSON       : {SAVE_JSON}")
    logger.info(f"  SAVE_MONGO      : {SAVE_MONGO}")
    if start_idx is not None and end_idx is not None:
        logger.info(f"  RANGE           : [{start_idx} : {end_idx}]")
    logger.info("=" * 60)


def _summary(stats, elapsed, source):
    logger.info("=" * 60)
    logger.info("  SCRAPING COMPLETE")
    logger.info(f"  Source Used      : {source.upper()}")
    if stats:
        logger.info(f"  Total processed  : {stats['total']}")
        logger.info(f"  Successful       : {stats['success']}")
        logger.info(f"  Failed           : {stats['failed']}")
        logger.info(f"  Fallback used    : {stats.get('fallback_used', 0)}")
    logger.info(f"  Elapsed time     : {elapsed:.1f}s ({elapsed / 60:.1f}m)")
    logger.info("=" * 60)
    if stats and SAVE_JSON:
        save_json(
            {"run_timestamp": datetime.now().isoformat(),
             "source": source,
             "elapsed_seconds": round(elapsed, 2), **stats},
            DATA_DIR / "last_run_summary.json",
        )


# -------------------------------------------------------------
# Session factories
# -------------------------------------------------------------

def _create_dhan_session():
    from api.dhan.session_manager import create_dhan_session
    logger.info("Creating Dhan browser-like session...")
    return create_dhan_session(warm_up=True)


def _create_ms_session():
    from api.morningstar.session_manager import create_ms_session
    logger.info("Creating Morningstar authenticated session...")
    return create_ms_session()


# -------------------------------------------------------------
# Dhan mode handlers
# -------------------------------------------------------------

def _run_dhan_nfo(session):
    from api.dhan.fund_list_api import fetch_nfo_list
    data = fetch_nfo_list(session)
    if not data:
        logger.warning("No NFO data received.")
        return
    save_json(data, DATA_DIR / "nfo_details.json")
    logger.info(f"Saved {len(data)} NFO records -> data/nfo_details.json")


def _run_dhan_peer(session, subcategory):
    from api.dhan.fund_list_api import fetch_peer_comparison
    data = fetch_peer_comparison(session, subcategory)
    if not data:
        logger.warning(f"No peer data for: {subcategory}")
        return
    slug = subcategory.replace(" ", "_").replace("/", "_")
    out = DATA_DIR / f"peer_{slug}.json"
    save_json(data, out)
    logger.info(f"Saved {len(data)} peer funds -> {out.name}")


def _run_dhan_isin(session, isin_code, ms_session=None):
    from api.dhan.fund_list_api import fetch_all_funds
    from api.dhan.fund_detail_api import fetch_fund_details
    from services.json_saver import save_fund_detail
    from services.mongo_service import upsert_fund

    logger.info(f"Looking up fund ISIN: {isin_code}")
    funds = fetch_all_funds(session, DHAN_PAGE_SIZE, {"dmfm_isin_code": isin_code})
    if not funds:
        logger.error(f"No fund found for ISIN: {isin_code}")
        return

    fund = funds[0]
    isin = fund.get("dmfm_isin_code", isin_code)
    bse = fund.get("dmfm_bse_scheme_code", "")
    cmots = fund.get("dmfm_cmots_scheme_code", "")
    name = fund.get("dmfm_scheme_name", "") or fund.get("dmfm_custom_scheme_name", "")

    logger.info(f"Found: {name}  |  BSE: {bse}  |  CMOTS: {cmots}")
    detail = fetch_fund_details(session, isin, bse, cmots, name)
    save_fund_detail(detail, name or isin)
    upsert_fund(detail)
    logger.info(f"Completed: {name}")


def _run_dhan_search(session, query, args, ms_session=None):
    from api.dhan.fund_list_api import search_funds, extract_fund_identifiers
    from services.fund_processor import process_funds_dhan

    funds = search_funds(session, query)
    if not funds:
        logger.warning(f"No funds found matching '{query}'")
        return None

    logger.info(f"Found {len(funds)} funds matching '{query}'")
    for i, f in enumerate(funds[:10]):
        logger.info(
            f"  [{i:3d}] {f.get('dmfm_scheme_name', 'N/A')}"
            f"  |  ISIN: {f.get('dmfm_isin_code', 'N/A')}"
        )

    if args.list_only:
        slug = query.replace(" ", "_")
        save_json(funds, DATA_DIR / f"search_{slug}.json")
        return None

    identifiers = extract_fund_identifiers(funds)
    start_idx = args.start if args.start is not None else 0
    end_idx = args.end if args.end is not None else len(identifiers)
    subset = identifiers[max(0, start_idx):min(len(identifiers), end_idx)]
    return process_funds_dhan(session, subset, ms_session, 0, len(subset))


def _run_dhan_default(session, args, ms_session=None):
    from api.dhan.fund_list_api import (
        fetch_all_funds, fetch_funds_range, extract_fund_identifiers,
    )
    from services.json_saver import save_master_list, save_fund_identifiers
    from services.fund_processor import process_funds_dhan

    start_idx = args.start if args.start is not None else START_INDEX
    end_idx = args.end if args.end is not None else END_INDEX

    filter_dict = {}
    if args.subcategory:
        filter_dict = {"dmfm_subcategory_name": args.subcategory}
    elif args.filter_key and args.filter_value:
        filter_dict = {args.filter_key: args.filter_value}

    cache_file = DATA_DIR / "fund_identifiers.json"

    if args.use_cache and cache_file.exists():
        logger.info("Loading cached fund identifiers...")
        identifiers = load_json(cache_file)
        logger.info(f"Loaded {len(identifiers)} identifiers from cache")

        if args.subcategory:
            identifiers = [f for f in identifiers if f.get("subcategory_name") == args.subcategory]
            logger.info(f"Filtered cache -> {len(identifiers)} funds")
        elif args.filter_key and args.filter_value:
            identifiers = [f for f in identifiers if f.get(args.filter_key) == args.filter_value]
            logger.info(f"Filtered cache -> {len(identifiers)} funds")

        if args.list_only:
            logger.info("--list-only : done.")
            return None

        subset = identifiers[max(0, start_idx):min(len(identifiers), end_idx)]
        return process_funds_dhan(session, subset, ms_session, 0, len(subset))

    has_custom_range = args.start is not None or args.end is not None
    if has_custom_range and not args.list_only:
        logger.info(f"Smart pagination: fetching ONLY pages for [{start_idx}:{end_idx}]")
        funds = fetch_funds_range(session, start_idx, end_idx, DHAN_PAGE_SIZE, filter_dict)
        if not funds:
            logger.error("No funds fetched in that range.")
            return None
        identifiers = extract_fund_identifiers(funds)
        return process_funds_dhan(session, identifiers, ms_session, 0, len(identifiers))

    # Calculate max_funds based on END_INDEX (stop pagination early)
    max_funds_to_fetch = end_idx if end_idx < 9999 else 0  # 0 = fetch all
    
    if max_funds_to_fetch > 0:
        logger.info(f"Fetching up to {max_funds_to_fetch} funds (smart pagination)...")
    else:
        logger.info("Fetching ALL mutual funds (full pagination)...")
    
    all_funds = fetch_all_funds(session, DHAN_PAGE_SIZE, filter_dict, max_funds_to_fetch)
    if not all_funds:
        logger.error("No funds fetched.")
        return None

    save_master_list(all_funds)
    identifiers = extract_fund_identifiers(all_funds)
    save_fund_identifiers(identifiers)

    if args.list_only:
        logger.info("--list-only : done.")
        return None

    if args.limit > 0:
        identifiers = identifiers[:args.limit]

    subset = identifiers[max(0, start_idx):min(len(identifiers), end_idx)]
    return process_funds_dhan(session, subset, ms_session, 0, len(subset))


# -------------------------------------------------------------
# Morningstar mode handlers
# -------------------------------------------------------------

def _run_morningstar(session, args, dhan_session=None):
    from api.morningstar.fund_scraper import load_funds_from_csv, scrape_funds_selenium, filter_funds_by_year
    from api.morningstar.caller import fetch_fund_data, get_completed_fund_codes
    from services.fund_processor import process_funds_morningstar

    # Calculate max_funds based on END_INDEX for Morningstar
    max_funds_to_load = END_INDEX if END_INDEX < 9999 else 0  # 0 = load all

    # Step 1: Get fund list
    if args.scrape:
        logger.info("Running Selenium scraper...")
        funds = scrape_funds_selenium(save_csv=True, start_from=args.start_from)
    else:
        if max_funds_to_load > 0:
            logger.info(f"Loading up to {max_funds_to_load} funds from CSV...")
        funds = load_funds_from_csv(max_funds=max_funds_to_load)

    if not funds:
        logger.error("No funds loaded. Run with --scrape to fetch fresh data.")
        return None

    logger.info(f"Total funds available: {len(funds)}")

    # Filter single fund
    if args.fund:
        fund_id = args.fund.upper()
        funds = [f for f in funds if f["fund_code"].upper() == fund_id]
        if not funds:
            logger.error(f"Fund {fund_id} not found")
            return None
        logger.info(f"Filtered to single fund: {funds[0]['fund_name']}")

    # Apply limit
    if args.limit > 0:
        funds = funds[:args.limit]
        logger.info(f"Limited to {len(funds)} funds")

    # Filter by year
    if args.filter_year and args.filter_year.lower() != "all":
        funds = filter_funds_by_year(funds, args.filter_year)

    # Dry run
    if args.dry_run:
        logger.info(f"Would process {len(funds)} funds")
        for i, fund in enumerate(funds[:10], 1):
            logger.info(f"  {i}. {fund['fund_name']} ({fund['fund_code']})")
        if len(funds) > 10:
            logger.info(f"  ... and {len(funds) - 10} more")
        return None

    # Apply start/end range
    start_idx = args.start if args.start is not None else 0
    end_idx = args.end if args.end is not None else len(funds)

    # Resume support
    completed_codes = set()
    if args.resume:
        completed_codes = get_completed_fund_codes()
        if completed_codes:
            logger.info(f"RESUME: Found {len(completed_codes)} already-completed - will skip")
            funds = [f for f in funds if f.get("fund_code", "") not in completed_codes]
            logger.info(f"Remaining funds to process: {len(funds)}")

    if args.list_only:
        logger.info("--list-only : done.")
        return None

    return process_funds_morningstar(
        ms_session=session,
        funds=funds,
        dhan_session=dhan_session,
        start=start_idx,
        end=end_idx,
    )


# -------------------------------------------------------------
# Merged mode handlers (NEW)
# -------------------------------------------------------------

def _run_merged_single(dhan_session, ms_session, isin_code, push_sql: bool = False):
    """Scrape a single fund from both sources, merge, and save."""
    from services.fund_processor import process_merged_single_fund
    return process_merged_single_fund(dhan_session, ms_session, isin_code, push_sql=push_sql)


def _run_merged_all(dhan_session, ms_session, args):
    """Run full merged pipeline with optional start/end range."""
    from services.fund_processor import process_merged_all_funds

    start_idx = args.start if args.start is not None else START_INDEX
    end_idx = args.end if args.end is not None else None  # None = all funds

    return process_merged_all_funds(
        dhan_session=dhan_session,
        ms_session=ms_session,
        start=start_idx,
        end=end_idx,
        skip_ms_only=args.skip_ms_only,
        refresh_lists=getattr(args, 'refresh_lists', False),
        full_refresh=getattr(args, 'full_refresh', False),
        push_sql=getattr(args, 'push_sql_live', False),
    )


def _run_ms_only(ms_session, args):
    """Run MS-only pipeline (skip Dhan, process unmerged MS funds)."""
    from services.fund_processor import process_ms_only_funds

    start_idx = args.start if args.start is not None else 0
    end_idx = args.end if args.end is not None else None

    return process_ms_only_funds(
        ms_session=ms_session,
        start=start_idx,
        end=end_idx,
        push_sql=getattr(args, 'push_sql_live', False),
        refresh_lists=getattr(args, 'refresh_lists', False),
        full_refresh=getattr(args, 'full_refresh', False),
    )


def _get_ms_only_range(args):
    """
    Get the start/end indices for MS-only funds within merged pipeline.
    Returns (start, end) tuple.
    
    Precedence:
      1. If --ms-only-start/--ms-only-end are set, use those (MS-only specific range)
      2. Otherwise, start from 0, end from config or None
    """
    ms_only_start = getattr(args, 'ms_only_start', None) or 0
    ms_only_end = getattr(args, 'ms_only_end', None)
    return ms_only_start, ms_only_end


def _merged_summary(stats, elapsed):
    """Print summary for merged pipeline runs."""
    logger.info("=" * 60)
    logger.info("  MERGED SCRAPING COMPLETE")
    if stats and isinstance(stats, dict):
        ok = stats.get("merged_both", 0) + stats.get("dhan_only", 0) + stats.get("ms_only", 0)
        logger.info(f"  Dhan + MS merged : {stats.get('merged_both', 0)}")
        logger.info(f"  Dhan only        : {stats.get('dhan_only', 0)}")
        logger.info(f"  MS only          : {stats.get('ms_only', 0)}")
        logger.info(f"  Skipped (resume) : {stats.get('skipped', 0)}")
        logger.info(f"  Total success    : {ok}")
        logger.info(f"  Failed           : {stats.get('failed', 0)}")
    logger.info(f"  Elapsed time     : {elapsed:.1f}s ({elapsed / 60:.1f}m)")
    logger.info("=" * 60)
    if stats and SAVE_JSON:
        save_json(
            {"run_timestamp": datetime.now().isoformat(),
             "mode": "merged",
             "elapsed_seconds": round(elapsed, 2), **stats},
            DATA_DIR / "last_merged_run_summary.json",
        )


# -------------------------------------------------------------
# SQL Server push mode
# -------------------------------------------------------------

def _run_push_sql():
    """Push all merged JSONs from data/merged/ to SQL Server tables."""
    from services.mssql_service import push_all_merged_funds, ensure_tables
    logger.info("=" * 60)
    logger.info("  SQL Server Push - data/merged/ -> primary MUTUAL_FUND")
    logger.info("=" * 60)
    ensure_tables()
    stats = push_all_merged_funds()
    logger.info("=" * 60)
    logger.info("  SQL PUSH COMPLETE")
    if stats:
        logger.info(f"  Total files      : {stats.get('total', 0)}")
        logger.info(f"  Success          : {stats.get('success', 0)}")
        logger.info(f"  Failed           : {stats.get('failed', 0)}")
        logger.info(f"  Rows -> basic     : {stats.get('basic', 0)}")
        logger.info(f"  Rows -> risk      : {stats.get('risk', 0)}")
        logger.info(f"  Rows -> sector    : {stats.get('sector', 0)}")
        logger.info(f"  Rows -> security  : {stats.get('security', 0)}")
        logger.info(f"  Rows -> analytics : {stats.get('analytics', 0)}")
    logger.info("=" * 60)
    return stats


def _run_push_postgres():
    """Push all merged JSONs from data/merged/ to PostgreSQL tables."""
    from services.postgres_service import push_all_merged_funds, ensure_tables
    logger.info("=" * 60)
    logger.info("  PostgreSQL Push - data/merged/ -> MUTUAL_FUND")
    logger.info("=" * 60)
    ensure_tables()
    stats = push_all_merged_funds()
    logger.info("=" * 60)
    logger.info("  POSTGRESQL PUSH COMPLETE")
    if stats:
        logger.info(f"  Total files      : {stats.get('total', 0)}")
        logger.info(f"  Success          : {stats.get('success', 0)}")
        logger.info(f"  Failed           : {stats.get('failed', 0)}")
        logger.info(f"  Rows -> basic     : {stats.get('basic', 0)}")
        logger.info(f"  Rows -> risk      : {stats.get('risk', 0)}")
        logger.info(f"  Rows -> sector    : {stats.get('sector', 0)}")
        logger.info(f"  Rows -> security  : {stats.get('security', 0)}")
        logger.info(f"  Rows -> analytics : {stats.get('analytics', 0)}")
    logger.info("=" * 60)
    return stats


def _run_push_mongo(max_workers: int = 4):
    """Push all merged JSONs from data/merged/ to MongoDB with per-ISIN upsert in parallel."""
    from services.mongo_service import push_all_merged_to_mongo
    logger.info("=" * 60)
    logger.info("  MongoDB Push - data/merged/ -> WEB_SCRAPING.MF_DATA")
    logger.info("=" * 60)
    stats = push_all_merged_to_mongo(max_workers=max_workers)
    logger.info("=" * 60)
    logger.info("  MONGODB PUSH COMPLETE")
    if stats:
        logger.info(f"  Total files      : {stats.get('total', 0)}")
        logger.info(f"  Success          : {stats.get('success', 0)}")
        logger.info(f"  Failed           : {stats.get('failed', 0)}")
        if stats.get('errors'):
            logger.info(f"  Errors           : {len(stats.get('errors', []))}")
            for err in stats.get('errors', [])[:5]:
                logger.warning(f"    - {err.get('file')}: {err.get('reason')}")
            if len(stats.get('errors', [])) > 5:
                logger.warning(f"    ... and {len(stats.get('errors', [])) - 5} more errors")
    logger.info("=" * 60)
    return stats


# -------------------------------------------------------------
# Entry point
# -------------------------------------------------------------

def main():
    args = parse_args()
    t_start = time.time()

    if args.schedule:
        from scheduler import run_scheduler

        start_health_api_if_enabled(Path(__file__).resolve().parent, logger=logger)
        run_scheduler(
            check_interval_minutes=args.check_interval,
            dry_run=args.dry_run,
            force_run=args.force_run,
            full_refresh=getattr(args, 'full_refresh', False),
            start=args.start,
            end=args.end,
            skip_ms_only=getattr(args, 'skip_ms_only', False),
            ms_only_start=getattr(args, 'ms_only_start', None),
            ms_only_end=getattr(args, 'ms_only_end', None),
            start_health_server=False,
        )
        return

    if not args.no_health_server:
        start_health_api_if_enabled(Path(__file__).resolve().parent, logger=logger)

    # Default behaviour: plain `python main.py` should run unified merged pipeline.
    has_explicit_mode = any([
        args.merged,
        bool(args.merged_isin),
        bool(getattr(args, "ms_only", False)),
        bool(args.source),
        bool(args.nfo),
        bool(args.peer),
        bool(args.isin),
        bool(args.search),
        bool(args.scrape),
        bool(args.fund),
        bool(args.push_sql),
        bool(args.push_postgres),
        bool(args.push_mongo),
        bool(args.list_only),
        bool(args.dry_run),
        bool(args.schedule),
    ])
    if not has_explicit_mode:
        args.merged = True
        logger.info("No mode flags supplied. Defaulting to merged pipeline (Dhan + Morningstar + remaining MS-only).")

    source = args.source or PRIMARY_SOURCE

    # Disable fallback if requested
    if args.no_fallback:
        import config.settings as cfg
        cfg.FALLBACK_ENABLED = False

    # Determine mode label
    if args.merged_isin:
        mode_label = f"Merged Single ISIN -> {args.merged_isin}"
    elif args.merged:
        mode_label = "Merged Pipeline (Dhan + Morningstar -> Unified)"
    elif getattr(args, 'ms_only', False):
        mode_label = "MS-Only Pipeline (Morningstar -> Unified, skip already-merged)"
    elif args.nfo:
        mode_label = "NFO Details (Dhan)"
    elif args.peer:
        mode_label = f"Peer Comparison -> {args.peer} (Dhan)"
    elif args.isin:
        mode_label = f"Single ISIN -> {args.isin} (Dhan)"
    elif args.search:
        mode_label = f"Search -> '{args.search}' (Dhan)"
    elif args.scrape:
        mode_label = "Selenium Scraper (Morningstar)"
    elif args.fund:
        mode_label = f"Single Fund -> {args.fund} (Morningstar)"
    elif args.list_only:
        mode_label = f"List Only ({source})"
    elif args.dry_run:
        mode_label = f"Dry Run ({source})"
    else:
        mode_label = f"Full Scrape ({source})"

    start_idx = args.start if args.start is not None else START_INDEX
    end_idx = args.end if args.end is not None else END_INDEX

    _banner(source, mode_label, start_idx, end_idx)
    print_config_summary()

    # Dry run - just show config
    if args.dry_run and source == "dhan":
        logger.info("Dry run complete.")
        return

    dhan_session = None
    ms_session = None

    try:
        stats = None

        # -- SQL Server push mode --
        if getattr(args, 'push_sql', False):
            _run_push_sql()
            logger.info("SQL push completed in %.1fs", time.time() - t_start)
            return

        # -- PostgreSQL push mode --
        if getattr(args, 'push_postgres', False):
            _run_push_postgres()
            logger.info("PostgreSQL push completed in %.1fs", time.time() - t_start)
            return

        # -- MongoDB push mode --
        if getattr(args, 'push_mongo', False):
            mongo_workers = getattr(args, 'mongo_workers', 4)
            _run_push_mongo(max_workers=mongo_workers)
            logger.info("MongoDB push completed in %.1fs", time.time() - t_start)
            return

        # -- Merged pipeline modes (NEW) --
        if args.merged_isin:
            dhan_session = _create_dhan_session()
            try:
                ms_session = _create_ms_session()
            except Exception:
                logger.warning("Could not create Morningstar session - merging with Dhan only")
            result = _run_merged_single(dhan_session, ms_session, args.merged_isin,
                                        push_sql=getattr(args, 'push_sql_live', False))
            _merged_summary({"merged_both": 1 if result else 0}, time.time() - t_start)

        elif args.merged:
            dhan_session = _create_dhan_session()
            try:
                ms_session = _create_ms_session()
            except Exception:
                logger.warning("Could not create Morningstar session - processing Dhan only")
            stats = _run_merged_all(dhan_session, ms_session, args)
            _merged_summary(stats, time.time() - t_start)

        elif getattr(args, 'ms_only', False):
            try:
                ms_session = _create_ms_session()
            except Exception as exc:
                logger.error(f"Could not create Morningstar session: {exc}")
                sys.exit(1)
            stats = _run_ms_only(ms_session, args)
            _merged_summary(stats, time.time() - t_start)

        # -- Dhan-specific modes --
        elif args.nfo:
            dhan_session = _create_dhan_session()
            _run_dhan_nfo(dhan_session)

        elif args.peer:
            dhan_session = _create_dhan_session()
            _run_dhan_peer(dhan_session, args.peer)

        elif args.isin:
            dhan_session = _create_dhan_session()
            if FALLBACK_ENABLED and not args.no_fallback:
                try:
                    ms_session = _create_ms_session()
                except Exception:
                    logger.warning("Could not create Morningstar session for fallback")
            _run_dhan_isin(dhan_session, args.isin, ms_session)

        elif args.search:
            dhan_session = _create_dhan_session()
            if FALLBACK_ENABLED and not args.no_fallback:
                try:
                    ms_session = _create_ms_session()
                except Exception:
                    logger.warning("Could not create Morningstar session for fallback")
            stats = _run_dhan_search(dhan_session, args.search, args, ms_session)

        # -- Source-based modes --
        elif source == "dhan":
            dhan_session = _create_dhan_session()
            if FALLBACK_ENABLED and not args.no_fallback:
                try:
                    ms_session = _create_ms_session()
                except Exception:
                    logger.warning("Could not create Morningstar session for fallback")
            stats = _run_dhan_default(dhan_session, args, ms_session)

        elif source == "morningstar":
            ms_session = _create_ms_session()
            if FALLBACK_ENABLED and not args.no_fallback:
                try:
                    dhan_session = _create_dhan_session()
                except Exception:
                    logger.warning("Could not create Dhan session for fallback")
            stats = _run_morningstar(ms_session, args, dhan_session)

        # Print summary for non-merged modes
        if not args.merged and not args.merged_isin:
            _summary(stats, time.time() - t_start, source)

    except KeyboardInterrupt:
        logger.warning("Interrupted by user (Ctrl+C)")
    except Exception as exc:
        logger.exception(f"Unhandled error: {exc}")
        sys.exit(1)
    finally:
        if dhan_session:
            dhan_session.close()
        from services.mongo_service import close as close_mongo
        close_mongo()
        try:
            from services.mssql_service import close as close_mssql
            close_mssql()
        except Exception:
            pass
        try:
            from services.postgres_service import close as close_postgres
            close_postgres()
        except Exception:
            pass
        logger.info("Cleanup done. Goodbye!")


if __name__ == "__main__":
    main()
