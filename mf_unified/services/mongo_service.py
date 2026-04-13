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


def _isin_truncate_filter(isin: str) -> Dict[str, Any]:
    """Build a robust filter to remove stale docs for the same ISIN."""
    return {
        "$or": [
            {"_id": isin},
            {"isin": isin},
            {"fund_identifier.isin": isin},
            {"fund_identifier.isin_growth": isin},
            {"fund_identifier.isin_dividend": isin},
        ]
    }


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
        logger.info(f"MongoDB merged collection -> {MONGO_DB}.{MONGO_MERGED_COLLECTION}")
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
        from collections import OrderedDict

        fund_name = (
            fund_data.get("fund_basic_info", {}).get("fund_name")
            or fund_data.get("fund_basic_info", {}).get("fund_name_short")
            or fund_data.get("name")
            or ""
        )

        doc = OrderedDict()
        doc["_id"] = isin
        doc["isin"] = isin
        doc["name"] = fund_name

        for key, value in fund_data.items():
            if key == "_id":
                continue
            if key not in doc:
                doc[key] = value

        # Per-ISIN refresh: remove stale variants for this ISIN, then insert.
        col.delete_many(_isin_truncate_filter(isin))
        col.insert_one(dict(doc))
        logger.debug(f"MongoDB merged upsert OK (refreshed): {isin}")
        return True
    except Exception as exc:
        logger.error(f"MongoDB merged upsert failed for {isin}: {exc}")
        return False


def push_single_fund_to_mongo(file_path: str) -> Dict[str, Any]:
    """
    Read a single merged JSON file and upsert it into MongoDB.
    Deletes the existing document for that ISIN first (per-ISIN truncate),
    then inserts the new document with _id, isin, name as the first fields.

    Returns a result dict with status info.
    """
    import json
    from collections import OrderedDict

    result = {"file": file_path, "status": "failed", "isin": None}

    try:
        with open(file_path, "r", encoding="utf-8") as fh:
            fund_data = json.load(fh)
    except Exception as exc:
        result["reason"] = f"JSON read error: {exc}"
        logger.error(f"Failed to read {file_path}: {exc}")
        return result

    # Extract ISIN
    isin = (
        fund_data.get("fund_identifier", {}).get("isin")
        or fund_data.get("fund_identifier", {}).get("isin_growth")
        or fund_data.get("fund_identifier", {}).get("isin_dividend")
        or fund_data.get("isin")
        or fund_data.get("_id")
    )
    if not isin:
        result["reason"] = "No ISIN found in document"
        logger.warning(f"Skipping {file_path} — no ISIN found")
        return result

    result["isin"] = isin

    # Extract fund name
    fund_name = (
        fund_data.get("fund_basic_info", {}).get("fund_name")
        or fund_data.get("fund_basic_info", {}).get("fund_name_short")
        or ""
    )

    # Build document with _id, isin, name as the FIRST fields
    doc = OrderedDict()
    doc["_id"] = isin
    doc["isin"] = isin
    doc["name"] = fund_name

    # Add all remaining top-level fields (skip _id since we already set it)
    for key, value in fund_data.items():
        if key == "_id":
            continue
        if key not in doc:
            doc[key] = value

    col = _get_merged_collection()
    if col is None:
        result["reason"] = "MongoDB collection unavailable"
        return result

    try:
        # Delete existing document variants for this ISIN, then insert fresh
        col.delete_many(_isin_truncate_filter(isin))
        col.insert_one(dict(doc))
        result["status"] = "success"
        logger.debug(f"MongoDB push OK: {isin} — {fund_name}")
    except Exception as exc:
        result["reason"] = f"MongoDB error: {exc}"
        logger.error(f"MongoDB push failed for {isin}: {exc}")

    return result


def push_all_merged_to_mongo(merged_dir: str = None, max_workers: int = 4) -> Dict[str, Any]:
    """
    Read all merged JSON files from data/merged/ and push each to MongoDB.
    Each ISIN is deleted-then-inserted individually (no full collection truncate).
    Files are processed in parallel using a thread pool.

    Args:
        merged_dir: Path to merged JSONs directory (defaults to config MERGED_FUNDS_DIR).
        max_workers: Number of parallel threads for processing.

    Returns:
        Summary stats dict.
    """
    from pathlib import Path
    from concurrent.futures import ThreadPoolExecutor, as_completed

    if merged_dir is None:
        from config.settings import MERGED_FUNDS_DIR
        merged_dir = str(MERGED_FUNDS_DIR)

    merged_path = Path(merged_dir)
    if not merged_path.exists():
        logger.error(f"Merged directory not found: {merged_dir}")
        return {"total": 0, "success": 0, "failed": 0, "errors": []}

    json_files = sorted(merged_path.glob("*.json"))
    total = len(json_files)

    if total == 0:
        logger.warning(f"No JSON files found in {merged_dir}")
        return {"total": 0, "success": 0, "failed": 0, "errors": []}

    logger.info(f"Found {total} merged JSON files in {merged_dir}")
    logger.info(f"Pushing to MongoDB with {max_workers} parallel workers...")

    # Ensure MongoDB connection is ready before spawning threads
    col = _get_merged_collection()
    if col is None:
        logger.error("Cannot connect to MongoDB — aborting push")
        return {"total": total, "success": 0, "failed": total, "errors": ["MongoDB connection failed"]}

    stats = {"total": total, "success": 0, "failed": 0, "errors": []}

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_file = {
            executor.submit(push_single_fund_to_mongo, str(jf)): jf.name
            for jf in json_files
        }

        for idx, future in enumerate(as_completed(future_to_file), 1):
            fname = future_to_file[future]
            try:
                result = future.result()
                if result["status"] == "success":
                    stats["success"] += 1
                    logger.info(
                        f"  [{idx}/{total}] OK: {result['isin']} — {fname}"
                    )
                else:
                    stats["failed"] += 1
                    stats["errors"].append({
                        "file": fname,
                        "isin": result.get("isin"),
                        "reason": result.get("reason", "unknown"),
                    })
                    logger.warning(
                        f"  [{idx}/{total}] FAIL: {fname} — {result.get('reason')}"
                    )
            except Exception as exc:
                stats["failed"] += 1
                stats["errors"].append({"file": fname, "reason": str(exc)})
                logger.error(f"  [{idx}/{total}] ERROR: {fname} — {exc}")

    logger.info(
        f"MongoDB push complete — "
        f"Success: {stats['success']}/{total}, Failed: {stats['failed']}"
    )
    return stats


def close():
    """Close MongoDB connection."""
    global _client, _collection, _merged_collection
    if _client:
        _client.close()
        _client = None
        _collection = None
        _merged_collection = None
        logger.info("MongoDB connection closed")
