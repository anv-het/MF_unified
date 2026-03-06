"""
Configuration loader - reads .env file and provides typed config access.
"""

import os
from pathlib import Path
from typing import Optional, Dict, List
from dotenv import load_dotenv


# Load .env from project root
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")


def _bool(val: Optional[str], default: bool = False) -> bool:
    if val is None:
        return default
    return val.strip().lower() in ("true", "1", "yes")


def _float(val: Optional[str], default: float = 0.0) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _int(val: Optional[str], default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# API Base
# ---------------------------------------------------------------------------
API_BASE_URL: str = os.getenv("API_BASE_URL", "https://www.us-api.morningstar.com/sal/sal-service")
API_CLIENT_ID: str = os.getenv("API_CLIENT_ID", "RSIN_SAL")
API_BENCHMARK_ID: str = os.getenv("API_BENCHMARK_ID", "mstarorcat")
API_VERSION: str = os.getenv("API_VERSION", "4.81.0")
API_LOCALE: str = os.getenv("API_LOCALE", "en")

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
AUTO_REFRESH_TOKEN: bool = _bool(os.getenv("AUTO_REFRESH_TOKEN"), True)
API_BEARER_TOKEN: str = os.getenv("API_BEARER_TOKEN", "")
API_REALTIME_E: str = os.getenv("API_REALTIME_E", "")
API_SAL_CONTENT_TYPE: str = os.getenv("API_SAL_CONTENT_TYPE", "nNsGdN3REOnPMlKDShOYjlk6VYiEVLSdpfpXAm7o2Tk=")

# ---------------------------------------------------------------------------
# Request behaviour
# ---------------------------------------------------------------------------
REQUEST_TIMEOUT: int = _int(os.getenv("REQUEST_TIMEOUT"), 30)
REQUEST_DELAY: float = _float(os.getenv("REQUEST_DELAY"), 1.0)
MAX_RETRIES: int = _int(os.getenv("MAX_RETRIES"), 3)
RETRY_DELAY: int = _int(os.getenv("RETRY_DELAY"), 5)

# Batch processing - take long break after N funds
BATCH_SIZE: int = _int(os.getenv("BATCH_SIZE"), 100)
BATCH_DELAY: int = _int(os.getenv("BATCH_DELAY"), 600)  # seconds (10 min default)

# ---------------------------------------------------------------------------
# Selenium
# ---------------------------------------------------------------------------
SELENIUM_HEADLESS: bool = _bool(os.getenv("SELENIUM_HEADLESS"), True)
SELENIUM_PAGE_LOAD_WAIT: int = _int(os.getenv("SELENIUM_PAGE_LOAD_WAIT"), 5)
SELENIUM_FUND_HOUSE_WAIT: int = _int(os.getenv("SELENIUM_FUND_HOUSE_WAIT"), 3)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
FUND_CSV_PATH: str = os.getenv("FUND_CSV_PATH", "morningstar_all_funds_selenium.csv")
OUTPUT_DIR: str = os.getenv("OUTPUT_DIR", "output")

# Resolve relative paths against project root
FUND_CSV_FULL_PATH: Path = _PROJECT_ROOT / FUND_CSV_PATH
OUTPUT_FULL_PATH: Path = _PROJECT_ROOT / OUTPUT_DIR

# ---------------------------------------------------------------------------
# API Switches  (True = call that API, False = skip)
# ---------------------------------------------------------------------------
API_SWITCHES: Dict[str, bool] = {
    "fund_quote":           _bool(os.getenv("API_FUND_QUOTE"), True),
    "morningstar_take":     _bool(os.getenv("API_MORNINGSTAR_TAKE"), True),
    "performance_graph":    _bool(os.getenv("API_PERFORMANCE_GRAPH"), True),
    "performance_table":    _bool(os.getenv("API_PERFORMANCE_TABLE"), True),
    "asset_allocation":     _bool(os.getenv("API_ASSET_ALLOCATION"), True),
    "people":               _bool(os.getenv("API_PEOPLE"), True),
    "portfolio_holdings":   _bool(os.getenv("API_PORTFOLIO_HOLDINGS"), True),
    "ownership_zone":       _bool(os.getenv("API_OWNERSHIP_ZONE"), True),
    "factor_profile":       _bool(os.getenv("API_FACTOR_PROFILE"), True),
    "stock_style":          _bool(os.getenv("API_STOCK_STYLE"), True),
    "market_cap":           _bool(os.getenv("API_MARKET_CAP"), True),
    "sector":               _bool(os.getenv("API_SECTOR"), True),
    "financial_metrics":    _bool(os.getenv("API_FINANCIAL_METRICS"), True),
    "risk_return_summary":  _bool(os.getenv("API_RISK_RETURN_SUMMARY"), True),
    "risk_volatility":      _bool(os.getenv("API_RISK_VOLATILITY"), True),
    "market_volatility":    _bool(os.getenv("API_MARKET_VOLATILITY"), True),
}

# Market volatility years (for API #16)
MARKET_VOLATILITY_YEARS: List[int] = [
    int(y.strip()) for y in os.getenv("MARKET_VOLATILITY_YEARS", "3,5,10").split(",") if y.strip()
]

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
DB_ENABLED: bool = _bool(os.getenv("DB_ENABLED"), False)
DB_TYPE: str = os.getenv("DB_TYPE", "sqlite").lower()
DB_SQLITE_PATH: str = os.getenv("DB_SQLITE_PATH", "output/morningstar_funds.db")
DB_HOST: str = os.getenv("DB_HOST", "localhost")
DB_PORT: int = _int(os.getenv("DB_PORT"), 5432)
DB_NAME: str = os.getenv("DB_NAME", "morningstar")
DB_USER: str = os.getenv("DB_USER", "")
DB_PASSWORD: str = os.getenv("DB_PASSWORD", "")

DB_SQLITE_FULL_PATH: Path = _PROJECT_ROOT / DB_SQLITE_PATH

# ---------------------------------------------------------------------------
# MongoDB
# ---------------------------------------------------------------------------
SAVE_MONGO: bool = _bool(os.getenv("SAVE_MONGO"), False)
MONGO_URI: str = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB: str = os.getenv("MONGO_DB", "mf_database")
MONGO_COLLECTION: str = os.getenv("MONGO_COLLECTION", "morningstar_funds")

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
LOG_FILE: str = os.getenv("LOG_FILE", "output/morningstar_parser.log")
LOG_FILE_FULL_PATH: Path = _PROJECT_ROOT / LOG_FILE


def is_api_enabled(api_name: str) -> bool:
    """Check if a given API is enabled in the switches."""
    return API_SWITCHES.get(api_name, False)


def get_enabled_apis() -> List[str]:
    """Return list of enabled API names."""
    return [name for name, enabled in API_SWITCHES.items() if enabled]


def print_config_summary() -> None:
    """Print a human-readable config summary."""
    enabled = get_enabled_apis()
    disabled = [n for n, e in API_SWITCHES.items() if not e]
    print(f"  Base URL     : {API_BASE_URL}")
    print(f"  Client ID    : {API_CLIENT_ID}")
    print(f"  Auth Mode    : {'AUTO-REFRESH' if AUTO_REFRESH_TOKEN else 'Manual'}")
    if not AUTO_REFRESH_TOKEN:
        print(f"  Token Set    : {'Yes' if API_BEARER_TOKEN else 'NO — set API_BEARER_TOKEN in .env'}")
    print(f"  APIs Enabled : {len(enabled)}/{len(API_SWITCHES)}")
    if disabled:
        print(f"  APIs Disabled: {', '.join(disabled)}")
    print(f"  DB Enabled   : {DB_ENABLED} ({DB_TYPE})")
    print(f"  MongoDB      : {'ENABLED' if SAVE_MONGO else 'DISABLED'}")
    if SAVE_MONGO:
        print(f"  Mongo URI    : {MONGO_URI}")
        print(f"  Mongo DB     : {MONGO_DB}")
        print(f"  Mongo Coll   : {MONGO_COLLECTION}")
    print(f"  Output Dir   : {OUTPUT_FULL_PATH}")
