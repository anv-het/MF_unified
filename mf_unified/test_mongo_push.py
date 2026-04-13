#!/usr/bin/env python
"""
Test script to verify MongoDB push functionality.
Run this before using --push-mongo in production.
"""

import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import MONGO_URI, MONGO_DB, MONGO_MERGED_COLLECTION, SAVE_MONGO
from utils.logger import get_logger

logger = get_logger("mongo_test")


def test_connection():
    """Test MongoDB connection."""
    logger.info("=" * 60)
    logger.info("Testing MongoDB Connection")
    logger.info("=" * 60)

    if not SAVE_MONGO:
        logger.warning("SAVE_MONGO is False in .env - MongoDB is disabled")
        return False

    try:
        from pymongo import MongoClient
        logger.info(f"Connecting to: {MONGO_URI}")
        logger.info(f"Database: {MONGO_DB}")
        logger.info(f"Collection: {MONGO_MERGED_COLLECTION}")

        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")

        logger.info("[OK] MongoDB connection successful!")

        # Get collection stats
        db = client[MONGO_DB]
        col = db[MONGO_MERGED_COLLECTION]
        count = col.count_documents({})

        logger.info(f"[OK] Current documents in collection: {count}")

        if count > 0:
            # Show first document structure
            sample = col.find_one()
            logger.info(f"[OK] Sample document keys: {list(sample.keys())[:5]}...")

        client.close()
        return True

    except Exception as exc:
        logger.error(f"[FAIL] MongoDB connection failed: {exc}")
        return False


def test_json_files():
    """Test if merged JSON files exist."""
    logger.info("=" * 60)
    logger.info("Checking Merged JSON Files")
    logger.info("=" * 60)

    merged_dir = PROJECT_ROOT / "data" / "merged"

    if not merged_dir.exists():
        logger.warning(f"[FAIL] Merged directory not found: {merged_dir}")
        return False

    json_files = list(merged_dir.glob("*.json"))
    logger.info(f"[OK] Found {len(json_files)} JSON files in data/merged/")

    if len(json_files) > 0:
        logger.info(f"  First 3 files:")
        for jf in json_files[:3]:
            logger.info(f"    - {jf.name}")
        return True
    else:
        logger.warning("  No JSON files found - run 'python main.py --merged' first")
        return False


def test_push_single():
    """Test pushing a single file."""
    logger.info("=" * 60)
    logger.info("Testing Single File Push")
    logger.info("=" * 60)

    merged_dir = PROJECT_ROOT / "data" / "merged"
    json_files = list(merged_dir.glob("*.json"))

    if not json_files:
        logger.warning("[FAIL] No JSON files found to test")
        return False

    test_file = json_files[0]
    logger.info(f"Testing with: {test_file.name}")

    try:
        from services.mongo_service import push_single_fund_to_mongo

        result = push_single_fund_to_mongo(str(test_file))

        if result["status"] == "success":
            logger.info(f"[OK] Push successful!")
            logger.info(f"  ISIN: {result.get('isin')}")
            return True
        else:
            logger.error(f"[FAIL] Push failed: {result.get('reason')}")
            return False

    except Exception as exc:
        logger.error(f"[FAIL] Error during push: {exc}")
        return False


def main():
    """Run all tests."""
    logger.info("\n")
    logger.info("=" * 60)
    logger.info(" MongoDB Push Feature - Test Suite".center(60))
    logger.info("=" * 60)
    logger.info("\n")

    results = {
        "Connection": test_connection(),
        "JSON Files": test_json_files(),
        "Single File Push": test_push_single(),
    }

    logger.info("\n")
    logger.info("=" * 60)
    logger.info("Test Results Summary")
    logger.info("=" * 60)

    for test_name, result in results.items():
        status = "PASS" if result else "FAIL"
        logger.info(f"  {test_name:.<40} {status}")

    if all(results.values()):
        logger.info("\n[OK] All tests passed! Ready to run: python main.py --push-mongo")
    else:
        logger.warning("\n[FAIL] Some tests failed. Fix issues before running --push-mongo")

    logger.info("=" * 60 + "\n")


if __name__ == "__main__":
    main()
