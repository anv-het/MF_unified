"""
MongoDB service — optional persistence layer.
Only active when SAVE_MONGO=true in .env.
"""

from typing import Dict, Any, List, Optional
from config.settings import SAVE_MONGO, MONGO_URI, MONGO_DB, MONGO_COLLECTION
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
        # Quick ping to verify connection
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
    Upsert a fund document using isin_code as the unique key.
    Returns True on success.
    """
    if not SAVE_MONGO:
        return False

    col = _get_collection()
    if col is None:
        return False

    isin = fund_data.get("isin_code", "")
    if not isin:
        logger.warning("Cannot upsert fund without isin_code")
        return False

    try:
        col.update_one(
            {"isin_code": isin},
            {"$set": fund_data},
            upsert=True,
        )
        logger.debug(f"MongoDB upsert OK: {isin}")
        return True
    except Exception as exc:
        logger.error(f"MongoDB upsert failed for {isin}: {exc}")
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


def close():
    """Close MongoDB connection."""
    global _client, _collection
    if _client:
        _client.close()
        _client = None
        _collection = None
        logger.info("MongoDB connection closed")
