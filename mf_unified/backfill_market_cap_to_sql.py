"""
Backfill analytics columns in tbl_mf_scheme_analytics_v2 from MongoDB.

Source fields (Mongo):
    asset_allocation.global.equity.net
    asset_allocation.global.cash.net
    asset_allocation.globalAllocationMap.assetAllocEquity.netAllocation
    asset_allocation.globalAllocationMap.assetAllocCash.netAllocation
  market_cap_analysis.fund.giant
  market_cap_analysis.fund.large
  market_cap_analysis.fund.medium
  market_cap_analysis.fund.small
  market_cap_analysis.fund.micro

Target fields (SQL Server table tbl_mf_scheme_analytics_v2):
    equity, cash,
  giant, large, medium, small, micro

Matching key:
  Mongo ISIN  <->  SQL isin_map

Usage examples:
  python backfill_market_cap_to_sql.py
  python backfill_market_cap_to_sql.py --insert-missing
  python backfill_market_cap_to_sql.py --batch-size 1000 --limit 5000
"""

import argparse
import os
from typing import Any, Dict, Iterator, Optional, Tuple

from pymongo import MongoClient

from config import settings as config
from services.mssql_service import get_connection


TARGET_TABLE = "tbl_mf_scheme_analytics_v2"
CAP_COLUMNS = ["giant", "large", "medium", "small", "micro"]


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _normalize_isin(doc: Dict[str, Any]) -> Optional[str]:
    isin = doc.get("isin")
    if isinstance(isin, str) and isin.strip():
        return isin.strip()

    fid = doc.get("fund_identifier") or {}
    isin = fid.get("isin")
    if isinstance(isin, str) and isin.strip():
        return isin.strip()

    _id = doc.get("_id")
    if isinstance(_id, str) and _id.strip():
        return _id.strip()

    return None


def _portfolio_date(doc: Dict[str, Any]) -> Optional[str]:
    mca = doc.get("market_cap_analysis") or {}
    pdate = mca.get("portfolioDate")
    if isinstance(pdate, str) and pdate.strip():
        return pdate.strip()[:10]
    fund_node = mca.get("fund") or {}
    pdate = fund_node.get("portfolioDate")
    if isinstance(pdate, str) and pdate.strip():
        return pdate.strip()[:10]
    return None


def _extract_equity_cash(doc: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    """Extract equity/cash using both asset_allocation structures."""
    aa = doc.get("asset_allocation") or {}
    gl = aa.get("global") or {}

    def _net(node: Any) -> Optional[float]:
        if isinstance(node, dict):
            if node.get("net") is not None:
                return _safe_float(node.get("net"))
            if node.get("netAllocation") is not None:
                return _safe_float(node.get("netAllocation"))
        return _safe_float(node)

    equity = _net(gl.get("equity"))
    cash = _net(gl.get("cash"))

    if equity is None or cash is None:
        gm = aa.get("globalAllocationMap") or {}
        if equity is None:
            equity = _net(gm.get("assetAllocEquity"))
        if cash is None:
            cash = _net(gm.get("assetAllocCash"))

    return equity, cash


def ensure_target_columns(conn) -> None:
    cur = conn.cursor()
    cur.execute(
        """
        SELECT COLUMN_NAME
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME = ?
        """,
        [TARGET_TABLE],
    )
    existing = {str(r[0]).lower() for r in cur.fetchall()}

    for col in CAP_COLUMNS:
        if col.lower() not in existing:
            cur.execute(f"ALTER TABLE {TARGET_TABLE} ADD [{col}] FLOAT NULL")
            print(f"[DDL] Added column: {col}")

    conn.commit()


def iter_market_cap_rows(
    col,
    limit: int = 0,
    only_isin: Optional[str] = None,
) -> Iterator[Tuple[str, Optional[str], Optional[str], Optional[str], Dict[str, Optional[float]]]]:
    projection = {
        "_id": 1,
        "name": 1,
        "isin": 1,
        "fund_identifier.isin": 1,
        "fund_identifier.cmots_scheme_code": 1,
        "fund_basic_info.fund_name": 1,
        "asset_allocation.global.equity.net": 1,
        "asset_allocation.global.cash.net": 1,
        "asset_allocation.globalAllocationMap.assetAllocEquity.netAllocation": 1,
        "asset_allocation.globalAllocationMap.assetAllocCash.netAllocation": 1,
        "market_cap_analysis.portfolioDate": 1,
        "market_cap_analysis.fund.portfolioDate": 1,
        "market_cap_analysis.fund.giant": 1,
        "market_cap_analysis.fund.large": 1,
        "market_cap_analysis.fund.medium": 1,
        "market_cap_analysis.fund.small": 1,
        "market_cap_analysis.fund.micro": 1,
    }

    # Fast path for one fund: use direct lookups instead of scanning.
    if only_isin:
        # _id is indexed by default in Mongo and is the fastest match.
        query_order = (
            {"_id": only_isin},
            {"isin": only_isin},
            {"fund_identifier.isin": only_isin},
        )

        for q in query_order:
            doc = col.find_one(q, projection=projection)
            if not doc:
                continue

            fund_node = (doc.get("market_cap_analysis") or {}).get("fund") or {}
            caps = {
                "equity": None,
                "cash": None,
                "giant": _safe_float(fund_node.get("giant")),
                "large": _safe_float(fund_node.get("large")),
                "medium": _safe_float(fund_node.get("medium")),
                "small": _safe_float(fund_node.get("small")),
                "micro": _safe_float(fund_node.get("micro")),
            }
            caps["equity"], caps["cash"] = _extract_equity_cash(doc)

            if all(v is None for v in caps.values()):
                print(
                    f"[WARN] ISIN found but market_cap_analysis.fund buckets are empty: {only_isin}. "
                    "Will update SQL columns as NULL."
                )

            cmots_scheme_code = None
            fid = doc.get("fund_identifier") or {}
            if fid.get("cmots_scheme_code") is not None:
                cmots_scheme_code = str(fid.get("cmots_scheme_code"))

            normalized_isin = _normalize_isin(doc)
            if not normalized_isin:
                return

            fund_name = (
                doc.get("name")
                or (doc.get("fund_basic_info") or {}).get("fund_name")
                or None
            )
            yield normalized_isin, cmots_scheme_code, _portfolio_date(doc), fund_name, caps
            return

        print(f"[WARN] ISIN not found in Mongo collection: {only_isin}")
        return

    # Bulk mode: iterate all funds so SQL always has one row per ISIN.
    # If market-cap buckets are missing, we still push NULLs.
    filter_query: Dict[str, Any] = {}
    cursor = col.find(filter_query, projection=projection)

    count = 0
    try:
        for doc in cursor:
            isin = _normalize_isin(doc)
            if not isin:
                continue

            fund_node = (doc.get("market_cap_analysis") or {}).get("fund") or {}
            caps = {
                "equity": None,
                "cash": None,
                "giant": _safe_float(fund_node.get("giant")),
                "large": _safe_float(fund_node.get("large")),
                "medium": _safe_float(fund_node.get("medium")),
                "small": _safe_float(fund_node.get("small")),
                "micro": _safe_float(fund_node.get("micro")),
            }
            caps["equity"], caps["cash"] = _extract_equity_cash(doc)

            cmots_scheme_code = None
            fid = doc.get("fund_identifier") or {}
            if fid.get("cmots_scheme_code") is not None:
                cmots_scheme_code = str(fid.get("cmots_scheme_code"))

            fund_name = (
                doc.get("name")
                or (doc.get("fund_basic_info") or {}).get("fund_name")
                or None
            )
            yield isin, cmots_scheme_code, _portfolio_date(doc), fund_name, caps

            count += 1
            if limit > 0 and count >= limit:
                break
    finally:
        cursor.close()


def update_or_insert_market_cap(
    conn,
    rows: Iterator[Tuple[str, Optional[str], Optional[str], Optional[str], Dict[str, Optional[float]]]],
    insert_missing: bool,
    batch_size: int,
    dry_run: bool,
) -> Dict[str, int]:
    cur = conn.cursor()
    stats = {
        "processed": 0,
        "updated": 0,
        "inserted": 0,
        "missing_in_sql": 0,
        "failed": 0,
        "would_update": 0,
        "would_insert": 0,
    }

    update_sql = f"""
        UPDATE {TARGET_TABLE}
        SET
            equity = ?,
            cash = ?,
            giant = ?,
            large = ?,
            medium = ?,
            small = ?,
            micro = ?,
            updatedAt = SYSDATETIMEOFFSET()
        WHERE isin_map = ?
    """

    insert_sql = f"""
        INSERT INTO {TARGET_TABLE}
        (
            isin_map,
            scheme_code,
            portfolio_date,
            equity,
            cash,
            giant,
            large,
            medium,
            small,
            micro,
            createdAt,
            updatedAt
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, SYSDATETIMEOFFSET(), SYSDATETIMEOFFSET())
    """

    for isin, scheme_code, portfolio_date, fund_name, caps in rows:
        stats["processed"] += 1
        print(
            f"[PROCESSING] #{stats['processed']} ISIN={isin} "
            f"NAME={fund_name or 'NA'}"
        )
        try:
            if dry_run:
                cur.execute(
                    f"SELECT COUNT(*) FROM {TARGET_TABLE} WHERE isin_map = ?",
                    [isin],
                )
                exists = int(cur.fetchone()[0]) > 0
                affected = 1 if exists else 0
            else:
                cur.execute(
                    update_sql,
                    [
                        caps["equity"],
                        caps["cash"],
                        caps["giant"],
                        caps["large"],
                        caps["medium"],
                        caps["small"],
                        caps["micro"],
                        isin,
                    ],
                )
                cur.execute("SELECT @@ROWCOUNT")
                affected = int(cur.fetchone()[0])

            if affected > 0:
                if dry_run:
                    stats["would_update"] += affected
                else:
                    stats["updated"] += affected
            else:
                if insert_missing:
                    if dry_run:
                        stats["would_insert"] += 1
                    else:
                        cur.execute(
                            insert_sql,
                            [
                                isin,
                                scheme_code,
                                portfolio_date,
                                caps["equity"],
                                caps["cash"],
                                caps["giant"],
                                caps["large"],
                                caps["medium"],
                                caps["small"],
                                caps["micro"],
                            ],
                        )
                        stats["inserted"] += 1
                else:
                    stats["missing_in_sql"] += 1

            if stats["processed"] % batch_size == 0:
                if not dry_run:
                    conn.commit()
                if dry_run:
                    print(
                        f"[PROGRESS] processed={stats['processed']} would_update={stats['would_update']} "
                        f"would_insert={stats['would_insert']} missing={stats['missing_in_sql']} failed={stats['failed']}"
                    )
                else:
                    print(
                        f"[PROGRESS] processed={stats['processed']} updated={stats['updated']} "
                        f"inserted={stats['inserted']} missing={stats['missing_in_sql']} failed={stats['failed']}"
                    )
        except Exception as exc:
            stats["failed"] += 1
            print(f"[ERROR] ISIN={isin} -> {exc}")

    if not dry_run:
        conn.commit()
    return stats


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Backfill giant/large/medium/small/micro into tbl_mf_scheme_analytics_v2 from MongoDB."
    )
    parser.add_argument(
        "--collection",
        default=(os.getenv("MONGO_MERGED_COLLECTION") or os.getenv("MONGO_COLLECTION") or "MF_DATA"),
        help="Mongo collection name (default: MONGO_MERGED_COLLECTION or MONGO_COLLECTION).",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=500,
        help="Commit every N processed ISINs.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Process only first N Mongo documents (0 = all).",
    )
    parser.add_argument(
        "--insert-missing",
        action="store_true",
        help="Insert new row in SQL table when ISIN is not found.",
    )
    parser.add_argument(
        "--isin",
        default="",
        help="Run only for one specific ISIN (exact match).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview updates/inserts without writing to SQL.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    mongo_uri = os.getenv("MONGO_URI", config.MONGO_URI)
    mongo_db = os.getenv("MONGO_DB", config.MONGO_DB)

    print("[START] Market-cap backfill started")
    print(f"[CONFIG] Mongo URI: {mongo_uri}")
    print(f"[CONFIG] Mongo DB: {mongo_db}")
    print(f"[CONFIG] Mongo Collection: {args.collection}")
    print(f"[CONFIG] SQL Table: {TARGET_TABLE}")
    print(f"[CONFIG] insert_missing: {args.insert_missing}")
    print(f"[CONFIG] dry_run: {args.dry_run}")
    print(f"[CONFIG] limit: {args.limit}")
    if args.isin:
        print(f"[CONFIG] only_isin: {args.isin}")

    mongo_client = MongoClient(
        mongo_uri,
        connectTimeoutMS=60000,
        serverSelectionTimeoutMS=60000,
        socketTimeoutMS=600000,
    )
    conn = get_connection()

    try:
        ensure_target_columns(conn)

        collection = mongo_client[mongo_db][args.collection]
        rows = iter_market_cap_rows(
            collection,
            limit=args.limit,
            only_isin=(args.isin.strip() or None),
        )
        stats = update_or_insert_market_cap(
            conn=conn,
            rows=rows,
            insert_missing=args.insert_missing,
            batch_size=max(1, args.batch_size),
            dry_run=args.dry_run,
        )

        print("[DONE] Market-cap backfill completed")
        if args.dry_run:
            print(
                "[SUMMARY] "
                f"processed={stats['processed']} would_update={stats['would_update']} "
                f"would_insert={stats['would_insert']} missing_in_sql={stats['missing_in_sql']} "
                f"failed={stats['failed']}"
            )
        else:
            print(
                "[SUMMARY] "
                f"processed={stats['processed']} updated={stats['updated']} inserted={stats['inserted']} "
                f"missing_in_sql={stats['missing_in_sql']} failed={stats['failed']}"
            )
    finally:
        try:
            conn.close()
        except Exception:
            pass
        try:
            mongo_client.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
