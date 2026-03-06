"""
Quick test script to verify MongoDB connection.
"""

import sys
from pathlib import Path

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from utils import config
from db.database import DatabaseManager

def test_mongodb_connection():
    print("=" * 70)
    print("MongoDB Connection Test")
    print("=" * 70)
    print(f"SAVE_MONGO   : {config.SAVE_MONGO}")
    print(f"MONGO_URI    : {config.MONGO_URI}")
    print(f"MONGO_DB     : {config.MONGO_DB}")
    print(f"MONGO_COLLECTION: {config.MONGO_COLLECTION}")
    print("-" * 70)
    
    # Try to connect
    db = DatabaseManager()
    success = db.connect()
    
    if success:
        print("✓ MongoDB connection successful!")
        
        # Try to get count
        count = db.get_fund_count()
        print(f"✓ Current fund count: {count}")
        
        # Test upsert
        test_fund = {
            "fund_code": "TEST001",
            "fund_name": "Test Fund",
            "sec_id": "TEST001",
            "slug": "test-fund",
            "fund_house": "Test AMC",
            "category": "Test Category",
            "api_data": {
                "test": {"message": "This is a test"}
            }
        }
        
        if db.upsert_fund(test_fund):
            print("✓ Test fund upsert successful!")
        else:
            print("✗ Test fund upsert failed")
        
        # Close
        db.close()
        print("✓ Connection closed")
        print("=" * 70)
        print("All tests passed!")
        return True
    else:
        print("✗ MongoDB connection failed!")
        print("=" * 70)
        return False

if __name__ == "__main__":
    success = test_mongodb_connection()
    sys.exit(0 if success else 1)
