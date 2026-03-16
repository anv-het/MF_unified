"""
MF Unified Scraper - Scheduler
================================
Runs the full merged scraping pipeline TWICE per month:
  • Window 1 : day  7 TO 9  of the month  (e.g. 7th, 8th, 9th)
  • Window 2  : day 19 TO 21 of the month  (e.g. 19th, 20th, 21st)

Within each window the run triggers exactly ONCE.
A lightweight JSON state file (`data/scheduler_state.json`) is used to
remember which windows have already been completed so a restart of this
process never causes a double-run.

Usage
-----
    python scheduler.py                   # normal operation (hourly check)
    python scheduler.py --check-interval 30   # check every 30 minutes
    python scheduler.py --dry-run         # print next-window info, no scrape
    python scheduler.py --force-run       # run the scraper right now, ignore windows
"""

import argparse
import json
import logging
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

# ── paths ────────────────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "data" / "scheduler_state.json"
LOG_DIR    = BASE_DIR / "logs"

# ── scraping windows (inclusive day ranges) ───────────────────────────────────
WINDOWS = [
    {"name": "W1", "start_day": 7,  "end_day": 9},
    {"name": "W2", "start_day": 19, "end_day": 21},
]

# ── default check interval (seconds) ─────────────────────────────────────────
DEFAULT_CHECK_INTERVAL_MINUTES = 60


# ─────────────────────────────────────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────────────────────────────────────

def _setup_logger() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / "scheduler.log"

    fmt = "%(asctime)s  %(levelname)-8s  %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    logger = logging.getLogger("mf_scheduler")
    logger.setLevel(logging.DEBUG)

    if not logger.handlers:
        # Console handler
        ch = logging.StreamHandler(sys.stdout)
        ch.setLevel(logging.INFO)
        ch.setFormatter(logging.Formatter(fmt, datefmt))
        logger.addHandler(ch)

        # Rotating file handler (no extra dependency — plain FileHandler)
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(logging.Formatter(fmt, datefmt))
        logger.addHandler(fh)

    return logger


logger = _setup_logger()


# ─────────────────────────────────────────────────────────────────────────────
# State helpers
# ─────────────────────────────────────────────────────────────────────────────

def _load_state() -> dict:
    """Load scheduler state from disk.  Returns {} if file missing/corrupt."""
    if not STATE_FILE.exists():
        return {}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Could not read state file (%s). Starting fresh.", exc)
        return {}


def _save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def _window_key(year: int, month: int, window_name: str) -> str:
    """Return a unique state key for a given year/month/window."""
    return f"{year:04d}-{month:02d}-{window_name}"


# ─────────────────────────────────────────────────────────────────────────────
# Window logic
# ─────────────────────────────────────────────────────────────────────────────

def _active_window(now: datetime):
    """
    Return the window dict that `now` falls inside, or None.
    The check is day-of-month only (time of day is irrelevant).
    """
    today = now.day
    for win in WINDOWS:
        if win["start_day"] <= today <= win["end_day"]:
            return win
    return None


def _days_until_next_window(now: datetime) -> int:
    """
    Compute how many days until the next scraping window opens.
    Used only for informational logging.
    """
    today = now.day
    # Find the nearest future window start this month:
    for win in WINDOWS:
        if win["start_day"] > today:
            return win["start_day"] - today
    # Both windows are past → next is W1 of next month
    # Days remaining in current month + 7 (W1 starts on day 7)
    import calendar
    days_in_month = calendar.monthrange(now.year, now.month)[1]
    return (days_in_month - today) + WINDOWS[0]["start_day"]


# ─────────────────────────────────────────────────────────────────────────────
# Scraper execution
# ─────────────────────────────────────────────────────────────────────────────

def _run_scraper(dry_run: bool = False) -> bool:
    """
    Launch `python main.py` as a subprocess inside the mf_unified directory.
    Returns True on success, False on failure.
    """
    if dry_run:
        logger.info("[DRY-RUN] Would execute: python main.py  (skipped)")
        return True

    logger.info("=" * 60)
    logger.info("  Launching scraper: python main.py")
    logger.info("=" * 60)

    try:
        result = subprocess.run(
            [sys.executable, "main.py"],
            cwd=str(BASE_DIR),
            check=False,           # we handle return code ourselves
        )
        if result.returncode == 0:
            logger.info("Scraper finished successfully (exit code 0).")
            return True
        else:
            logger.error("Scraper exited with code %d.", result.returncode)
            return False
    except Exception as exc:
        logger.exception("Failed to start scraper process: %s", exc)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# Main scheduler loop
# ─────────────────────────────────────────────────────────────────────────────

def run_scheduler(check_interval_minutes: int = DEFAULT_CHECK_INTERVAL_MINUTES,
                  dry_run: bool = False,
                  force_run: bool = False) -> None:
    """
    Infinite loop that wakes up every `check_interval_minutes` minutes and
    decides whether to trigger the scraper.
    """
    logger.info("=" * 60)
    logger.info("  MF Unified Scheduler — Starting")
    logger.info("  Windows  : %s",
                " | ".join(f"W{i+1}: day {w['start_day']}–{w['end_day']}"
                           for i, w in enumerate(WINDOWS)))
    logger.info("  Interval : every %d minute(s)", check_interval_minutes)
    logger.info("  Dry-run  : %s", dry_run)
    logger.info("  State    : %s", STATE_FILE)
    logger.info("=" * 60)

    if force_run:
        logger.info("--force-run flag set.  Running scraper immediately.")
        _run_scraper(dry_run=dry_run)
        logger.info("Force-run complete.  Exiting.")
        return

    while True:
        now = datetime.now()
        state = _load_state()
        win = _active_window(now)

        if win is not None:
            key = _window_key(now.year, now.month, win["name"])
            already_done = state.get(key, {}).get("status") == "completed"

            if already_done:
                logger.debug(
                    "Window %s already completed (ran at %s).  Sleeping.",
                    key, state[key].get("ran_at", "?")
                )
            else:
                logger.info(
                    "Active window: %s (day %d–%d).  Key=%s.  Triggering scraper...",
                    win["name"], win["start_day"], win["end_day"], key,
                )
                success = _run_scraper(dry_run=dry_run)
                # Record outcome regardless of success so we don't spam retries
                state[key] = {
                    "status": "completed" if success else "failed",
                    "ran_at": now.isoformat(),
                    "window": win["name"],
                    "success": success,
                }
                _save_state(state)

                if success:
                    logger.info("Window %s marked as completed.", key)
                else:
                    logger.warning(
                        "Scraper reported failure for window %s.  "
                        "Will NOT retry automatically (to avoid repeated failures).  "
                        "Fix the issue and delete the state key to re-run.", key
                    )
        else:
            days_left = _days_until_next_window(now)
            logger.info(
                "No active window today (day %d).  Next window opens in ~%d day(s).  Sleeping %d min.",
                now.day, days_left, check_interval_minutes,
            )

        time.sleep(check_interval_minutes * 60)


# ─────────────────────────────────────────────────────────────────────────────
# CLI entry point
# ─────────────────────────────────────────────────────────────────────────────

def _parse_args():
    parser = argparse.ArgumentParser(
        description="MF Unified Scraper — twice-monthly scheduler",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scheduler.py                         Run scheduler (hourly checks)
  python scheduler.py --check-interval 30     Check every 30 minutes
  python scheduler.py --dry-run               Print schedule info, no scraping
  python scheduler.py --force-run             Run scraper immediately, ignore dates
        """,
    )
    parser.add_argument(
        "--check-interval", type=int, default=DEFAULT_CHECK_INTERVAL_MINUTES,
        metavar="MINUTES",
        help=f"How often to check whether a window is active (default: {DEFAULT_CHECK_INTERVAL_MINUTES} min)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Show window info but do not actually run the scraper",
    )
    parser.add_argument(
        "--force-run", action="store_true",
        help="Ignore window dates and run the scraper right now, then exit",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    try:
        run_scheduler(
            check_interval_minutes=args.check_interval,
            dry_run=args.dry_run,
            force_run=args.force_run,
        )
    except KeyboardInterrupt:
        logger.info("Scheduler stopped by user (KeyboardInterrupt).  Bye.")
        sys.exit(0)
