"""
Configuration settings loaded from .env file.
Centralizes all environment-based configuration for the scraper.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# ── Resolve project root (where .env lives) ──
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"

load_dotenv(dotenv_path=ENV_PATH)


def _bool(val: str) -> bool:
    """Convert string to bool."""
    return val.strip().lower() in ("true", "1", "yes")


# ── API ──
BASE_URL: str = os.getenv("BASE_URL", "https://mf-openweb-search.dhan.co")

# ── Pagination ──
PAGE_SIZE: int = int(os.getenv("PAGE_SIZE", "15"))

# ── Delay (seconds) ──
MIN_DELAY: float = float(os.getenv("MIN_DELAY", "2"))
MAX_DELAY: float = float(os.getenv("MAX_DELAY", "6"))

# ── Execution range ──
START_INDEX: int = int(os.getenv("START_INDEX", "0"))
END_INDEX: int = int(os.getenv("END_INDEX", "100"))

# ── Save switches ──
SAVE_JSON: bool = _bool(os.getenv("SAVE_JSON", "true"))
SAVE_MONGO: bool = _bool(os.getenv("SAVE_MONGO", "false"))

# ── MongoDB ──
MONGO_URI: str = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB: str = os.getenv("MONGO_DB", "mf_database")
MONGO_COLLECTION: str = os.getenv("MONGO_COLLECTION", "funds")

# ── Logging ──
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

# ── Session / Token ──
ENTITY_ID: str = os.getenv("ENTITY_ID", "Openweb")
SOURCE: str = os.getenv("SOURCE", "W")
TOKEN_ID: str = os.getenv("TOKEN_ID", "9c5688945773312281d7")

# ── Directories ──
DATA_DIR: Path = PROJECT_ROOT / "data"
LOGS_DIR: Path = PROJECT_ROOT / "logs"

# Ensure dirs exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)


# ── API Endpoints ──
class Endpoints:
    """All Dhan MF API endpoint paths."""
    SEARCH_SCRIPT = f"{BASE_URL}/SearchScript"
    NEW_SEARCH_SCRIPT = f"{BASE_URL}/NewSearchScript"
    REGULAR_RETURNS = f"{BASE_URL}/RegularReturns"
    SECTOR_ALLOCATION = f"{BASE_URL}/SectorAllocation"
    CHART = f"{BASE_URL}/chart"
    MONTHLY_RETURNS = f"{BASE_URL}/monthlyreturns"
    YEARLY_RETURNS = f"{BASE_URL}/yearlyreturns"
    AUM_DETAILS = f"{BASE_URL}/getAumDetails"
    NFO_DETAILS = f"{BASE_URL}/NFODetails"
    ASSET_DATA = f"{BASE_URL}/getAssetData"
