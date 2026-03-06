"""
Morningstar Fund Parser — Main Entry Point

Flow:
  1. Load fund list (from CSV or fresh Selenium scrape)
  2. Create authenticated HTTP session
  3. For each fund, call all enabled APIs
  4. Save each fund's data as individual JSON
  5. Save combined JSON with all funds
  6. Optionally store in database
"""

import argparse
import logging
import sys
import time
from pathlib import Path

from utils.logger import setup_logging
from utils import config
from utils.session import create_session
from scraper.fund_scraper import load_funds_from_csv, scrape_funds_selenium, filter_funds_by_year
from api.caller import fetch_fund_data, save_fund_json, save_all_funds_json, get_completed_fund_codes
from db.database import DatabaseManager

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Morningstar Fund Data Parser",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                         # Use existing CSV, fetch all enabled APIs
  python main.py --scrape                # Run Selenium scraper first, then fetch APIs
  python main.py --limit 5               # Only process first 5 funds
  python main.py --fund F0GBR06S60       # Process a single fund by secId
  python main.py --dry-run               # Show what would be done without calling APIs
        """,
    )
    parser.add_argument(
        "--scrape",
        action="store_true",
        help="Run Selenium scraper to get fresh fund list before API calls",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Limit number of funds to process (0 = all)",
    )
    parser.add_argument(
        "--fund",
        type=str,
        default="",
        help="Process a single fund by its Fund Code / secId",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show configuration and fund list without making API calls",
    )
    parser.add_argument(
        "--no-db",
        action="store_true",
        help="Skip database storage even if DB_ENABLED=true",
    )
    parser.add_argument(
        "--filter-year",
        type=str,
        default="2026",
        help="Only call APIs for funds with NAV date in this year (default: 2026, 'all' to skip)",
    )
    parser.add_argument(
        "--start-from",
        type=int,
        default=1,
        help="Resume scraping from this fund house number (1-47, use with --scrape)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume from where it stopped — skip funds that already have a JSON in output/funds/",
    )
    return parser.parse_args()


def main():
    # --- Setup ---
    setup_logging()
    args = parse_args()

    logger.info("=" * 70)
    logger.info("MORNINGSTAR FUND PARSER")
    logger.info("=" * 70)

    # Print config summary
    config.print_config_summary()

    # Validate token (only if manual mode)
    if not config.AUTO_REFRESH_TOKEN and not config.API_BEARER_TOKEN:
        logger.error(
            "API_BEARER_TOKEN is not set in .env — cannot call Morningstar APIs.\n"
            "Either:\n"
            "  1. Set AUTO_REFRESH_TOKEN=true (RECOMMENDED) — tokens auto-extracted from browser\n"
            "  2. Set API_BEARER_TOKEN manually from browser dev tools"
        )
        if not args.dry_run and not args.scrape:
            sys.exit(1)

    # --- Step 1: Get fund list ---
    logger.info("-" * 70)
    logger.info("STEP 1: Loading fund list")
    logger.info("-" * 70)

    if args.scrape:
        logger.info("Running Selenium scraper...")
        funds = scrape_funds_selenium(save_csv=True, start_from=args.start_from)
    else:
        funds = load_funds_from_csv()

    if not funds:
        logger.error("No funds loaded. Run with --scrape to fetch fresh data.")
        sys.exit(1)

    logger.info(f"Total funds available: {len(funds)}")

    # Filter to single fund if requested
    if args.fund:
        fund_id = args.fund.upper()
        funds = [f for f in funds if f["fund_code"].upper() == fund_id]
        if not funds:
            logger.error(f"Fund {fund_id} not found in fund list")
            sys.exit(1)
        logger.info(f"Filtered to single fund: {funds[0]['fund_name']}")

    # Apply limit
    if args.limit > 0:
        funds = funds[: args.limit]
        logger.info(f"Limited to {len(funds)} funds")

    # Filter by NAV year for API processing
    if args.filter_year and args.filter_year.lower() != "all":
        funds = filter_funds_by_year(funds, args.filter_year)

    # --- Dry run ---
    if args.dry_run:
        logger.info("\n--- DRY RUN ---")
        logger.info(f"Would process {len(funds)} funds")
        logger.info(f"Enabled APIs: {', '.join(config.get_enabled_apis())}")
        if args.filter_year and args.filter_year.lower() != "all":
            logger.info(f"NAV Year Filter: {args.filter_year}")
        for i, fund in enumerate(funds[:10], 1):
            extra = ""
            if fund.get("category"):
                extra += f" | {fund['category']}"
            if fund.get("latest_nav"):
                extra += f" | NAV: {fund['latest_nav']} ({fund.get('nav_date', '')})"
            logger.info(f"  {i}. {fund['fund_name']} ({fund['fund_code']}){extra}")
        if len(funds) > 10:
            logger.info(f"  ... and {len(funds) - 10} more")
        return

    # --- Step 2: Create session ---
    logger.info("-" * 70)
    logger.info("STEP 2: Creating authenticated session")
    logger.info("-" * 70)

    session = create_session()

    # --- Step 3: Initialize DB (if enabled) ---
    db = DatabaseManager()
    use_db = (config.DB_ENABLED or config.SAVE_MONGO) and not args.no_db

    if use_db:
        logger.info("-" * 70)
        logger.info("STEP 3: Connecting to database")
        logger.info("-" * 70)
        if not db.connect():
            logger.warning("Database connection failed — continuing without DB")
            use_db = False

    # --- Step 4: Process each fund ---
    logger.info("-" * 70)
    logger.info(f"STEP 4: Processing {len(funds)} funds")
    logger.info("-" * 70)

    # Resume support: detect already-completed funds
    completed_codes = set()
    if args.resume:
        completed_codes = get_completed_fund_codes()
        if completed_codes:
            logger.info(f"RESUME MODE: Found {len(completed_codes)} already-completed funds — will skip them")
        else:
            logger.info("RESUME MODE: No previously completed funds found — starting fresh")

    all_funds_data = []
    success_count = 0
    error_count = 0
    skipped_count = 0
    start_time = time.time()

    for idx, fund in enumerate(funds, 1):
        fund_code = fund["fund_code"]
        fund_name = fund["fund_name"]

        # Skip already-completed funds when in resume mode
        if args.resume and fund_code in completed_codes:
            skipped_count += 1
            if skipped_count % 50 == 0:
                logger.info(f"  ... skipped {skipped_count} already-completed funds so far")
            continue

        logger.info(f"\n[{idx}/{len(funds)}] {fund_name} ({fund_code})")

        try:
            # The fund_code from CSV is typically the secId for the API
            fund_data = fetch_fund_data(
                session=session,
                sec_id=fund_code,
                fund_name=fund_name,
                fund_code=fund_code,
                slug=fund.get("slug", ""),
                fund_house=fund.get("fund_house", ""),
                category=fund.get("category", ""),
                latest_nav=fund.get("latest_nav", ""),
                nav_date=fund.get("nav_date", ""),
            )

            # Save individual fund JSON
            save_fund_json(fund_data)

            # Store in DB
            if use_db:
                db.upsert_fund(fund_data)

            all_funds_data.append(fund_data)
            success_count += 1

        except Exception as e:
            logger.error(f"Failed to process {fund_code}: {e}")
            error_count += 1

        # Progress update every 10 funds
        if idx % 10 == 0:
            elapsed = time.time() - start_time
            rate = idx / elapsed if elapsed > 0 else 0
            eta = (len(funds) - idx) / rate if rate > 0 else 0
            logger.info(
                f"--- Progress: {idx}/{len(funds)} | "
                f"OK: {success_count} | Errors: {error_count} | "
                f"ETA: {eta:.0f}s ---"
            )

        # Long delay after every BATCH_SIZE funds (e.g., 100 funds = 10 min break)
        if config.BATCH_SIZE > 0 and idx % config.BATCH_SIZE == 0 and idx < len(funds):
            logger.info(
                f"\n{'='*70}\n"
                f"BATCH COMPLETE: Processed {idx} funds. "
                f"Taking {config.BATCH_DELAY}s ({config.BATCH_DELAY/60:.1f} min) break...\n"
                f"{'='*70}"
            )
            time.sleep(config.BATCH_DELAY)
            logger.info("Resuming processing...\n")

    # --- Step 5: Save combined JSON ---
    logger.info("-" * 70)
    logger.info("STEP 5: Saving combined data")
    logger.info("-" * 70)

    if all_funds_data:
        save_all_funds_json(all_funds_data)

    # --- Cleanup ---
    if use_db:
        fund_count_in_db = db.get_fund_count()
        logger.info(f"Total funds in database: {fund_count_in_db}")
        db.close()

    # --- Summary ---
    elapsed = time.time() - start_time
    logger.info("\n" + "=" * 70)
    logger.info("SUMMARY")
    logger.info("=" * 70)
    logger.info(f"Total Funds Processed : {success_count + error_count}")
    logger.info(f"Successful            : {success_count}")
    logger.info(f"Errors                : {error_count}")
    if args.resume:
        logger.info(f"Skipped (already done): {skipped_count}")
    logger.info(f"Time Elapsed          : {elapsed:.1f}s")
    logger.info(f"Output Directory      : {config.OUTPUT_FULL_PATH}")
    if use_db:
        if config.SAVE_MONGO:
            logger.info(f"MongoDB               : {config.MONGO_DB}.{config.MONGO_COLLECTION}")
        else:
            logger.info(f"Database              : {config.DB_TYPE} ({config.DB_SQLITE_FULL_PATH})")
    logger.info("=" * 70)


if __name__ == "__main__":
    main()
