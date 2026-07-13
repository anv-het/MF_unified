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
import csv
import json
import logging
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from health.bootstrap import start_health_api_if_enabled
from health.reporter import get_reporter

# ── paths ────────────────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "data" / "scheduler_state.json"
LOG_DIR    = BASE_DIR / "logs"
RUNS_DIR   = BASE_DIR / "data" / "scheduler_runs"
WINDOWS_JSON_DIR = RUNS_DIR / "windows"
WINDOWS_CSV_DIR = RUNS_DIR / "csv"
MERGED_DIR = BASE_DIR / "data" / "merged"
FUNDS_DIR = BASE_DIR / "data" / "funds"
SUMMARY_CANDIDATES = [
    BASE_DIR / "data" / "last_merged_run_summary.json",
    BASE_DIR / "data" / "last_run_summary.json",
]
SCHEDULER_META_KEY = "__scheduler_meta__"

# ── scraping windows (inclusive day ranges) ───────────────────────────────────
def _resolve_windows() -> list:
    """
    Resolve scheduler windows from env.

    SCHEDULER_WINDOW_MODE values:
      - "two" (default): current behavior, 7-9 and 19-21
      - "one": single monthly window, 15-17
    """
    mode = (os.getenv("SCHEDULER_WINDOW_MODE", "two") or "two").strip().lower()
    if mode in ("one", "single", "1"):
        return [
            {"name": "W1", "start_day": 15, "end_day": 17},
        ]
    return [
        {"name": "W1", "start_day": 7,  "end_day": 9},
        {"name": "W2", "start_day": 19, "end_day": 21},
    ]


WINDOWS = _resolve_windows()

# ── default check interval (seconds) ─────────────────────────────────────────
DEFAULT_CHECK_INTERVAL_MINUTES = 60


# ─────────────────────────────────────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────────────────────────────────────

def _setup_logger() -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%d-%m-%Y_%H-%M-%S")
    log_file = LOG_DIR / f"scheduler_{timestamp}.log"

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

        # Timestamped file handler for each scheduler start.
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(logging.Formatter(fmt, datefmt))
        logger.addHandler(fh)

        logger._scheduler_log_date = datetime.now().date()  # type: ignore[attr-defined]
        logger._scheduler_log_file = log_file  # type: ignore[attr-defined]

    return logger


def _roll_scheduler_log_if_needed() -> None:
    """Rotate scheduler log to a new daily file when the calendar day changes."""
    current_date = datetime.now().date()
    if getattr(logger, "_scheduler_log_date", None) == current_date:
        return

    for handler in list(logger.handlers):
        if isinstance(handler, logging.FileHandler):
            logger.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass

    timestamp = datetime.now().strftime("%d-%m-%Y_%H-%M-%S")
    log_file = LOG_DIR / f"scheduler_{timestamp}.log"
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-8s  %(message)s", "%Y-%m-%d %H:%M:%S"))
    logger.addHandler(file_handler)
    logger._scheduler_log_date = current_date  # type: ignore[attr-defined]
    logger._scheduler_log_file = log_file  # type: ignore[attr-defined]
    logger.info("Scheduler log rotated to %s", log_file)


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


def _get_scheduler_meta(state: dict) -> dict:
    """Ensure scheduler meta counters exist in the persisted state."""
    meta = state.get(SCHEDULER_META_KEY)
    if not isinstance(meta, dict):
        meta = {}

    meta.setdefault("launch_count", 0)
    meta.setdefault("scheduler_started_at", None)
    meta.setdefault("total_trigger_count", 0)
    meta.setdefault("total_funds_processed", 0)
    meta.setdefault("total_failed_funds", 0)
    meta.setdefault("total_error_events", 0)
    meta.setdefault("last_run_at", None)
    meta.setdefault("last_success_at", None)
    meta.setdefault("last_failure_at", None)

    state[SCHEDULER_META_KEY] = meta
    return meta


def _window_json_file(window_key: str) -> Path:
    WINDOWS_JSON_DIR.mkdir(parents=True, exist_ok=True)
    return WINDOWS_JSON_DIR / f"{window_key}.json"


def _load_window_report(window_key: str) -> dict:
    path = _window_json_file(window_key)
    if not path.exists():
        return {
            "window_key": window_key,
            "attempts": [],
            "passed_funds": [],
            "failed_funds": [],
            "last_attempt_at": None,
            "resume": {
                "pending_failed_count": 0,
                "pending_failed_funds": [],
            },
        }
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return data
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Could not read window report (%s). Recreating: %s", path, exc)
    return {
        "window_key": window_key,
        "attempts": [],
        "passed_funds": [],
        "failed_funds": [],
        "last_attempt_at": None,
        "resume": {
            "pending_failed_count": 0,
            "pending_failed_funds": [],
        },
    }


def _save_window_report(window_key: str, report: dict) -> Path:
    path = _window_json_file(window_key)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    return path


def _window_key(year: int, month: int, window_name: str) -> str:
    """Return a unique state key for a given year/month/window."""
    return f"{year:04d}-{month:02d}-{window_name}"


def _snapshot_processed_funds() -> set:
    """Capture currently saved fund JSON names (merged + fund details)."""
    names = set()
    for d in (MERGED_DIR, FUNDS_DIR):
        if not d.exists():
            continue
        for p in d.glob("*.json"):
            names.add(p.stem)
    return names


def _pick_latest_summary(started_at: datetime) -> Path:
    """Pick the latest summary file produced by main.py after this run started."""
    best = None
    best_mtime = None
    for p in SUMMARY_CANDIDATES:
        if not p.exists():
            continue
        try:
            mtime = datetime.fromtimestamp(p.stat().st_mtime)
        except OSError:
            continue
        if mtime < started_at:
            continue
        if best is None or mtime > best_mtime:
            best = p
            best_mtime = mtime
    return best


def _extract_failed_funds(summary: dict) -> list:
    failed = []
    if not isinstance(summary, dict):
        return failed
    items = summary.get("failed_funds", [])
    if not isinstance(items, list):
        return failed
    for item in items:
        if isinstance(item, dict):
            name = str(item.get("name") or "").strip()
            reason = str(item.get("reason") or "").strip()
            idx = item.get("index")
            if name:
                failed.append({"name": name, "reason": reason, "index": idx})
    return failed


def _write_window_csv(window_key: str,
                      attempt: int,
                      started_at: datetime,
                      ended_at: datetime,
                      passed_funds: list,
                      failed_funds: list,
                      summary_path: Path) -> Path:
    WINDOWS_CSV_DIR.mkdir(parents=True, exist_ok=True)
    ts = started_at.strftime("%Y%m%d_%H%M%S")
    csv_path = WINDOWS_CSV_DIR / f"{window_key}_{ts}.csv"

    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "window_key",
                "attempt",
                "run_started_at",
                "run_ended_at",
                "status",
                "fund_name",
                "reason",
                "summary_file",
            ],
        )
        writer.writeheader()

        if not passed_funds and not failed_funds:
            writer.writerow({
                "window_key": window_key,
                "attempt": attempt,
                "run_started_at": started_at.isoformat(),
                "run_ended_at": ended_at.isoformat(),
                "status": "run",
                "fund_name": "",
                "reason": "No per-fund changes detected",
                "summary_file": str(summary_path) if summary_path else "",
            })

        for name in sorted(set(passed_funds)):
            writer.writerow({
                "window_key": window_key,
                "attempt": attempt,
                "run_started_at": started_at.isoformat(),
                "run_ended_at": ended_at.isoformat(),
                "status": "passed",
                "fund_name": name,
                "reason": "",
                "summary_file": str(summary_path) if summary_path else "",
            })

        for item in failed_funds:
            writer.writerow({
                "window_key": window_key,
                "attempt": attempt,
                "run_started_at": started_at.isoformat(),
                "run_ended_at": ended_at.isoformat(),
                "status": "failed",
                "fund_name": item.get("name", ""),
                "reason": item.get("reason", ""),
                "summary_file": str(summary_path) if summary_path else "",
            })

    return csv_path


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

def _run_scraper(
    dry_run: bool = False,
    full_refresh: bool = False,
    start: int = None,
    end: int = None,
    skip_ms_only: bool = False,
    ms_only_start: int = None,
    ms_only_end: int = None,
) -> dict:
    """
    Launch `python main.py` as a subprocess inside the mf_unified directory.
    Returns run details including success flag and per-fund pass/fail info.
    """
    started_at = datetime.now()
    before_funds = _snapshot_processed_funds()

    cmd = [sys.executable, "main.py", "--no-health-server"]
    if full_refresh:
        cmd.append("--full-refresh")
    if skip_ms_only:
        cmd.append("--skip-ms-only")
    if start is not None:
        cmd.extend(["--start", str(start)])
    if end is not None:
        cmd.extend(["--end", str(end)])
    if ms_only_start is not None:
        cmd.extend(["--ms-only-start", str(ms_only_start)])
    if ms_only_end is not None:
        cmd.extend(["--ms-only-end", str(ms_only_end)])

    if dry_run:
        logger.info("[DRY-RUN] Would execute: %s (skipped)", " ".join(cmd[1:]))
        return {
            "success": True,
            "returncode": 0,
            "started_at": started_at,
            "ended_at": datetime.now(),
            "passed_funds": [],
            "failed_funds": [],
            "summary_path": None,
        }

    mode_label = "FULL-REFRESH" if full_refresh else "RESUME"
    logger.info("=" * 60)
    logger.info("  Launching scraper (%s mode): %s", mode_label, " ".join(cmd[1:]))
    logger.info("=" * 60)

    try:
        result = subprocess.run(
            cmd,
            cwd=str(BASE_DIR),
            check=False,           # we handle return code ourselves
        )
        ended_at = datetime.now()
        after_funds = _snapshot_processed_funds()
        passed_funds = sorted(after_funds - before_funds)

        summary_path = _pick_latest_summary(started_at)
        failed_funds = []
        if summary_path:
            try:
                with open(summary_path, "r", encoding="utf-8") as f:
                    summary = json.load(f)
                failed_funds = _extract_failed_funds(summary)
            except Exception as exc:
                logger.warning("Could not parse summary file %s: %s", summary_path, exc)

        success = result.returncode == 0 and len(failed_funds) == 0

        if result.returncode == 0 and not failed_funds:
            logger.info("Scraper finished successfully (exit code 0).")
        elif result.returncode == 0 and failed_funds:
            logger.warning(
                "Scraper exited 0 but reported %d failed funds in summary.",
                len(failed_funds),
            )
        else:
            logger.error("Scraper exited with code %d.", result.returncode)

        return {
            "success": success,
            "returncode": result.returncode,
            "started_at": started_at,
            "ended_at": ended_at,
            "passed_funds": passed_funds,
            "failed_funds": failed_funds,
            "summary_path": summary_path,
        }
    except Exception as exc:
        logger.exception("Failed to start scraper process: %s", exc)
        return {
            "success": False,
            "returncode": -1,
            "started_at": started_at,
            "ended_at": datetime.now(),
            "passed_funds": [],
            "failed_funds": [{"name": "scheduler", "reason": str(exc), "index": "scheduler"}],
            "summary_path": None,
        }


# ─────────────────────────────────────────────────────────────────────────────
# Main scheduler loop
# ─────────────────────────────────────────────────────────────────────────────

def run_scheduler(check_interval_minutes: int = DEFAULT_CHECK_INTERVAL_MINUTES,
                  dry_run: bool = False,
                  force_run: bool = False,
                  full_refresh: bool = False,
                  start: int = None,
                  end: int = None,
                  skip_ms_only: bool = False,
                  ms_only_start: int = None,
                  ms_only_end: int = None,
                  start_health_server: bool = True) -> None:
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
    logger.info("  Mode     : %s", "full-refresh" if full_refresh else "resume")
    logger.info("  Range    : start=%s end=%s", start, end)
    logger.info("  MS-only  : %s", "skip" if skip_ms_only else "include")
    logger.info("  State    : %s", STATE_FILE)
    logger.info("=" * 60)

    if start_health_server:
        start_health_api_if_enabled(BASE_DIR, logger=logger)

    scheduler_reporter = get_reporter("scheduler")
    scheduler_reporter.mark_execution_start()

    state = _load_state()
    meta = _get_scheduler_meta(state)
    meta["launch_count"] = int(meta.get("launch_count") or 0) + 1
    meta["scheduler_started_at"] = datetime.now().isoformat()
    _save_state(state)

    if force_run:
        logger.info("--force-run flag set.  Running scraper immediately.")
        state = _load_state()
        meta = _get_scheduler_meta(state)
        meta["total_trigger_count"] = int(meta.get("total_trigger_count") or 0) + 1
        run_info = _run_scraper(
            dry_run=dry_run,
            full_refresh=full_refresh,
            start=start,
            end=end,
            skip_ms_only=skip_ms_only,
            ms_only_start=ms_only_start,
            ms_only_end=ms_only_end,
        )
        passed_now = run_info.get("passed_funds", []) or []
        failed_now = run_info.get("failed_funds", []) or []
        success = bool(run_info.get("success"))
        processed_now = len(passed_now) + len(failed_now)
        now_iso = datetime.now().isoformat()

        meta["last_run_at"] = now_iso
        meta["total_funds_processed"] = int(meta.get("total_funds_processed") or 0) + processed_now
        meta["total_failed_funds"] = int(meta.get("total_failed_funds") or 0) + len(failed_now)
        if success:
            meta["last_success_at"] = now_iso
        else:
            meta["last_failure_at"] = now_iso
            meta["total_error_events"] = int(meta.get("total_error_events") or 0) + max(1, len(failed_now))
            scheduler_reporter.mark_execution_error(
                int(run_info.get("returncode") or 1),
                f"force-run failed: returncode={run_info.get('returncode')} failed_funds={len(failed_now)}",
            )

        _save_state(state)
        scheduler_reporter.mark_data_fetch(int(meta.get("total_funds_processed") or 0))
        logger.info(
            "Force-run status: success=%s passed=%d failed=%d",
            run_info.get("success"),
            len(run_info.get("passed_funds", [])),
            len(run_info.get("failed_funds", [])),
        )
        logger.info("Force-run complete.  Exiting.")
        scheduler_reporter.mark_execution_end(0 if success else 1)
        return

    try:
        while True:
            _roll_scheduler_log_if_needed()
            now = datetime.now()
            state = _load_state()
            meta = _get_scheduler_meta(state)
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
                    report = _load_window_report(key)
                    attempt_no = len(report.get("attempts", [])) + 1
                    pending = report.get("resume", {}).get("pending_failed_count", 0)
                    logger.info(
                        "Active window: %s (day %d–%d). Key=%s. Attempt=%d. Pending failed=%d. Triggering scraper...",
                        win["name"], win["start_day"], win["end_day"], key, attempt_no, pending,
                    )

                    meta["total_trigger_count"] = int(meta.get("total_trigger_count") or 0) + 1
                    _save_state(state)

                    run_info = _run_scraper(
                        dry_run=dry_run,
                        full_refresh=full_refresh,
                        start=start,
                        end=end,
                        skip_ms_only=skip_ms_only,
                        ms_only_start=ms_only_start,
                        ms_only_end=ms_only_end,
                    )
                    passed_now = run_info.get("passed_funds", []) or []
                    failed_now = run_info.get("failed_funds", []) or []
                    success = bool(run_info.get("success"))
                    processed_now = len(passed_now) + len(failed_now)
                    now_iso = datetime.now().isoformat()

                    meta["last_run_at"] = now_iso
                    meta["total_funds_processed"] = int(meta.get("total_funds_processed") or 0) + processed_now
                    meta["total_failed_funds"] = int(meta.get("total_failed_funds") or 0) + len(failed_now)
                    if success:
                        meta["last_success_at"] = now_iso
                    else:
                        meta["last_failure_at"] = now_iso
                        meta["total_error_events"] = int(meta.get("total_error_events") or 0) + max(1, len(failed_now))
                        scheduler_reporter.mark_execution_error(
                            int(run_info.get("returncode") or 1),
                            f"window={key} returncode={run_info.get('returncode')} failed_funds={len(failed_now)}",
                        )

                    scheduler_reporter.mark_data_fetch(int(meta.get("total_funds_processed") or 0))

                    # Update per-window JSON tracking
                    passed_total = set(report.get("passed_funds", []))
                    passed_total.update(passed_now)

                    failed_total = set(report.get("failed_funds", []))
                    failed_total.update(item.get("name", "") for item in failed_now if item.get("name"))
                    failed_total -= passed_total

                    summary_path = run_info.get("summary_path")
                    csv_path = _write_window_csv(
                        window_key=key,
                        attempt=attempt_no,
                        started_at=run_info.get("started_at", now),
                        ended_at=run_info.get("ended_at", datetime.now()),
                        passed_funds=passed_now,
                        failed_funds=failed_now,
                        summary_path=summary_path,
                    )

                    report.setdefault("attempts", []).append({
                        "attempt": attempt_no,
                        "started_at": run_info.get("started_at", now).isoformat(),
                        "ended_at": run_info.get("ended_at", datetime.now()).isoformat(),
                        "success": success,
                        "returncode": run_info.get("returncode"),
                        "passed_count": len(passed_now),
                        "failed_count": len(failed_now),
                        "failed_funds": failed_now,
                        "summary_file": str(summary_path) if summary_path else None,
                        "csv_file": str(csv_path),
                    })
                    report["passed_funds"] = sorted(passed_total)
                    report["failed_funds"] = sorted(x for x in failed_total if x)
                    report["last_attempt_at"] = datetime.now().isoformat()
                    report["resume"] = {
                        "pending_failed_count": len(report["failed_funds"]),
                        "pending_failed_funds": report["failed_funds"],
                    }
                    report_path = _save_window_report(key, report)

                    # Record scheduler state for this window
                    state[key] = {
                        "status": "completed" if success else "failed",
                        "ran_at": now.isoformat(),
                        "window": win["name"],
                        "success": success,
                        "attempt": attempt_no,
                        "report_file": str(report_path),
                        "csv_file": str(csv_path),
                        "failed_funds": len(failed_now),
                        "passed_funds": len(passed_now),
                    }
                    _save_state(state)

                    if success:
                        logger.info("Window %s marked as completed.", key)
                    else:
                        logger.warning(
                            "Window %s has %d pending failed funds. Resume will continue on next scheduler check.",
                            key,
                            len(report.get("failed_funds", [])),
                        )
            else:
                days_left = _days_until_next_window(now)
                logger.info(
                    "No active window today (day %d).  Next window opens in ~%d day(s).  Sleeping %d min.",
                    now.day, days_left, check_interval_minutes,
                )

            time.sleep(check_interval_minutes * 60)
    finally:
        scheduler_reporter.mark_execution_end(0)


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
    parser.add_argument(
        "--full-refresh", action="store_true",
        help="Run scheduler-triggered scraping in full-refresh mode (default is resume mode)",
    )
    parser.add_argument(
        "--start", type=int, default=None,
        help="Start fund index passed to main.py in schedule mode (0-based)",
    )
    parser.add_argument(
        "--end", type=int, default=None,
        help="End fund index passed to main.py in schedule mode (0-based, exclusive)",
    )
    parser.add_argument(
        "--skip-ms-only", action="store_true",
        help="Pass --skip-ms-only to main.py when scheduler triggers a run",
    )
    parser.add_argument(
        "--ms-only-start", type=int, default=None,
        help="MS-only fund start index passed to main.py in schedule mode (0-based)",
    )
    parser.add_argument(
        "--ms-only-end", type=int, default=None,
        help="MS-only fund end index passed to main.py in schedule mode (0-based, exclusive)",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    try:
        run_scheduler(
            check_interval_minutes=args.check_interval,
            dry_run=args.dry_run,
            force_run=args.force_run,
            full_refresh=args.full_refresh,
            start=args.start,
            end=args.end,
            skip_ms_only=args.skip_ms_only,
            ms_only_start=args.ms_only_start,
            ms_only_end=args.ms_only_end,
        )
    except KeyboardInterrupt:
        logger.info("Scheduler stopped by user (KeyboardInterrupt).  Bye.")
        sys.exit(0)
