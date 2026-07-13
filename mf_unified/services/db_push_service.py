"""
Combined relational database push service.

The live scraper calls this module once per merged fund. It writes to the
remaining SQL Server primary target and the PostgreSQL target.
"""

from typing import Dict

from utils.logger import get_logger

logger = get_logger("db_push_service")


def ensure_tables():
    """Ensure relational target tables exist where table creation is enabled."""
    results = {}

    try:
        from services.mssql_service import ensure_tables as ensure_mssql_tables

        ensure_mssql_tables()
        results["mssql"] = "ok"
    except Exception as exc:
        results["mssql"] = f"failed: {exc}"
        logger.warning("MSSQL table setup failed: %s", exc)

    try:
        from services.postgres_service import ensure_tables as ensure_postgres_tables

        ensure_postgres_tables()
        results["postgres"] = "ok"
    except Exception as exc:
        results["postgres"] = f"failed: {exc}"
        logger.warning("PostgreSQL table setup failed: %s", exc)

    return results


def push_fund_to_databases(fund: dict) -> Dict[str, dict]:
    """Push a merged fund to MSSQL primary and PostgreSQL."""
    results = {}

    try:
        from services.mssql_service import push_fund_to_sql

        results["mssql"] = push_fund_to_sql(fund)
    except Exception as exc:
        results["mssql"] = {"failed": True, "reason": str(exc)}
        logger.warning("MSSQL push failed: %s", exc)

    try:
        from services.postgres_service import push_fund_to_postgres

        results["postgres"] = push_fund_to_postgres(fund)
    except Exception as exc:
        results["postgres"] = {"failed": True, "reason": str(exc)}
        logger.warning("PostgreSQL push failed: %s", exc)

    return results
