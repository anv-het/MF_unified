"""
Database utility - stores fund data in SQLite/PostgreSQL/MySQL/MongoDB.

This module is only activated when DB_ENABLED=true or SAVE_MONGO=true in .env.
It creates tables on first run and upserts fund data.
"""

import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from utils import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# SQLite Schema
# ---------------------------------------------------------------------------

_SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS funds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fund_code TEXT UNIQUE NOT NULL,
    sec_id TEXT NOT NULL,
    fund_name TEXT,
    slug TEXT,
    fund_house TEXT,
    url TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS fund_api_data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fund_code TEXT NOT NULL,
    api_name TEXT NOT NULL,
    data_json TEXT,
    fetched_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (fund_code) REFERENCES funds(fund_code),
    UNIQUE(fund_code, api_name)
);

CREATE INDEX IF NOT EXISTS idx_fund_api_data_code ON fund_api_data(fund_code);
CREATE INDEX IF NOT EXISTS idx_fund_api_data_api ON fund_api_data(api_name);
"""


class DatabaseManager:
    """Manages database connections and fund data storage."""

    def __init__(self):
        self.conn = None
        self.db_type = config.DB_TYPE
        # MongoDB specific
        self.mongo_client = None
        self.mongo_db = None
        self.mongo_collection = None

    def connect(self) -> bool:
        """Establish database connection. Returns True on success."""
        # Check for MongoDB first
        if config.SAVE_MONGO:
            return self._connect_mongodb()
        
        if not config.DB_ENABLED:
            logger.info("Database is disabled (DB_ENABLED=false and SAVE_MONGO=false)")
            return False

        try:
            if self.db_type == "sqlite":
                return self._connect_sqlite()
            elif self.db_type == "postgresql":
                return self._connect_postgresql()
            elif self.db_type == "mysql":
                return self._connect_mysql()
            elif self.db_type == "mongodb":
                return self._connect_mongodb()
            else:
                logger.error(f"Unsupported DB_TYPE: {self.db_type}")
                return False
        except Exception as e:
            logger.error(f"Database connection failed: {e}")
            return False

    def _connect_sqlite(self) -> bool:
        """Connect to SQLite database."""
        db_path = config.DB_SQLITE_FULL_PATH
        db_path.parent.mkdir(parents=True, exist_ok=True)

        self.conn = sqlite3.connect(str(db_path))
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")

        # Create tables
        self.conn.executescript(_SQLITE_SCHEMA)
        self.conn.commit()

        logger.info(f"Connected to SQLite: {db_path}")
        return True

    def _connect_postgresql(self) -> bool:
        """Connect to PostgreSQL database."""
        try:
            import psycopg2
        except ImportError:
            logger.error("psycopg2 not installed. Run: pip install psycopg2-binary")
            return False

        self.conn = psycopg2.connect(
            host=config.DB_HOST,
            port=config.DB_PORT,
            dbname=config.DB_NAME,
            user=config.DB_USER,
            password=config.DB_PASSWORD,
        )
        logger.info(f"Connected to PostgreSQL: {config.DB_HOST}:{config.DB_PORT}/{config.DB_NAME}")
        # NOTE: PostgreSQL table creation would use different SQL syntax
        # For now, SQLite is the primary supported backend
        return True

    def _connect_mysql(self) -> bool:
        """Connect to MySQL database."""
        try:
            import mysql.connector
        except ImportError:
            logger.error("mysql-connector not installed. Run: pip install mysql-connector-python")
            return False

        self.conn = mysql.connector.connect(
            host=config.DB_HOST,
            port=config.DB_PORT,
            database=config.DB_NAME,
            user=config.DB_USER,
            password=config.DB_PASSWORD,
        )
        logger.info(f"Connected to MySQL: {config.DB_HOST}:{config.DB_PORT}/{config.DB_NAME}")
        return True

    def _connect_mongodb(self) -> bool:
        """Connect to MongoDB database."""
        try:
            from pymongo import MongoClient
        except ImportError:
            logger.error("pymongo not installed. Run: pip install pymongo")
            return False

        try:
            self.mongo_client = MongoClient(config.MONGO_URI)
            self.mongo_db = self.mongo_client[config.MONGO_DB]
            self.mongo_collection = self.mongo_db[config.MONGO_COLLECTION]
            
            # Test connection
            self.mongo_client.server_info()
            
            logger.info(f"Connected to MongoDB: {config.MONGO_DB}.{config.MONGO_COLLECTION}")
            return True
        except Exception as e:
            logger.error(f"MongoDB connection failed: {e}")
            return False

    def close(self):
        """Close the database connection."""
        if self.conn:
            self.conn.close()
            self.conn = None
            logger.info("Database connection closed")
        if self.mongo_client:
            self.mongo_client.close()
            self.mongo_client = None
            logger.info("MongoDB connection closed")

    def upsert_fund(self, fund_data: dict) -> bool:
        """
        Insert or update a fund and its API data.

        Args:
            fund_data: Complete fund dict from api.caller.fetch_fund_data

        Returns:
            True on success.
        """
        # MongoDB
        if self.mongo_collection is not None:
            return self._upsert_mongodb(fund_data)
        
        # Other databases
        if not self.conn:
            logger.warning("No database connection — skipping upsert")
            return False

        try:
            fund_code = fund_data.get("fund_code", "")
            sec_id = fund_data.get("sec_id", "")
            now = datetime.utcnow().isoformat()

            if self.db_type == "sqlite":
                return self._upsert_sqlite(fund_data, fund_code, sec_id, now)
            else:
                logger.warning(f"Upsert not fully implemented for {self.db_type}")
                return False

        except Exception as e:
            logger.error(f"DB upsert error for {fund_data.get('fund_code')}: {e}")
            return False

    def _upsert_sqlite(self, fund_data: dict, fund_code: str, sec_id: str, now: str) -> bool:
        """SQLite-specific upsert."""
        cursor = self.conn.cursor()

        # Upsert fund record
        cursor.execute("""
            INSERT INTO funds (fund_code, sec_id, fund_name, slug, fund_house, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(fund_code) DO UPDATE SET
                sec_id = excluded.sec_id,
                fund_name = excluded.fund_name,
                slug = excluded.slug,
                fund_house = excluded.fund_house,
                updated_at = excluded.updated_at
        """, (
            fund_code,
            sec_id,
            fund_data.get("fund_name", ""),
            fund_data.get("slug", ""),
            fund_data.get("fund_house", ""),
            now,
        ))

        # Upsert API data
        api_data = fund_data.get("api_data", {})
        for api_name, data in api_data.items():
            data_json = json.dumps(data, ensure_ascii=False)
            cursor.execute("""
                INSERT INTO fund_api_data (fund_code, api_name, data_json, fetched_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(fund_code, api_name) DO UPDATE SET
                    data_json = excluded.data_json,
                    fetched_at = excluded.fetched_at
            """, (fund_code, api_name, data_json, now))

        self.conn.commit()
        logger.debug(f"DB upserted: {fund_code} ({len(api_data)} APIs)")
        return True

    def _upsert_mongodb(self, fund_data: dict) -> bool:
        """MongoDB-specific upsert."""
        try:
            fund_code = fund_data.get("fund_code", "")
            
            # Add timestamp
            fund_data["updated_at"] = datetime.utcnow().isoformat()
            
            # Upsert using fund_code as unique identifier
            result = self.mongo_collection.update_one(
                {"fund_code": fund_code},
                {"$set": fund_data},
                upsert=True
            )
            
            action = "updated" if result.matched_count > 0 else "inserted"
            logger.debug(f"MongoDB {action}: {fund_code}")
            return True
            
        except Exception as e:
            logger.error(f"MongoDB upsert error for {fund_data.get('fund_code')}: {e}")
            return False

    def get_fund_count(self) -> int:
        """Get the number of funds in the database."""
        # MongoDB
        if self.mongo_collection is not None:
            return self.mongo_collection.count_documents({})
        
        # Other databases
        if not self.conn:
            return 0
        cursor = self.conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM funds")
        return cursor.fetchone()[0]

    def get_fund(self, fund_code: str) -> Optional[dict]:
        """Retrieve a fund and its API data from the database."""
        # MongoDB
        if self.mongo_collection is not None:
            return self.mongo_collection.find_one({"fund_code": fund_code})
        
        # Other databases
        if not self.conn:
            return None

        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM funds WHERE fund_code = ?", (fund_code,))
        fund_row = cursor.fetchone()
        if not fund_row:
            return None

        cursor.execute(
            "SELECT api_name, data_json FROM fund_api_data WHERE fund_code = ?",
            (fund_code,),
        )
        api_rows = cursor.fetchall()

        return {
            "fund_code": fund_row[1],
            "sec_id": fund_row[2],
            "fund_name": fund_row[3],
            "slug": fund_row[4],
            "fund_house": fund_row[5],
            "api_data": {
                row[0]: json.loads(row[1]) for row in api_rows
            },
        }
