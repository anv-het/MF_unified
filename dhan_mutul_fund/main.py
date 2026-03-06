"""
╔══════════════════════════════════════════════════════════════╗
║          Dhan Mutual Fund Scraper — Entry Point             ║
╚══════════════════════════════════════════════════════════════╝

Modes:
    python main.py                                 # Full scrape with .env defaults
    python main.py --start 425 --end 430           # Smart pagination — fetches ONLY needed pages
    python main.py --use-cache --start 0 --end 50  # Use cached list, process first 50
    python main.py --list-only                     # Fetch & save master list only
    python main.py --search "HDFC"                 # Search by fund name & scrape
    python main.py --search "HDFC" --list-only     # Search by name, list only
    python main.py --isin INF767K01GW5             # Scrape ONE fund by ISIN
    python main.py --subcategory "Sectoral / Thematic"  # Scrape all in subcategory
    python main.py --nfo                           # Fetch NFO (New Fund Offer) details
    python main.py --peer "Large & Mid Cap Fund"   # Peer comparison by subcategory
"""

import argparse
import sys
import time
from datetime import datetime

from config.settings import (
    START_INDEX, END_INDEX, SAVE_JSON, SAVE_MONGO, PAGE_SIZE,
    DATA_DIR,
)
from api.session_manager import create_session
from api.fund_list_api import (
    fetch_all_funds,
    fetch_funds_range,
    search_funds,
    fetch_nfo_list,
    fetch_peer_comparison,
    extract_fund_identifiers,
)
from api.fund_detail_api import fetch_fund_details
from services.fund_processor import process_funds
from services.json_saver import save_master_list, save_fund_identifiers, save_fund_detail
from services.mongo_service import upsert_fund, close as close_mongo
from utils.logger import get_logger
from utils.helpers import save_json, load_json

logger = get_logger("main")


# ─────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────

def parse_args():
    parser = argparse.ArgumentParser(
        description="Dhan Mutual Fund Data Scraper",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                                       Full scrape (all funds)
  %(prog)s --start 425 --end 430                 Smart pagination — only 1 page fetched!
  %(prog)s --use-cache --start 0 --end 50        Use cached list, scrape first 50
  %(prog)s --list-only                           Fetch & save master fund list only
  %(prog)s --search "HDFC"                       Search by name & scrape matches
  %(prog)s --search "HDFC" --list-only            Search by name, show results only
  %(prog)s --isin INF767K01GW5                   Scrape ONE specific fund
  %(prog)s --subcategory "Sectoral / Thematic"   Scrape all funds in subcategory
  %(prog)s --nfo                                 Fetch & save NFO details
  %(prog)s --peer "Large & Mid Cap Fund"         Peer comparison by subcategory
  %(prog)s --filter-key dmfm_scheme_plan --filter-value DIRECT   Generic filter
        """,
    )

    # ── Mode selection ──
    mode = parser.add_argument_group("Mode (pick one — default: scrape all)")
    mode.add_argument("--search", type=str, metavar="QUERY",
                       help="Search funds by name")
    mode.add_argument("--isin", type=str,
                       help="Fetch details for a single fund by ISIN code")
    mode.add_argument("--subcategory", type=str, metavar="CAT",
                       help="Filter & scrape all funds in a subcategory")
    mode.add_argument("--nfo", action="store_true",
                       help="Fetch NFO (New Fund Offer) details")
    mode.add_argument("--peer", type=str, metavar="CAT",
                       help="Peer comparison for a subcategory (sorted by AUM)")

    # ── Range ──
    parser.add_argument("--start", type=int, default=None,
                        help="Start fund index (overrides .env START_INDEX)")
    parser.add_argument("--end", type=int, default=None,
                        help="End fund index (overrides .env END_INDEX)")

    # ── Behaviour ──
    parser.add_argument("--list-only", action="store_true",
                        help="Fetch / search list only — skip detail scraping")
    parser.add_argument("--use-cache", action="store_true",
                        help="Use cached fund_identifiers.json instead of re-fetching")
    parser.add_argument("--filter-key", type=str,
                        help="Generic API filter key  (e.g. dmfm_subcategory_name)")
    parser.add_argument("--filter-value", type=str,
                        help="Generic API filter value (e.g. Large & Mid Cap Fund)")

    return parser.parse_args()


# ─────────────────────────────────────────────────────────────
# Banner
# ─────────────────────────────────────────────────────────────

def _banner(mode_label: str, start_idx=None, end_idx=None):
    logger.info("=" * 60)
    logger.info("  Dhan Mutual Fund Scraper — Starting")
    logger.info(f"  Timestamp : {datetime.now().isoformat()}")
    logger.info(f"  Mode      : {mode_label}")
    logger.info(f"  SAVE_JSON : {SAVE_JSON}")
    logger.info(f"  SAVE_MONGO: {SAVE_MONGO}")
    logger.info(f"  PAGE_SIZE : {PAGE_SIZE}")
    if start_idx is not None and end_idx is not None:
        logger.info(f"  RANGE     : [{start_idx} : {end_idx}]")
    logger.info("=" * 60)


def _summary(stats, elapsed):
    logger.info("=" * 60)
    logger.info("  SCRAPING COMPLETE")
    if stats:
        logger.info(f"  Total processed : {stats['total']}")
        logger.info(f"  Successful      : {stats['success']}")
        logger.info(f"  Failed          : {stats['failed']}")
    logger.info(f"  Elapsed time    : {elapsed:.1f}s ({elapsed / 60:.1f}m)")
    logger.info("=" * 60)
    if stats and SAVE_JSON:
        save_json(
            {"run_timestamp": datetime.now().isoformat(),
             "elapsed_seconds": round(elapsed, 2), **stats},
            DATA_DIR / "last_run_summary.json",
        )


# ─────────────────────────────────────────────────────────────
# Mode handlers
# ─────────────────────────────────────────────────────────────

def _run_nfo(session):
    """--nfo : Fetch & save NFO (New Fund Offer) details."""
    data = fetch_nfo_list(session)
    if not data:
        logger.warning("No NFO data received.")
        return
    save_json(data, DATA_DIR / "nfo_details.json")
    logger.info(f"Saved {len(data)} NFO records → data/nfo_details.json")
    for nfo in data[:10]:
        logger.info(
            f"  • {nfo.get('SCHEME_NAME', 'N/A')}  "
            f"({nfo.get('START_DATE', '')} → {nfo.get('END_DATE', '')})"
        )
    if len(data) > 10:
        logger.info(f"  … and {len(data) - 10} more")


def _run_peer(session, subcategory):
    """--peer : Peer comparison for a subcategory."""
    data = fetch_peer_comparison(session, subcategory)
    if not data:
        logger.warning(f"No peer data for: {subcategory}")
        return
    slug = subcategory.replace(" ", "_").replace("/", "_")
    out = DATA_DIR / f"peer_{slug}.json"
    save_json(data, out)
    logger.info(f"Saved {len(data)} peer funds → {out.name}")
    for p in data[:10]:
        logger.info(
            f"  • {p.get('dmfm_scheme_name', 'N/A')}  "
            f"AUM: {p.get('dmfm_scheme_aum', 'N/A')}"
        )
    if len(data) > 10:
        logger.info(f"  … and {len(data) - 10} more")


def _run_isin(session, isin_code):
    """--isin : Scrape one specific fund by ISIN code."""
    logger.info(f"Looking up fund ISIN: {isin_code}")

    # Use SearchScript with ISIN filter to get identifiers
    funds = fetch_all_funds(session, PAGE_SIZE, {"dmfm_isin_code": isin_code})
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
    logger.info(f"✓ Completed: {name}")


def _run_search(session, query, args):
    """--search : Search funds by name, optionally scrape them."""
    funds = search_funds(session, query)
    if not funds:
        logger.warning(f"No funds found matching '{query}'")
        return None

    # Show results table
    logger.info(f"Found {len(funds)} funds matching '{query}':")
    for i, f in enumerate(funds):
        logger.info(
            f"  [{i:3d}] {f.get('dmfm_scheme_name', 'N/A')}"
            f"  |  ISIN: {f.get('dmfm_isin_code', 'N/A')}"
            f"  |  Plan: {f.get('dmfm_scheme_plan', '')}"
            f"  |  AUM: {f.get('dmfm_scheme_aum', 'N/A')}"
        )

    if args.list_only:
        slug = query.replace(" ", "_")
        save_json(funds, DATA_DIR / f"search_{slug}.json")
        logger.info(f"Saved search results → data/search_{slug}.json")
        return None

    # Scrape matching funds
    identifiers = extract_fund_identifiers(funds)
    start_idx = args.start if args.start is not None else 0
    end_idx = args.end if args.end is not None else len(identifiers)
    subset = identifiers[max(0, start_idx):min(len(identifiers), end_idx)]
    return process_funds(session, subset, 0, len(subset))


def _run_default(session, args):
    """Default / subcategory / filter mode."""
    start_idx = args.start if args.start is not None else START_INDEX
    end_idx = args.end if args.end is not None else END_INDEX

    # Build API filter
    filter_dict = {}
    if args.subcategory:
        filter_dict = {"dmfm_subcategory_name": args.subcategory}
    elif args.filter_key and args.filter_value:
        filter_dict = {args.filter_key: args.filter_value}

    cache_file = DATA_DIR / "fund_identifiers.json"

    # ── Path A : Cached identifiers ──
    if args.use_cache and cache_file.exists():
        logger.info("Loading cached fund identifiers …")
        identifiers = load_json(cache_file)
        logger.info(f"Loaded {len(identifiers)} identifiers from cache")

        # Local filter on cache
        if args.subcategory:
            identifiers = [f for f in identifiers
                           if f.get("subcategory_name") == args.subcategory]
            logger.info(f"Filtered cache → {len(identifiers)} funds")
        elif args.filter_key and args.filter_value:
            identifiers = [f for f in identifiers
                           if f.get(args.filter_key) == args.filter_value]
            logger.info(f"Filtered cache → {len(identifiers)} funds")

        if args.list_only:
            logger.info("--list-only : done.")
            return None

        subset = identifiers[max(0, start_idx):min(len(identifiers), end_idx)]
        logger.info(f"Processing [{start_idx}:{end_idx}] → {len(subset)} funds")
        return process_funds(session, subset, 0, len(subset))

    # ── Path B : Smart pagination (fast for small ranges) ──
    has_custom_range = args.start is not None or args.end is not None
    if has_custom_range and not args.list_only:
        logger.info(
            f"⚡ Smart pagination: fetching ONLY the pages for [{start_idx}:{end_idx}]"
        )
        funds = fetch_funds_range(session, start_idx, end_idx, PAGE_SIZE, filter_dict)
        if not funds:
            logger.error("No funds fetched in that range. Exiting.")
            return None

        identifiers = extract_fund_identifiers(funds)
        logger.info(f"Got {len(identifiers)} funds — starting detail scrape")
        return process_funds(session, identifiers, 0, len(identifiers))

    # ── Path C : Full pagination ──
    logger.info("Fetching ALL mutual funds (full pagination) …")
    all_funds = fetch_all_funds(session, PAGE_SIZE, filter_dict)
    if not all_funds:
        logger.error("No funds fetched. Exiting.")
        return None

    save_master_list(all_funds)
    identifiers = extract_fund_identifiers(all_funds)
    save_fund_identifiers(identifiers)
    logger.info(f"Extracted {len(identifiers)} fund identifiers")

    if args.list_only:
        logger.info("--list-only : done.")
        return None

    subset = identifiers[max(0, start_idx):min(len(identifiers), end_idx)]
    logger.info(f"Processing [{start_idx}:{end_idx}] → {len(subset)} funds")
    return process_funds(session, subset, 0, len(subset))


# ─────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────

def main():
    args = parse_args()
    t_start = time.time()

    # Resolve range for banner
    start_idx = args.start if args.start is not None else START_INDEX
    end_idx = args.end if args.end is not None else END_INDEX

    # Determine mode label
    if args.nfo:
        mode_label = "NFO Details"
    elif args.peer:
        mode_label = f"Peer Comparison → {args.peer}"
    elif args.isin:
        mode_label = f"Single ISIN → {args.isin}"
    elif args.search:
        mode_label = f"Search → '{args.search}'"
    elif args.subcategory:
        mode_label = f"Subcategory → {args.subcategory}"
    elif args.filter_key and args.filter_value:
        mode_label = f"Filter → {args.filter_key}={args.filter_value}"
    elif args.list_only:
        mode_label = "List Only"
    elif args.use_cache:
        mode_label = "From Cache"
    elif args.start is not None or args.end is not None:
        mode_label = f"Smart Pagination [{start_idx}:{end_idx}]"
    else:
        mode_label = "Full Scrape"

    _banner(mode_label, start_idx, end_idx)

    logger.info("Creating browser-like session …")
    session = create_session(warm_up=True)

    try:
        stats = None

        if args.nfo:
            _run_nfo(session)
        elif args.peer:
            _run_peer(session, args.peer)
        elif args.isin:
            _run_isin(session, args.isin)
        elif args.search:
            stats = _run_search(session, args.search, args)
        else:
            # Default / subcategory / filter
            stats = _run_default(session, args)

        _summary(stats, time.time() - t_start)

    except KeyboardInterrupt:
        logger.warning("Interrupted by user (Ctrl+C)")
    except Exception as exc:
        logger.exception(f"Unhandled error: {exc}")
        sys.exit(1)
    finally:
        session.close()
        close_mongo()
        logger.info("Cleanup done. Goodbye!")


if __name__ == "__main__":
    main()
