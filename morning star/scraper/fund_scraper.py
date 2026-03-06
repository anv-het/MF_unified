"""
Fund Scraper — Enhanced Selenium scraper for ALL mutual funds from Morningstar India.
Extracts: Fund Name, Fund Code, Slug, URL, Fund House, Category, Latest NAV, NAV Date.
Handles pagination to capture all ~15,000 funds across all fund houses.

Page structure (discovered via debug):
  - Fund table: <table class="mds-data-table responsive-table">
  - Pagination: <div class="mds-pagination"> containing <span id="...pagerFunds">
      with "Next >" link using __doPostBack
  - Show Rows dropdown: <select id="...ddlShowRowCount"> with options 10/25/50/100
  - Overlay: <div class="blockUI blockOverlay"> appears during postback
  - Total count: <span id="...lblTotalRows">
"""

import csv
import re
import time
import logging
from pathlib import Path
from typing import Optional, List, Dict, Tuple

from utils import config

logger = logging.getLogger(__name__)

# Column headers for the enhanced CSV
CSV_COLUMNS = [
    "Fund Name", "Fund Code", "Slug", "URL", "Fund House",
    "Category", "Latest NAV", "NAV Date",
]


def _write_csv_snapshot(funds: List[Dict[str, str]], path: Path) -> None:
    """Write a CSV snapshot of the current fund list (overwrites)."""
    if not funds:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            writer.writeheader()
            for fund in funds:
                writer.writerow({
                    "Fund Name": fund.get("fund_name", ""),
                    "Fund Code": fund.get("fund_code", ""),
                    "Slug": fund.get("slug", ""),
                    "URL": fund.get("url", ""),
                    "Fund House": fund.get("fund_house", ""),
                    "Category": fund.get("category", ""),
                    "Latest NAV": fund.get("latest_nav", ""),
                    "NAV Date": fund.get("nav_date", ""),
                })
    except Exception as e:
        logger.warning(f"Could not write CSV snapshot: {e}")

# ASP.NET element IDs
_ID_FUND_HOUSES = "ctl00_ContentPlaceHolder1_ddlFundHouses"
_ID_GO_BUTTON = "ctl00_ContentPlaceHolder1_btnGo"
_ID_SHOW_ROWS = "ctl00_ContentPlaceHolder1_ddlShowRowCount"
_ID_PAGER = "ctl00_ContentPlaceHolder1_pagerFunds"
_ID_TOTAL_ROWS = "ctl00_ContentPlaceHolder1_lblTotalRows"
_OVERLAY_CSS = ".blockUI.blockOverlay"


# ---------------------------------------------------------------------------
# CSV Fund Loader
# ---------------------------------------------------------------------------

def load_funds_from_csv(csv_path: Optional[Path] = None) -> List[Dict[str, str]]:
    """
    Load fund list from CSV (previously scraped).
    Returns list of dicts with keys:
        fund_name, fund_code, slug, url, fund_house, category, latest_nav, nav_date
    """
    if csv_path is None:
        csv_path = config.FUND_CSV_FULL_PATH

    if not csv_path.exists():
        logger.error(f"Fund CSV not found: {csv_path}")
        logger.info("Run with --scrape to fetch fresh data.")
        return []

    funds = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            funds.append({
                "fund_name": row.get("Fund Name", ""),
                "fund_code": row.get("Fund Code", ""),
                "slug": row.get("Slug", ""),
                "url": row.get("URL", ""),
                "fund_house": row.get("Fund House", ""),
                "category": row.get("Category", ""),
                "latest_nav": row.get("Latest NAV", ""),
                "nav_date": row.get("NAV Date", ""),
            })

    logger.info(f"Loaded {len(funds)} funds from {csv_path}")
    return funds


def filter_funds_by_year(
    funds: List[Dict[str, str]], year: str = "2026"
) -> List[Dict[str, str]]:
    """
    Filter funds whose NAV Date contains the given year.
    Use to limit API calls to funds with recent data.
    """
    filtered = [f for f in funds if year in f.get("nav_date", "")]
    logger.info(
        f"Filtered to {len(filtered)} funds with NAV date in {year} "
        f"(from {len(funds)} total)"
    )
    return filtered


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------

def _setup_chrome():
    """Initialize Chrome browser with proper options."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options

    opts = Options()
    if config.SELENIUM_HEADLESS:
        opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1920,1080")
    opts.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    driver = webdriver.Chrome(options=opts)
    driver.implicitly_wait(10)
    return driver


def _wait_for_overlay(driver, timeout: int = 20):
    """Wait for the blockUI overlay to disappear after a postback."""
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    try:
        # First, briefly wait for overlay to APPEAR
        WebDriverWait(driver, 3).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, _OVERLAY_CSS))
        )
    except Exception:
        pass  # Overlay may never appear for fast responses

    try:
        # Then wait for overlay to disappear
        WebDriverWait(driver, timeout).until(
            EC.invisibility_of_element_located((By.CSS_SELECTOR, _OVERLAY_CSS))
        )
    except Exception:
        pass

    # Wait for fund table to be present (ensures DOM is ready)
    try:
        WebDriverWait(driver, timeout).until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, "table.mds-data-table")
            )
        )
    except Exception:
        pass
    time.sleep(1)


def _click_go_button(driver) -> bool:
    """Click the Go button via JavaScript (bypasses overlay interception)."""
    try:
        driver.execute_script(
            f"document.getElementById('{_ID_GO_BUTTON}').click()"
        )
        return True
    except Exception:
        logger.debug("Go button not found — page may auto-postback on dropdown change")
        return False


def _set_show_rows(driver, value: str = "100"):
    """
    Change the 'Show Rows' dropdown to display more funds per page.
    Options: '10', '25', '50', '100'.

    The dropdown uses select2 (hidden <select> + custom UI), so we must
    set the value via JS and trigger __doPostBack manually.

    IMPORTANT: __doPostBack must be called via setTimeout to avoid
    Selenium strict-mode errors ('caller'/'callee' not allowed).
    """
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    try:
        # Get reference to current table for staleness detection
        old_table = None
        try:
            old_table = driver.find_element(
                By.CSS_SELECTOR, "table.mds-data-table"
            )
        except Exception:
            pass

        # The ASP.NET control name uses $ separators (ID uses _)
        postback_name = _ID_SHOW_ROWS.replace('_', '$')

        # Use setTimeout to call __doPostBack in the page's own context
        # (not Selenium's strict-mode wrapper, which forbids arguments.callee)
        js = (
            "var sel = document.getElementById('" + _ID_SHOW_ROWS + "');"
            "if (sel) { sel.value = '" + value + "'; "
            "setTimeout(function(){ __doPostBack('"
            + postback_name + "', ''); }, 0); }"
        )
        driver.execute_script(js)

        # Brief wait for setTimeout to fire and postback to start
        time.sleep(1)

        # Wait for the OLD table to go stale (proves DOM refreshed)
        if old_table:
            try:
                WebDriverWait(driver, 20).until(
                    EC.staleness_of(old_table)
                )
            except Exception:
                pass

        # Wait for overlay to clear and new table to appear
        _wait_for_overlay(driver, timeout=25)

        # Extra wait for DOM to stabilize after postback
        time.sleep(2)

        logger.debug(f"Show Rows changed to {value} via setTimeout postback")
    except Exception as e:
        logger.debug(f"Could not set Show Rows to {value}: {e}")


def _get_total_rows(driver) -> int:
    """Read the 'Displaying X to Y of Z results' total."""
    from selenium.webdriver.common.by import By

    try:
        el = driver.find_element(By.ID, _ID_TOTAL_ROWS)
        return int(el.text.strip())
    except Exception:
        return 0


def _find_fund_table(driver):
    """Locate the fund data table by its CSS class."""
    from selenium.webdriver.common.by import By

    # Primary: find by class (discovered from HTML dump)
    try:
        return driver.find_element(By.CSS_SELECTOR, "table.mds-data-table")
    except Exception:
        pass

    # Fallback: header row contains "Fund Name" + "NAV"
    tables = driver.find_elements(By.TAG_NAME, "table")
    for table in tables:
        try:
            first_row = table.find_elements(By.TAG_NAME, "tr")
            if not first_row:
                continue
            header_text = first_row[0].text
            if "Fund Name" in header_text and "NAV" in header_text:
                return table
        except Exception:
            continue

    return None


def _parse_fund_table(driver, fund_house_name: str) -> List[Dict[str, str]]:
    """Parse all fund rows on the current page."""
    from selenium.webdriver.common.by import By

    funds = []  # type: List[Dict[str, str]]
    fund_table = _find_fund_table(driver)
    if fund_table is None:
        return funds

    rows = fund_table.find_elements(By.TAG_NAME, "tr")
    for row in rows:
        try:
            cells = row.find_elements(By.TAG_NAME, "td")
            if len(cells) < 4:
                continue

            # Column 0 — Fund Name (contains <a class="identity-cell-value">
            #             linking to /overview.aspx)
            name_cell = cells[0]
            fund_link = None

            # Try specific class first
            try:
                fund_link = name_cell.find_element(
                    By.CSS_SELECTOR, "a.identity-cell-value"
                )
            except Exception:
                pass

            # Fallback: any link to overview.aspx
            if fund_link is None:
                for a in name_cell.find_elements(By.TAG_NAME, "a"):
                    href = a.get_attribute("href") or ""
                    if "/mutualfunds/" in href and "/overview.aspx" in href:
                        fund_link = a
                        break

            if fund_link is None:
                continue

            href = fund_link.get_attribute("href")
            fund_name = fund_link.text.strip()
            if not fund_name:
                continue

            match = re.search(
                r"/mutualfunds/(f[0-9a-z]+)/(.*?)/overview\.aspx",
                href,
                re.IGNORECASE,
            )
            if not match:
                continue

            fund_code = match.group(1).upper()
            slug = match.group(2)

            # Column 1 — Category (may have <span class="tiles-label">)
            cat_text = cells[1].text.strip() if len(cells) > 1 else ""
            category = re.sub(r"^Category\s*:\s*", "", cat_text).strip()

            # Column 2 — Latest NAV
            nav_text = cells[2].text.strip() if len(cells) > 2 else ""
            latest_nav = re.sub(r"^Latest NAV\s*:\s*", "", nav_text).strip()

            # Column 3 — NAV Date
            date_text = cells[3].text.strip() if len(cells) > 3 else ""
            nav_date = re.sub(r"^NAV Date\s*:\s*", "", date_text).strip()

            funds.append({
                "fund_name": fund_name,
                "fund_code": fund_code,
                "slug": slug,
                "url": href,
                "fund_house": fund_house_name,
                "category": category,
                "latest_nav": latest_nav,
                "nav_date": nav_date,
            })
        except Exception:
            continue

    return funds


def _click_next_page(driver) -> bool:
    """
    Click the 'Next >' link in the ASP.NET DataPager.

    Pagination lives in <div class="mds-pagination"> with
    <span id="...pagerFunds" class="NumericPagerField"> containing:
        << First | < Previous | <span>1</span> | <a>2</a> | ... | Next > | Last >>

    IMPORTANT: Uses element.click() via JS (arguments[0].click()), NOT
    __doPostBack directly — Selenium's execute_script runs in strict mode
    which breaks ASP.NET's validation code that uses arguments.callee.

    Returns True if successfully navigated to next page.
    """
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC

    try:
        pager = driver.find_element(By.ID, _ID_PAGER)
    except Exception:
        try:
            pager = driver.find_element(By.CSS_SELECTOR, "div.mds-pagination")
        except Exception:
            logger.debug("      Pagination: pager element not found")
            return False

    links = pager.find_elements(By.TAG_NAME, "a")
    if not links:
        logger.debug("      Pagination: no links found in pager")
        return False

    # Look for "Next >" link that is enabled and has a __doPostBack href
    next_link = None
    link_info = []

    for link in links:
        try:
            text = link.text.strip()
            href = link.get_attribute("href") or ""
            disabled = link.get_attribute("disabled")
            link_info.append(f"'{text}' disabled={disabled}")

            if "Next" in text and not disabled and "__doPostBack" in href:
                next_link = link
        except Exception:
            continue

    logger.debug(f"      Pagination links: [{', '.join(link_info)}]")

    if next_link:
        logger.debug("      Clicking Next > link via element.click()")
        # Get ref to current table for staleness detection
        old_table = None
        try:
            old_table = driver.find_element(
                By.CSS_SELECTOR, "table.mds-data-table"
            )
        except Exception:
            pass

        # Click the <a> element — this triggers its href="javascript:__doPostBack(...)"
        # in the PAGE'S own context (not Selenium strict mode)
        driver.execute_script("arguments[0].click();", next_link)

        # Wait for the old table to become stale (page refreshing)
        if old_table:
            try:
                WebDriverWait(driver, 15).until(
                    EC.staleness_of(old_table)
                )
            except Exception:
                pass

        _wait_for_overlay(driver, timeout=20)
        
        # Extra wait for DOM to fully stabilize after postback
        time.sleep(2)
        
        return True

    # Fallback: click the next numeric page link
    current_page = None
    spans = pager.find_elements(By.TAG_NAME, "span")
    for span in spans:
        t = span.text.strip()
        if t.isdigit():
            current_page = int(t)
            break

    if current_page:
        for link in links:
            try:
                t = link.text.strip()
                href = link.get_attribute("href") or ""
                disabled = link.get_attribute("disabled")
                if t.isdigit() and int(t) == current_page + 1 and not disabled:
                    if "__doPostBack" in href:
                        logger.debug(f"      Clicking page {current_page + 1} link")
                        old_table = None
                        try:
                            old_table = driver.find_element(
                                By.CSS_SELECTOR, "table.mds-data-table"
                            )
                        except Exception:
                            pass

                        driver.execute_script("arguments[0].click();", link)

                        if old_table:
                            try:
                                WebDriverWait(driver, 15).until(
                                    EC.staleness_of(old_table)
                                )
                            except Exception:
                                pass

                        _wait_for_overlay(driver, timeout=20)
                        time.sleep(2)  # Extra stabilization wait
                        return True
            except Exception:
                continue

    logger.debug("      Pagination: no clickable Next link found")
    return False


def _scrape_fund_house(
    driver, fund_house_name: str, fund_codes_seen: set
) -> Tuple[List[Dict[str, str]], int]:
    """
    Scrape all paginated pages for one fund-house selection.

    Returns:
        (new_funds, pages_scraped)
    """
    new_funds = []  # type: List[Dict[str, str]]
    pages_scraped = 0
    max_pages = 200  # safety limit
    page_timeout = 70  # seconds — allow for slow page loads
    stuck_count = 0  # Track consecutive pages with no new funds
    last_first_code = None  # Track first fund code to detect stuck pagination

    while pages_scraped < max_pages:
        page_start = time.time()
        page_funds = _parse_fund_table(driver, fund_house_name)
        pages_scraped += 1

        # Capture first fund code to detect if page is stuck
        current_first_code = page_funds[0]["fund_code"] if page_funds else None

        page_new = 0
        for fund in page_funds:
            code = fund["fund_code"]
            if code not in fund_codes_seen:
                fund_codes_seen.add(code)
                new_funds.append(fund)
                page_new += 1

        logger.info(
            f"      Page {pages_scraped}: {len(page_funds)} rows, "
            f"{page_new} new (total new: {len(new_funds)})"
        )

        # Detect stuck pagination (same page loading repeatedly)
        if page_new == 0 and current_first_code == last_first_code and current_first_code:
            stuck_count += 1
            if stuck_count >= 3:
                logger.warning(
                    f"      Pagination stuck (same page 3+ times), "
                    f"stopping for this fund house"
                )
                break
        else:
            stuck_count = 0

        last_first_code = current_first_code

        if not page_funds:
            break

        # Try to go to next page (with timeout check)
        try:
            has_next = _click_next_page(driver)
        except Exception as e:
            logger.debug(f"      Pagination error: {e}")
            has_next = False

        elapsed = time.time() - page_start
        if elapsed > page_timeout:
            logger.warning(
                f"      Page took {elapsed:.0f}s (>{page_timeout}s limit), "
                f"stopping pagination for this fund house"
            )
            break

        if not has_next:
            break  # No more pages

    return new_funds, pages_scraped


# ---------------------------------------------------------------------------
# Main Scraper Entry Point
# ---------------------------------------------------------------------------

def scrape_funds_selenium(save_csv: bool = True, start_from: int = 1) -> List[Dict[str, str]]:
    """
    Scrape ALL funds from Morningstar India factsheets page.

    Iterates every fund house, handles table pagination, and extracts:
    Fund Name, Fund Code, Slug, URL, Fund House, Category, Latest NAV, NAV Date.

    Args:
        save_csv: Write incremental CSV snapshots
        start_from: Resume from this fund house index (1-based)

    Returns:
        List of fund dicts (~15,000 expected).
    """
    try:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import Select
    except ImportError:
        logger.error("Selenium not installed. Run: pip install selenium")
        return []

    logger.info("=" * 70)
    logger.info("MORNINGSTAR FUND SCRAPER — ALL FUNDS + NAV DATA")
    logger.info("=" * 70)

    logger.info("[1/4] Initializing browser...")
    try:
        driver = _setup_chrome()
        logger.info("Browser ready")
    except Exception as e:
        logger.error(f"Failed to start Chrome: {e}")
        return []

    factsheet_url = "https://www.morningstar.in/funds/factsheets.aspx"
    all_funds = []   # type: List[Dict[str, str]]
    fund_codes_seen = set()  # type: set

    try:
        # --- Load page ---
        logger.info(f"[2/4] Loading: {factsheet_url}")
        driver.get(factsheet_url)
        time.sleep(config.SELENIUM_PAGE_LOAD_WAIT)
        _wait_for_overlay(driver)
        logger.info("Page loaded")

        # --- Fund houses ---
        logger.info("[3/4] Reading fund house list...")
        fh_select = Select(
            driver.find_element(By.ID, _ID_FUND_HOUSES)
        )
        fund_houses = [
            (opt.get_attribute("value"), opt.text)
            for opt in fh_select.options
            if opt.get_attribute("value") != "0"
        ]
        logger.info(f"Found {len(fund_houses)} fund houses")

        # --- Iterate fund houses ---
        logger.info(f"[4/4] Scraping funds (with pagination, 100 rows/page)...")
        if start_from > 1:
            logger.info(f"     Resuming from fund house #{start_from}\n")
        else:
            logger.info("")
        show_rows_set = False
        refresh_interval = 10  # Refresh page every N fund houses to clear state

        for idx, (fh_code, fh_name) in enumerate(fund_houses, 1):
            # Skip if resuming from a later fund house
            if idx < start_from:
                continue
            logger.info(f"  [{idx}/{len(fund_houses)}] {fh_name}")

            try:
                # Refresh page every N fund houses to clear ASP.NET ViewState corruption
                if idx > 1 and (idx - start_from) % refresh_interval == 0:
                    logger.info("    Refreshing page to clear state...")
                    driver.get(factsheet_url)
                    time.sleep(config.SELENIUM_PAGE_LOAD_WAIT)
                    _wait_for_overlay(driver)
                    show_rows_set = False  # Will need to set Show Rows again

                # Get current total BEFORE selecting to detect if page changes
                old_total = _get_total_rows(driver)

                # Re-locate dropdown (DOM refreshes after each postback)
                dropdown = Select(
                    driver.find_element(By.ID, _ID_FUND_HOUSES)
                )
                dropdown.select_by_value(fh_code)
                time.sleep(1)

                # Click Go via JS (bypasses overlay)
                _click_go_button(driver)
                _wait_for_overlay(driver, timeout=20)

                # Verify the page actually changed by checking total count
                total = _get_total_rows(driver)
                retry_count = 0
                while total == old_total and total > 0 and retry_count < 3:
                    logger.warning(
                        f"    Page didn't change (total still {total}), "
                        f"retrying fund house selection..."
                    )
                    time.sleep(2)
                    dropdown = Select(
                        driver.find_element(By.ID, _ID_FUND_HOUSES)
                    )
                    dropdown.select_by_value(fh_code)
                    time.sleep(1)
                    _click_go_button(driver)
                    _wait_for_overlay(driver, timeout=20)
                    total = _get_total_rows(driver)
                    retry_count += 1

                if total == old_total and total > 0 and old_total > 0:
                    logger.warning(
                        f"    Page still stuck at {total} funds, forcing page reload..."
                    )
                    driver.get(factsheet_url)
                    time.sleep(config.SELENIUM_PAGE_LOAD_WAIT)
                    _wait_for_overlay(driver)
                    show_rows_set = False
                    
                    # Try again after reload
                    dropdown = Select(
                        driver.find_element(By.ID, _ID_FUND_HOUSES)
                    )
                    dropdown.select_by_value(fh_code)
                    time.sleep(1)
                    _click_go_button(driver)
                    _wait_for_overlay(driver, timeout=20)
                    total = _get_total_rows(driver)
                    
                    if total == old_total and total > 0:
                        logger.error(
                            f"    SKIPPING {fh_name} — page won't change even after reload "
                            f"(stuck at {total} funds)"
                        )
                        continue

                # Set Show Rows to 100 on first fund house
                # This triggers a postback that reloads page 1 with 100 rows
                if not show_rows_set:
                    _set_show_rows(driver, "100")
                    show_rows_set = True
                    logger.info("    Show Rows set to 100")
                    # Re-check total after Show Rows change
                    total = _get_total_rows(driver)

                # Scrape all paginated pages
                new_funds, pages = _scrape_fund_house(
                    driver, fh_name, fund_codes_seen
                )
                all_funds.extend(new_funds)
                logger.info(
                    f"    -> {len(new_funds)} new funds in {pages} page(s) "
                    f"(total listed: {total}) | Running total: {len(all_funds)}"
                )

                # Write incremental CSV snapshot so progress is not lost
                if save_csv and all_funds:
                    _write_csv_snapshot(all_funds, config.FUND_CSV_FULL_PATH)

                # If we got way fewer than total, Show Rows might have reset
                if total > 0 and len(new_funds) < total * 0.8 and pages <= 2:
                    logger.info("    (Re-setting Show Rows to 100)")
                    _set_show_rows(driver, "100")

            except Exception as e:
                logger.error(f"    Error for {fh_name}: {str(e)[:120]}")

        logger.info(f"\n{'=' * 70}")
        logger.info(f"Total unique funds scraped: {len(all_funds)}")
        logger.info(f"{'=' * 70}")

        # --- Save CSV ---
        if save_csv and all_funds:
            _write_csv_snapshot(all_funds, config.FUND_CSV_FULL_PATH)
            logger.info(f"Saved fund list to: {config.FUND_CSV_FULL_PATH}")

    finally:
        try:
            driver.quit()
        except (ConnectionRefusedError, KeyboardInterrupt, Exception):
            # Browser may have already crashed or been terminated
            try:
                # Force kill the service if quit fails
                driver.service.stop()
            except Exception:
                pass
        logger.info("Browser closed")

    return all_funds
