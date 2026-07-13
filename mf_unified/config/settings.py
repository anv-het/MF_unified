"""
Unified MF Scraper — Configuration settings loaded from .env file.
Combines Dhan + Morningstar config with source switching support.
"""

import os
from pathlib import Path
from typing import Dict, List
from dotenv import load_dotenv

# ── Resolve project root (where .env lives) ──
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"

load_dotenv(dotenv_path=ENV_PATH)


def _bool(val: str, default: bool = False) -> bool:
    if val is None:
        return default
    return val.strip().lower() in ("true", "1", "yes")


def _float(val: str, default: float = 0.0) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _int(val: str, default: int = 0) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


# ==========================================================================
# Source Switching
# ==========================================================================
PRIMARY_SOURCE: str = os.getenv("PRIMARY_SOURCE", "dhan").lower()
FALLBACK_ENABLED: bool = _bool(os.getenv("FALLBACK_ENABLED"), True)
FALLBACK_THRESHOLD: int = _int(os.getenv("FALLBACK_THRESHOLD"), 60)

# ==========================================================================
# Dhan API Configuration
# ==========================================================================
DHAN_BASE_URL: str = os.getenv("DHAN_BASE_URL", "https://mf-openweb-search.dhan.co")
DHAN_PAGE_SIZE: int = _int(os.getenv("DHAN_PAGE_SIZE"), 15)
DHAN_ENTITY_ID: str = os.getenv("DHAN_ENTITY_ID", "Openweb")
DHAN_SOURCE: str = os.getenv("DHAN_SOURCE", "W")
DHAN_TOKEN_ID: str = os.getenv("DHAN_TOKEN_ID", "9c5688945773312281d7")


class DhanEndpoints:
    """All Dhan MF API endpoint paths."""
    SEARCH_SCRIPT = f"{DHAN_BASE_URL}/SearchScript"
    NEW_SEARCH_SCRIPT = f"{DHAN_BASE_URL}/NewSearchScript"
    REGULAR_RETURNS = f"{DHAN_BASE_URL}/RegularReturns"
    SECTOR_ALLOCATION = f"{DHAN_BASE_URL}/SectorAllocation"
    CHART = f"{DHAN_BASE_URL}/chart"
    MONTHLY_RETURNS = f"{DHAN_BASE_URL}/monthlyreturns"
    YEARLY_RETURNS = f"{DHAN_BASE_URL}/yearlyreturns"
    AUM_DETAILS = f"{DHAN_BASE_URL}/getAumDetails"
    NFO_DETAILS = f"{DHAN_BASE_URL}/NFODetails"
    ASSET_DATA = f"{DHAN_BASE_URL}/getAssetData"


# ==========================================================================
# Morningstar API Configuration
# ==========================================================================
MS_API_BASE_URL: str = os.getenv("MS_API_BASE_URL", "https://www.us-api.morningstar.com/sal/sal-service")
MS_API_CLIENT_ID: str = os.getenv("MS_API_CLIENT_ID", "RSIN_SAL")
MS_API_BENCHMARK_ID: str = os.getenv("MS_API_BENCHMARK_ID", "mstarorcat")
MS_API_VERSION: str = os.getenv("MS_API_VERSION", "4.81.0")
MS_API_LOCALE: str = os.getenv("MS_API_LOCALE", "en")

# Auth
MS_AUTO_REFRESH_TOKEN: bool = _bool(os.getenv("MS_AUTO_REFRESH_TOKEN"), True)
MS_API_BEARER_TOKEN: str = os.getenv("MS_API_BEARER_TOKEN", "")
MS_API_REALTIME_E: str = os.getenv("MS_API_REALTIME_E", "")
MS_API_SAL_CONTENT_TYPE: str = os.getenv("MS_API_SAL_CONTENT_TYPE", "nNsGdN3REOnPMlKDShOYjlk6VYiEVLSdpfpXAm7o2Tk=")

# Request settings
MS_REQUEST_TIMEOUT: int = _int(os.getenv("MS_REQUEST_TIMEOUT"), 30)
MS_REQUEST_DELAY: float = _float(os.getenv("MS_REQUEST_DELAY"), 20.0)
MS_MAX_RETRIES: int = _int(os.getenv("MS_MAX_RETRIES"), 3)
MS_RETRY_DELAY: int = _int(os.getenv("MS_RETRY_DELAY"), 5)
MS_BATCH_SIZE: int = _int(os.getenv("MS_BATCH_SIZE"), 100)
MS_BATCH_DELAY: int = _int(os.getenv("MS_BATCH_DELAY"), 600)

# Selenium
MS_SELENIUM_HEADLESS: bool = _bool(os.getenv("MS_SELENIUM_HEADLESS"), True)
MS_SELENIUM_PAGE_LOAD_WAIT: int = _int(os.getenv("MS_SELENIUM_PAGE_LOAD_WAIT"), 5)
MS_SELENIUM_FUND_HOUSE_WAIT: int = _int(os.getenv("MS_SELENIUM_FUND_HOUSE_WAIT"), 3)

# CSV
MS_FUND_CSV_PATH: str = os.getenv("MS_FUND_CSV_PATH", "data/morningstar_all_funds_selenium.csv")
MS_FUND_CSV_FULL_PATH: Path = PROJECT_ROOT / MS_FUND_CSV_PATH

# API Switches
MS_API_SWITCHES: Dict[str, bool] = {
    "fund_quote":           _bool(os.getenv("MS_API_FUND_QUOTE"), True),
    "morningstar_take":     _bool(os.getenv("MS_API_MORNINGSTAR_TAKE"), True),
    "performance_graph":    _bool(os.getenv("MS_API_PERFORMANCE_GRAPH"), True),
    "performance_table":    _bool(os.getenv("MS_API_PERFORMANCE_TABLE"), True),
    "asset_allocation":     _bool(os.getenv("MS_API_ASSET_ALLOCATION"), True),
    "people":               _bool(os.getenv("MS_API_PEOPLE"), True),
    "portfolio_holdings":   _bool(os.getenv("MS_API_PORTFOLIO_HOLDINGS"), True),
    "ownership_zone":       _bool(os.getenv("MS_API_OWNERSHIP_ZONE"), True),
    "factor_profile":       _bool(os.getenv("MS_API_FACTOR_PROFILE"), True),
    "stock_style":          _bool(os.getenv("MS_API_STOCK_STYLE"), True),
    "market_cap":           _bool(os.getenv("MS_API_MARKET_CAP"), True),
    "sector":               _bool(os.getenv("MS_API_SECTOR"), True),
    "financial_metrics":    _bool(os.getenv("MS_API_FINANCIAL_METRICS"), True),
    "risk_return_summary":  _bool(os.getenv("MS_API_RISK_RETURN_SUMMARY"), True),
    "risk_volatility":      _bool(os.getenv("MS_API_RISK_VOLATILITY"), True),
    "market_volatility":    _bool(os.getenv("MS_API_MARKET_VOLATILITY"), True),
}
MS_MARKET_VOLATILITY_YEARS: List[int] = [
    int(y.strip()) for y in os.getenv("MS_MARKET_VOLATILITY_YEARS", "3,5,10").split(",") if y.strip()
]


def ms_get_enabled_apis() -> List[str]:
    return [name for name, enabled in MS_API_SWITCHES.items() if enabled]


# ==========================================================================
# Common Settings
# ==========================================================================
MIN_DELAY: float = _float(os.getenv("MIN_DELAY"), 2)
MAX_DELAY: float = _float(os.getenv("MAX_DELAY"), 6)
START_INDEX: int = _int(os.getenv("START_INDEX"), 0)
END_INDEX: int = _int(os.getenv("END_INDEX"), 2000)

# Save switches
SAVE_JSON: bool = _bool(os.getenv("SAVE_JSON"), True)
SAVE_MONGO: bool = _bool(os.getenv("SAVE_MONGO"), False)

# Health API
HEALTH_API_ENABLED: bool = _bool(os.getenv("HEALTH_API_ENABLED"), True)
HEALTH_API_HOST: str = os.getenv("HEALTH_API_HOST", "127.0.0.1")
HEALTH_API_PORT: int = _int(os.getenv("HEALTH_API_PORT"), 8282)
HEALTH_STATE_FILE: Path = PROJECT_ROOT / os.getenv("HEALTH_STATE_FILE", ".health/state.json")

# MongoDB
MONGO_URI: str = os.getenv("MONGO_URI", "mongodb://sa:963852@192.168.102.120/")
MONGO_DB: str = (
    os.getenv("MONGO_DB")
    or os.getenv("DATABASE")
    or os.getenv("database")
    or "WEB_SCRAPING"
)
MONGO_COLLECTION: str = (
    os.getenv("MONGO_COLLECTION")
    or os.getenv("COLLECTION_NAME")
    or os.getenv("collection_name")
    or "MF_DATA"
)

# Directories
OUTPUT_DIR: str = os.getenv("OUTPUT_DIR", "data")
DATA_DIR: Path = PROJECT_ROOT / OUTPUT_DIR
FUNDS_DIR: Path = DATA_DIR / "funds"
MERGED_FUNDS_DIR: Path = DATA_DIR / "merged"
LOGS_DIR: Path = PROJECT_ROOT / "logs"
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
MONGO_MERGED_COLLECTION: str = (
    os.getenv("MONGO_MERGED_COLLECTION")
    or os.getenv("COLLECTION_NAME")
    or os.getenv("collection_name")
    or "MF_DATA"
)

# PostgreSQL target for the merged fund relational tables.
POSTGRES_ENABLED: bool = _bool(os.getenv("POSTGRES_ENABLED"), True)
POSTGRES_CREATE_TABLES: bool = _bool(os.getenv("POSTGRES_CREATE_TABLES"), True)
POSTGRES_HOST: str = os.getenv("POSTGRES_HOST") or os.getenv("DB_HOST", "192.168.119.186")
POSTGRES_PORT: int = _int(os.getenv("POSTGRES_PORT"), 5432)
POSTGRES_DB: str = os.getenv("POSTGRES_DB") or os.getenv("DB_NAME", "MUTUAL_FUND")
POSTGRES_USER: str = (
    os.getenv("POSTGRES_USER")
    or os.getenv("POSTGRES_USERNAME")
    or os.getenv("DB_USERNAME")
    or "postgres"
)
POSTGRES_PASSWORD: str = os.getenv("POSTGRES_PASSWORD") or os.getenv("DB_PASSWORD", "")

# MS-only funds directory (pre-scraped Morningstar-only JSONs)
MS_ONLY_FUNDS_DIR: Path = PROJECT_ROOT / os.getenv("MS_ONLY_FUNDS_DIR", "../morning star/output/funds")

# Ensure dirs exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
FUNDS_DIR.mkdir(parents=True, exist_ok=True)
MERGED_FUNDS_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)
HEALTH_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)


def print_config_summary():
    """Print a human-readable config summary."""
    print("=" * 70)
    print("  MF UNIFIED — Configuration Summary")
    print("=" * 70)
    print(f"  Primary Source    : {PRIMARY_SOURCE.upper()}")
    print(f"  Fallback Enabled  : {FALLBACK_ENABLED}")
    print(f"  Fallback Threshold: {FALLBACK_THRESHOLD}%")
    print(f"  SAVE_JSON         : {SAVE_JSON}")
    print(f"  SAVE_MONGO        : {SAVE_MONGO}")
    if SAVE_MONGO:
        print(f"  Mongo URI         : {MONGO_URI}")
        print(f"  Mongo DB          : {MONGO_DB}")
        print(f"  Mongo Collection  : {MONGO_COLLECTION}")
        print(f"  Mongo Merged Col  : {MONGO_MERGED_COLLECTION}")
    print(f"  PostgreSQL       : {'ON' if POSTGRES_ENABLED else 'OFF'}")
    if POSTGRES_ENABLED:
        print(f"  PostgreSQL DB    : {POSTGRES_DB}@{POSTGRES_HOST}:{POSTGRES_PORT}")
    print(f"  Dhan Base URL     : {DHAN_BASE_URL}")
    print(f"  MS Base URL       : {MS_API_BASE_URL}")
    ms_enabled = ms_get_enabled_apis()
    print(f"  MS APIs Enabled   : {len(ms_enabled)}/{len(MS_API_SWITCHES)}")
    print(f"  Output Dir        : {DATA_DIR}")
    print("=" * 70)

