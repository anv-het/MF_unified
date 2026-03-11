"""
MongoDB service — optional persistence layer.
Only active when SAVE_MONGO=true in .env.
"""

from typing import Dict, Any, List, Optional
from config.settings import SAVE_MONGO, MONGO_URI, MONGO_DB, MONGO_COLLECTION, MONGO_MERGED_COLLECTION
from utils.logger import get_logger

logger = get_logger("mongo_service")

# Lazy import — pymongo may not be installed if user doesn't need Mongo
_client = None
_collection = None


def _get_collection():
    """Lazy-connect to MongoDB and return the target collection."""
    global _client, _collection

    if _collection is not None:
        return _collection

    if not SAVE_MONGO:
        return None

    try:
        from pymongo import MongoClient
        _client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        _client.admin.command("ping")
        db = _client[MONGO_DB]
        _collection = db[MONGO_COLLECTION]
        logger.info(f"MongoDB connected → {MONGO_DB}.{MONGO_COLLECTION}")
        return _collection
    except Exception as exc:
        logger.error(f"MongoDB connection failed: {exc}")
        return None


def upsert_fund(fund_data: Dict[str, Any]) -> bool:
    """
    Upsert a fund document. Uses isin_code (Dhan) or fund_code (Morningstar) as key.
    """
    if not SAVE_MONGO:
        return False

    col = _get_collection()
    if col is None:
        return False

    # Determine unique key based on source
    source = fund_data.get("source", "")
    if source == "dhan":
        unique_key = "isin_code"
        unique_val = fund_data.get("isin_code", "")
    elif source == "morningstar":
        unique_key = "fund_code"
        unique_val = fund_data.get("fund_code", "") or fund_data.get("sec_id", "")
    else:
        # Fallback: try isin_code first, then fund_code
        unique_val = fund_data.get("isin_code", "") or fund_data.get("fund_code", "")
        unique_key = "isin_code" if fund_data.get("isin_code") else "fund_code"

    if not unique_val:
        logger.warning("Cannot upsert fund without a unique identifier")
        return False

    try:
        col.update_one(
            {unique_key: unique_val},
            {"$set": fund_data},
            upsert=True,
        )
        logger.debug(f"MongoDB upsert OK: {unique_key}={unique_val}")
        return True
    except Exception as exc:
        logger.error(f"MongoDB upsert failed for {unique_val}: {exc}")
        return False


def bulk_upsert_funds(funds: List[Dict[str, Any]]) -> int:
    """Upsert many fund documents. Returns count of successful upserts."""
    if not SAVE_MONGO:
        return 0

    success = 0
    for fund in funds:
        if upsert_fund(fund):
            success += 1
    logger.info(f"MongoDB bulk upsert: {success}/{len(funds)} succeeded")
    return success


# ─── Merged collection ─────────────────────────────────────
_merged_collection = None


def _get_merged_collection():
    """Lazy-connect and return the merged-funds collection."""
    global _client, _merged_collection

    if _merged_collection is not None:
        return _merged_collection

    if not SAVE_MONGO:
        return None

    try:
        if _client is None:
            from pymongo import MongoClient
            _client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
            _client.admin.command("ping")

        db = _client[MONGO_DB]
        _merged_collection = db[MONGO_MERGED_COLLECTION]
        logger.info(f"MongoDB merged collection → {MONGO_DB}.{MONGO_MERGED_COLLECTION}")
        return _merged_collection
    except Exception as exc:
        logger.error(f"MongoDB merged-collection connect failed: {exc}")
        return None


def upsert_merged_fund(fund_data: Dict[str, Any]) -> bool:
    """
    Upsert a merged unified fund document.
    Uses ISIN as the primary key (_id).
    """
    if not SAVE_MONGO:
        return False

    col = _get_merged_collection()
    if col is None:
        return False

    isin = (
        fund_data.get("fund_identifier", {}).get("isin")
        or fund_data.get("fund_identifier", {}).get("isin_growth")
        or fund_data.get("fund_identifier", {}).get("isin_dividend")
    )
    if not isin:
        logger.warning("Cannot upsert merged fund — no ISIN found")
        return False

    try:
        doc = {**fund_data, "_id": isin}
        col.replace_one({"_id": isin}, doc, upsert=True)
        logger.debug(f"MongoDB merged upsert OK: {isin}")
        return True
    except Exception as exc:
        logger.error(f"MongoDB merged upsert failed for {isin}: {exc}")
        return False


def close():
    """Close MongoDB connection."""
    global _client, _collection, _merged_collection
    if _client:
        _client.close()
        _client = None
        _collection = None
        _merged_collection = None
        logger.info("MongoDB connection closed")
