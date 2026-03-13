"""
SQL Server service — push merged fund data into MUTUAL_FUND_NEW database.

Tables created / populated (all *_v2 to avoid clashing with originals):
  • tbl_scheme_basic_details_v2
  • tbl_scheme_level_risk_v2
  • tbl_scheme_sector_holding_v2
  • tbl_scheme_security_holding_v2
  • tbl_mf_scheme_analytics_v2  (asset allocation global net values)

Connection string built from .env or defaults.
"""

import json
import pyodbc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import os
from config import settings as config
from utils.logger import get_logger

logger = get_logger("mssql_service")

# Shared AMC code mapping for tbl_scheme_basic_details_v2.amc_code
_AMC_CODE_MAP = {
    "360 one": "AMC17",
    "aditya birla sun life": "AMC1",
    "axis": "AMC2",
    "bajaj finserv": "AMC46",
    "bandhan": "AMC16",
    "bank of india": "AMC5",
    "baroda bnp paribas": "AMC45",
    "canara robeco": "AMC6",
    "dsp": "AMC8",
    "edelweiss": "AMC9",
    "franklin templeton": "AMC11",
    "hdfc": "AMC12",
    "helios": "AMC47",
    "hsbc": "AMC13",
    "icici prudential": "AMC14",
    "groww": "AMC18",
    "invesco": "AMC19",
    "iti": "AMC41",
    "jm financial": "AMC20",
    "kotak mahindra": "AMC21",
    "lic": "AMC23",
    "mahindra manulife": "AMC24",
    "mirae asset": "AMC25",
    "motilal oswal": "AMC26",
    "navi": "AMC10",
    "nippon india": "AMC31",
    "nj": "AMC44",
    "pgim india": "AMC7",
    "ppfas": "AMC27",
    "quantum": "AMC30",
    "quant": "AMC29",
    "samco": "AMC43",
    "sbi": "AMC33",
    "shriram": "AMC34",
    "sundaram": "AMC35",
    "tata": "AMC36",
    "taurus": "AMC37",
    "trust": "AMC42",
    "union": "AMC38",
    "uti": "AMC39",
    "whiteoak capital": "AMC40",
}

# ──────────────────────────────────────────────────────────
# Connection
# ──────────────────────────────────────────────────────────

_conn: Optional[pyodbc.Connection] = None


def _str_env(key: str, default: str) -> str:
    """Read env var with fallback."""
    return os.getenv(key, default)


def get_connection() -> pyodbc.Connection:
    global _conn
    if _conn is not None:
        try:
            _conn.cursor().execute("SELECT 1")
            return _conn
        except Exception:
            _conn = None
    _conn = pyodbc.connect(
        f"DRIVER={{SQL Server}};"
        f"SERVER={_str_env('MSSQL_HOST', '192.168.102.120')};"
        f"DATABASE={_str_env('MSSQL_DB', 'MUTUAL_FUND_NEW')};"
        f"UID={_str_env('MSSQL_USER', 'sa')};"
        f"PWD={_str_env('MSSQL_PASS', '963852')};",
        timeout=15,
    )
    _conn.autocommit = False
    logger.info("MSSQL connected -> %s", _str_env("MSSQL_DB", "MUTUAL_FUND_NEW"))
    return _conn


def close():
    global _conn
    if _conn:
        try:
            _conn.close()
        except Exception:
            pass
        _conn = None
        logger.info("MSSQL connection closed.")


# ──────────────────────────────────────────────────────────
# DDL — create v2 tables (idempotent)
# ──────────────────────────────────────────────────────────

_DDL_STATEMENTS: List[str] = [
    # ── 1. tbl_scheme_basic_details_v2 ──
    """
    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'tbl_scheme_basic_details_v2')
    CREATE TABLE tbl_scheme_basic_details_v2 (
        id                              INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        isin_map                        NVARCHAR(100)  NOT NULL,
        amc_code                        NVARCHAR(1000) NULL,
        amc_name                        NVARCHAR(1000) NULL,
        scheme_name                     NVARCHAR(1000) NULL,
        scheme_name_unique              NVARCHAR(1000) NULL,
        scheme_code                     INT            NULL,
        date_of_inception               NVARCHAR(1000) NULL,
        asset_category                  NVARCHAR(1000) NULL,
        asset_sub_category              NVARCHAR(1000) NULL,
        option_name                     NVARCHAR(1000) NULL,
        plan_name                       NVARCHAR(1000) NULL,
        risk_profile                    NVARCHAR(1000) NULL,
        risk_rating                     INT            NULL,
        benchmark                       NVARCHAR(1000) NULL,
        nav                             FLOAT          NULL,
        nav_date                        NVARCHAR(1000) NULL,
        fund_size                       FLOAT          NULL,
        fund_manager                    NVARCHAR(1000) NULL,
        isin_dividend_payout_or_growth  NVARCHAR(1000) NULL,
        isin_dividend_reinvest          NVARCHAR(1000) NULL,
        bse_txn                         NVARCHAR(1000) NULL,
        bse_code_payout_or_growth       NVARCHAR(1000) NULL,
        bse_code_reinvest               NVARCHAR(1000) NULL,
        exit_load_period                NVARCHAR(1000) NULL,
        exit_load_rate                  NVARCHAR(1000) NULL,
        exit_load_period_remark         NVARCHAR(1000) NULL,
        expense_ratio                   FLOAT          NULL,
        objective                       NVARCHAR(MAX)  NULL,
        scheme_doc_url                  NVARCHAR(1000) NULL,
        riskometer                      NVARCHAR(1000) NULL,
        vr_rating                       NVARCHAR(1000) NULL,
        final_benchmark                 NVARCHAR(1000) NULL,
        createdAt                       DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET(),
        updatedAt                       DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET()
    );
    """,

    # ── 2. tbl_scheme_level_risk_v2 ──
    """
    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'tbl_scheme_level_risk_v2')
    CREATE TABLE tbl_scheme_level_risk_v2 (
        id                INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        isin_map          NVARCHAR(100)  NULL,
        scheme_code       NVARCHAR(510) NOT NULL,
        [range]           NVARCHAR(510) NULL,
        max_draw_down     FLOAT         NULL,
        upside_capture    FLOAT         NULL,
        downside_capture  FLOAT         NULL,
        annual_sd         FLOAT         NULL,
        beta              FLOAT         NULL,
        sharpe_ratio      FLOAT         NULL,
        treynor_ratio     FLOAT         NULL,
        jensens_alpha     FLOAT         NULL,
        information_ratio FLOAT         NULL,
        sortino_ratio     FLOAT         NULL,
        r_squared         FLOAT         NULL,
        from_date         DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET(),
        createdAt         DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET(),
        updatedAt         DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET()
    );
    """,

    # Keep backward compatibility with previously created table where
    # scheme_code might be NOT NULL; we want missing scheme codes as NULL.
    """
    IF EXISTS (
        SELECT 1
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME = 'tbl_scheme_level_risk_v2'
          AND COLUMN_NAME = 'scheme_code'
          AND IS_NULLABLE = 'NO'
    )
    ALTER TABLE tbl_scheme_level_risk_v2
    ALTER COLUMN scheme_code NVARCHAR(510) NULL;
    """,

    # ── 3. tbl_scheme_sector_holding_v2 ──
    """
    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'tbl_scheme_sector_holding_v2')
    CREATE TABLE tbl_scheme_sector_holding_v2 (
        id            INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        isin_map      NVARCHAR(100)  NULL,
        scheme_code   NVARCHAR(510) NULL,
        as_on_date    NVARCHAR(510) NULL,
        sector        NVARCHAR(510) NULL,
        holding_perc  FLOAT         NULL,
        market_value  FLOAT         NULL
    );
    """,

    # ── 4. tbl_scheme_security_holding_v2 ──
    """
    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'tbl_scheme_security_holding_v2')
    CREATE TABLE tbl_scheme_security_holding_v2 (
        id                   INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        isin_map             NVARCHAR(100)  NULL,
        scheme_code          NVARCHAR(510) NOT NULL,
        market_value         FLOAT         NULL,
        as_on_date           NVARCHAR(10)  NULL,
        security             NVARCHAR(510) NULL,
        quantity             FLOAT         NULL,
        coupon               FLOAT         NULL,
        agency               NVARCHAR(510) NULL,
        holding_perc         FLOAT         NULL,
        mkt_cap_category     NVARCHAR(510) NULL,
        mkt_cap_percentage   FLOAT         NULL,
        rating               NVARCHAR(510) NULL,
        sector               NVARCHAR(510) NULL,
        equiv_rating         NVARCHAR(510) NULL,
        isin_security        NVARCHAR(510) NULL,
        createdAt        DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET(),
        updatedAt        DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET()
    );
    """,

    # ── 5. tbl_mf_scheme_analytics_v2 (asset allocation global net) ──
    """
    IF NOT EXISTS (SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'tbl_mf_scheme_analytics_v2')
    CREATE TABLE tbl_mf_scheme_analytics_v2 (
        id              INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        isin_map        NVARCHAR(100)  NOT NULL,
        scheme_code     NVARCHAR(510)  NULL,
        portfolio_date  NVARCHAR(510)  NULL,
        equity          FLOAT          NULL,
        fixed_income    FLOAT          NULL,
        bond            FLOAT          NULL,
        cash            FLOAT          NULL,
        convertible     FLOAT          NULL,
        preferred       FLOAT          NULL,
        other           FLOAT          NULL,
        createdAt       DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET(),
        updatedAt       DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET()
    );
    """,
]


def ensure_tables():
    """Create all v2 tables if they don't already exist."""
    conn = get_connection()
    cur = conn.cursor()
    for ddl in _DDL_STATEMENTS:
        try:
            cur.execute(ddl)
        except Exception as exc:
            logger.error("DDL failed: %s", exc)
    conn.commit()
    logger.info("All v2 tables ensured.")


# ──────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────

def _now_offset() -> str:
    """Return current UTC as ISO string suitable for DATETIMEOFFSET."""
    return datetime.now(timezone.utc).isoformat()


def _safe_float(val) -> Optional[float]:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _safe_int(val) -> Optional[int]:
    if val is None:
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _safe_str(val, max_len: int = 1000) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip()
    return s[:max_len] if max_len > 0 else s


def _normalize_amc_name(name: Optional[str]) -> str:
    import re

    if not name:
        return ""
    s = str(name).strip().lower()
    for ch in ("&", ".", ",", "-", "(", ")", "/", "_"):
        s = s.replace(ch, " ")
    s = s.replace("mutual fund", " ")
    s = s.replace("asset management company", " ")
    s = re.sub(r"\bamc\b", " ", s)
    s = " ".join(s.split())
    return s


def _resolve_amc_code(amc_name: Optional[str]) -> Optional[str]:
    norm = _normalize_amc_name(amc_name)
    if not norm:
        return None
    if norm in _AMC_CODE_MAP:
        return _AMC_CODE_MAP[norm]

    # Fuzzy fallback for minor naming variants like prefixes/suffixes.
    for base_name, code in _AMC_CODE_MAP.items():
        if norm.startswith(base_name) or base_name.startswith(norm):
            return code
        if f" {base_name} " in f" {norm} ":
            return code
    return None


# ──────────────────────────────────────────────────────────
# Data extraction from merged JSON → row dicts
# ──────────────────────────────────────────────────────────

def _extract_basic_details(fund: dict) -> dict:
    """Extract one row for tbl_scheme_basic_details_v2."""
    fi = fund.get("fund_identifier", {})
    bi = fund.get("fund_basic_info", {})
    nav = fund.get("nav_info", {})
    fm = fund.get("fund_metrics", {})
    rat = fund.get("ratings", {})
    mgmt = fund.get("fund_management", {})
    inv = fund.get("investment_details", {})
    amc = fund.get("amc_details", {})
    fees = fm.get("fees_and_charges", {})
    other = fm.get("other_metrics", {})

    isin = fi.get("isin") or fund.get("_id", "")
    amc_name = amc.get("name") or bi.get("fund_house")
    amc_code = _resolve_amc_code(amc_name)

    return {
        "isin_map":                     _safe_str(isin, 100),
        "amc_code":                     _safe_str(amc_code),
        "amc_name":                     _safe_str(amc_name),
        "scheme_name":                  _safe_str(bi.get("fund_name")),
        "scheme_name_unique":           _safe_str(bi.get("fund_name_short")),
        "scheme_code":                  _safe_int(fi.get("cmots_scheme_code")),
        "date_of_inception":            _safe_str(bi.get("inception_date")),
        "asset_category":               _safe_str(bi.get("category")),
        "asset_sub_category":           _safe_str(bi.get("subcategory")),
        "option_name":                  _safe_str(bi.get("fund_plan")),
        "plan_name":                    _safe_str(bi.get("scheme_plan")),
        "risk_profile":                 _safe_str(rat.get("risk_value")),
        "risk_rating":                  _safe_int(rat.get("risk_code")),
        "benchmark":                    _safe_str(nav.get("benchmark")),
        "nav":                          _safe_float(nav.get("latest_nav")),
        "nav_date":                     _safe_str(nav.get("nav_date")),
        "fund_size":                    _safe_float(other.get("aum_crores")),
        "fund_manager":                 _safe_str(mgmt.get("fund_manager", {}).get("name")),
        "isin_dividend_payout_or_growth": _safe_str(isin),
        "isin_dividend_reinvest":       None,
        "bse_txn":                      None,
        "bse_code_payout_or_growth":    _safe_str(fi.get("bse_scheme_code")),
        "bse_code_reinvest":            None,
        "exit_load_period":             None,
        "exit_load_rate":               _safe_str(fees.get("exit_load_percent")),
        "exit_load_period_remark":      _safe_str(fees.get("exit_load"), 0),
        "expense_ratio":                _safe_float(fees.get("expense_ratio")),
        "objective":                    _safe_str(inv.get("objective"), 0),
        "scheme_doc_url":               _safe_str(amc.get("website")),
        "riskometer":                   _safe_str(rat.get("risk_value")),
        "vr_rating":                    _safe_str(rat.get("value_research_rating")),
        "final_benchmark":              None,
    }


def _extract_risk_rows(fund: dict) -> List[dict]:
    """Extract risk metric rows (1Y/3Y/5Y/10Y) for tbl_scheme_level_risk_v2."""
    fi = fund.get("fund_identifier", {})
    isin = fi.get("isin") or fund.get("_id", "")
    scheme_code = _safe_str(fi.get("cmots_scheme_code"), 510)
    rm = fund.get("risk_metrics", {})
    frv = rm.get("fundRiskVolatility", {})
    end_date = frv.get("endDate") or _now_offset()

    period_map = {
        "for1Year":  "1Y",
        "for3Year":  "3Y",
        "for5Year":  "5Y",
        "for10Year": "10Y",
    }

    rows = []
    for json_key, range_label in period_map.items():
        pdata = frv.get(json_key)
        if pdata is None:
            continue

        row = {
            "isin_map":          _safe_str(isin, 100),
            "scheme_code":       scheme_code,
            "range":             range_label,
            "annual_sd":         _safe_float(pdata.get("standardDeviation")),
            "beta":              _safe_float(pdata.get("beta")),
            "sharpe_ratio":      _safe_float(pdata.get("sharpeRatio")),
            "jensens_alpha":     _safe_float(pdata.get("alpha")),
            "r_squared":         _safe_float(pdata.get("rSquared")),
            "max_draw_down":     None,
            "upside_capture":    None,
            "downside_capture":  None,
            "treynor_ratio":     None,
            "information_ratio": None,
            "sortino_ratio":     None,
            "from_date":         end_date,
        }
        rows.append(row)

    # ── Enrich with market_volatility data (max_draw_down, upside/downside capture) ──
    # market_volatility is keyed by year in the raw MS data, but the merged schema
    # stores risk_metrics. We need to check if there's market_volatility info
    # embedded or passed separately.
    _enrich_risk_with_market_volatility(fund, rows)

    return rows


def _enrich_risk_with_market_volatility(fund: dict, risk_rows: List[dict]):
    """
    Merge max_draw_down / upside_capture / downside_capture from the
    market_volatility data into the matching risk rows.
    
    market_volatility structure (in raw MS):
        { "year_3": { "measureMap": { "fund": { "maxDrawDown": ..., "upside": ..., "downside": ... } } } }
    
    In merged JSON this may live under risk_metrics or a dedicated key.
    We also check the raw 'market_volatility' key if present.
    """
    # The merged JSON might not have market_volatility at top-level yet.
    # Check both possible locations:
    mv = fund.get("market_volatility", {})
    if not mv:
        # Some merged JSONs embed it inside risk_metrics
        mv = fund.get("risk_metrics", {}).get("market_volatility", {})

    if not mv:
        return

    year_to_range = {"year_3": "3Y", "year_5": "5Y", "year_10": "10Y"}

    for mv_key, range_label in year_to_range.items():
        mv_data = mv.get(mv_key, {})
        if not isinstance(mv_data, dict):
            continue
        fund_measure = mv_data.get("measureMap", {}).get("fund", {})
        if not fund_measure:
            continue

        mdd = _safe_float(fund_measure.get("maxDrawDown"))
        up = _safe_float(fund_measure.get("upside"))
        dn = _safe_float(fund_measure.get("downside"))

        # Find matching risk row
        for row in risk_rows:
            if row["range"] == range_label:
                if mdd is not None:
                    row["max_draw_down"] = mdd
                if up is not None:
                    row["upside_capture"] = up
                if dn is not None:
                    row["downside_capture"] = dn
                break


def _extract_sector_rows(fund: dict) -> List[dict]:
    """Extract rows for tbl_scheme_sector_holding_v2."""
    fi = fund.get("fund_identifier", {})
    isin = fi.get("isin") or fund.get("_id", "")
    scheme_code = _safe_str(fi.get("cmots_scheme_code"), 510) or ""
    sa = fund.get("sector_allocation", [])

    def _to_yyyy_mm(raw: Any) -> str:
        s = _safe_str(raw, 510) or ""
        return s[:7] if len(s) >= 7 else s

    # Try to resolve total assets in rupees for deriving sector market value.
    other = fund.get("fund_metrics", {}).get("other_metrics", {})
    total_assets = _safe_float(other.get("total_assets"))
    if not total_assets:
        aum_crores = _safe_float(other.get("aum_crores"))
        total_assets = aum_crores * 1e7 if aum_crores else None

    # MS-only unified docs may store sector allocation as dict (equity/fixed_income).
    if isinstance(sa, dict):
        eq_node = sa.get("equity", {}) if isinstance(sa.get("equity"), dict) else {}
        # Support both structures:
        # 1) {equity: {fund: {...}}}
        # 2) {equity: {fundPortfolio: {...}}}  (current Morningstar transform)
        eq_fund = {}
        if isinstance(eq_node.get("fund"), dict):
            eq_fund = eq_node.get("fund", {})
        elif isinstance(eq_node.get("fundPortfolio"), dict):
            eq_fund = eq_node.get("fundPortfolio", {})

        fi_node = sa.get("fixed_income", {}) if isinstance(sa.get("fixed_income"), dict) else {}
        fi_fund = {}
        if isinstance(fi_node.get("fund"), dict):
            fi_fund = fi_node.get("fund", {})
        elif isinstance(fi_node.get("fundPortfolio"), dict):
            fi_fund = fi_node.get("fundPortfolio", {})

        # Derive sector as_on_date from all known merged Morningstar paths.
        ym_date = (
            _to_yyyy_mm(sa.get("portfolio_date"))
            or _to_yyyy_mm(sa.get("portfolioDate"))
            or _to_yyyy_mm(eq_node.get("portfolioDate"))
            or _to_yyyy_mm(eq_fund.get("portfolioDate"))
            or _to_yyyy_mm(fi_node.get("portfolioDate"))
            or _to_yyyy_mm(fi_fund.get("portfolioDate"))
            or _to_yyyy_mm(fund.get("portfolio", {}).get("portfolio_date"))
            or _to_yyyy_mm(fund.get("asset_allocation", {}).get("portfolio_date"))
            or _to_yyyy_mm(fund.get("asset_allocation", {}).get("portfolioDate"))
        )
        rows = []
        if isinstance(eq_fund, dict):
            for sector_name, weight in eq_fund.items():
                if sector_name in ("portfolioDate",):
                    continue
                sector = _safe_str(sector_name, 510)
                if not sector or sector == "NA":
                    continue
                rows.append({
                    "isin_map": _safe_str(isin, 100),
                    "scheme_code": scheme_code,
                    "as_on_date": ym_date,
                    "sector": sector,
                    "holding_perc": _safe_float(weight),
                    "market_value": (
                        (_safe_float(weight) / 100.0) * total_assets
                        if _safe_float(weight) is not None and total_assets is not None
                        else None
                    ),
                })
        return rows

    rows = []
    for item in sa:
        sector = _safe_str(item.get("pmd_sector"), 510)
        if not sector or sector == "NA":
            continue
        ym_date = _to_yyyy_mm(item.get("pmd_portfolio_date"))
        mv = _safe_float(item.get("pmd_marketvalue"))
        hp = _safe_float(item.get("pmd_weighting"))
        if mv is None and hp is not None and total_assets is not None:
            mv = (hp / 100.0) * total_assets

        rows.append({
            "isin_map":     _safe_str(isin, 100),
            "scheme_code":  scheme_code,
            "as_on_date":   ym_date,
            "sector":       sector,
            "holding_perc": hp,
            "market_value": mv,
        })
    return rows


def _extract_security_rows(fund: dict) -> List[dict]:
    """Extract rows for tbl_scheme_security_holding_v2."""
    fi = fund.get("fund_identifier", {})
    isin = fi.get("isin") or fund.get("_id", "")
    scheme_code = _safe_str(fi.get("cmots_scheme_code"), 510) or ""
    portfolio = fund.get("portfolio", {})
    holdings = portfolio.get("holdings", [])
    pdate = portfolio.get("portfolio_date", "")
    # Format as_on_date as YYYY-MM only
    ym_date = pdate[:7] if len(pdate) >= 7 else pdate

    # total_assets in rupees for market_value calculation
    other = fund.get("fund_metrics", {}).get("other_metrics", {})
    total_assets = _safe_float(other.get("total_assets"))  # in rupees
    if not total_assets:
        aum_crores = _safe_float(other.get("aum_crores"))
        total_assets = aum_crores * 1e7 if aum_crores else None  # crores → rupees

    # latest_nav for quantity calculation
    latest_nav = _safe_float(fund.get("nav_info", {}).get("latest_nav"))

    # Determine fund-level market cap distribution
    mca = fund.get("market_cap_analysis", {}).get("fund", {})
    cap_label, cap_pct = _determine_fund_cap_split(mca)

    rows = []
    for h in holdings:
        weighting = _safe_float(h.get("weighting"))
        # Compute market_value: use JSON value first, else derive from weighting
        mv = _safe_float(h.get("marketValue"))
        if mv is None and weighting is not None and total_assets is not None:
            mv = (weighting / 100.0) * total_assets
        # Compute quantity: use JSON value first, else derive from market_value / nav
        qty = _safe_float(h.get("numberOfShares"))
        if qty is None and mv is not None and latest_nav and latest_nav > 0:
            qty = mv / latest_nav
        rows.append({
            "isin_map":           _safe_str(isin, 100),
            "scheme_code":        scheme_code,
            "market_value":       mv,
            "as_on_date":         ym_date,
            "security":           _safe_str(h.get("securityName"), 510),
            "quantity":           qty,
            "coupon":             _safe_float(h.get("coupon")),
            "agency":             _safe_str(h.get("agency"), 510),
            "holding_perc":       weighting,
            "mkt_cap_category":   cap_label,   # e.g. "Large Cap"
            "mkt_cap_percentage": cap_pct,     # e.g. 34.23
            "rating":             _safe_str(h.get("rating"), 510),
            "sector":             _safe_str(h.get("sector"), 510),
            "equiv_rating":       _safe_str(h.get("equivRating"), 510),
            "isin_security":      _safe_str(h.get("isin") or h.get("isin_security"), 510),
        })
    return rows


def _determine_fund_cap_split(mca: dict) -> tuple:
    """Derive market cap category and percentage from fund-level market_cap_analysis.
    Returns: (category_label, percentage) e.g. ('Large Cap', 45.2)
    """
    if not mca:
        return None, None
    caps = {
        "Giant": _safe_float(mca.get("giant")) or 0,
        "Large": _safe_float(mca.get("large")) or 0,
        "Medium": _safe_float(mca.get("medium")) or 0,
        "Small": _safe_float(mca.get("small")) or 0,
        "Micro": _safe_float(mca.get("micro")) or 0,
    }
    total = sum(caps.values())
    if total == 0:
        return None, None
    dominant = max(caps, key=caps.get)
    pct = caps[dominant]
    return f"{dominant} Cap", pct


def _extract_analytics_row(fund: dict) -> Optional[dict]:
    """Extract one row for tbl_mf_scheme_analytics_v2 (asset allocation global net)."""
    fi = fund.get("fund_identifier", {})
    isin = fi.get("isin") or fund.get("_id", "")
    scheme_code = _safe_str(fi.get("cmots_scheme_code"), 510) or ""
    aa = fund.get("asset_allocation", {})
    gl = aa.get("global", {})

    # Morningstar unified docs commonly carry globalAllocationMap.
    if not gl and isinstance(aa.get("globalAllocationMap"), dict):
        gm = aa.get("globalAllocationMap", {})
        gl = {
            "equity": gm.get("assetAllocEquity"),
            "fixed_income": gm.get("assetAllocFixedIncome"),
            "bond": gm.get("assetAllocFixedIncome"),
            "cash": gm.get("assetAllocCash"),
            "convertible": gm.get("assetAllocConvertible"),
            "preferred": gm.get("assetAllocPreferred"),
            "other": gm.get("assetAllocOther"),
        }

    if not gl:
        return None

    return {
        "isin_map":       _safe_str(isin, 100),
        "scheme_code":    scheme_code,
        "portfolio_date": _safe_str(aa.get("portfolio_date") or aa.get("portfolioDate") or aa.get("portfolioDateGlobal"), 510),
        "equity":         _safe_float(_nested_net(gl, "equity")),
        "fixed_income":   _safe_float(_nested_net(gl, "fixed_income")),
        "bond":           _safe_float(_nested_net(gl, "bond")),
        "cash":           _safe_float(_nested_net(gl, "cash")),
        "convertible":    _safe_float(_nested_net(gl, "convertible")),
        "preferred":      _safe_float(_nested_net(gl, "preferred")),
        "other":          _safe_float(_nested_net(gl, "other")),
    }


def _nested_net(gl: dict, key: str):
    """Get the 'net' value from a nested dict like gl['equity']['net']."""
    v = gl.get(key)
    if isinstance(v, dict):
        return v.get("net")
    return v


# ──────────────────────────────────────────────────────────
# INSERT operations
# ──────────────────────────────────────────────────────────

def _insert_row(cur, table: str, row: dict):
    """Generic INSERT with parameterised query."""
    cols = list(row.keys())
    placeholders = ", ".join(["?"] * len(cols))
    col_names = ", ".join([f"[{c}]" for c in cols])
    sql = f"INSERT INTO {table} ({col_names}) VALUES ({placeholders})"
    cur.execute(sql, list(row.values()))


def _delete_existing(cur, table: str, key_col: str, key_val: str):
    """Delete previous rows for a fund so we do a clean re-insert (upsert)."""
    cur.execute(f"DELETE FROM {table} WHERE [{key_col}] = ?", [key_val])


def push_fund_to_sql(fund: dict) -> dict:
    """
    Push one merged fund dict to all 5 v2 tables.
    Returns stats dict: {"basic": 1, "risk": N, "sector": N, "security": N, "analytics": 1}
    """
    conn = get_connection()
    cur = conn.cursor()
    now = _now_offset()

    fi = fund.get("fund_identifier", {})
    isin = fi.get("isin") or fund.get("_id", "")
    scheme_code = _safe_str(fi.get("cmots_scheme_code"), 510) or ""
    use_scheme_code_key = bool(scheme_code)

    stats = {"basic": 0, "risk": 0, "sector": 0, "security": 0, "analytics": 0}

    try:
        # ── 1. Basic details (upsert by isin_map) ──
        _delete_existing(cur, "tbl_scheme_basic_details_v2", "isin_map", isin)
        row = _extract_basic_details(fund)
        _insert_row(cur, "tbl_scheme_basic_details_v2", row)
        stats["basic"] = 1

        # ── 2. Risk metrics (upsert per fund; fallback to isin_map when scheme_code missing) ──
        if use_scheme_code_key:
            _delete_existing(cur, "tbl_scheme_level_risk_v2", "scheme_code", scheme_code)
        else:
            _delete_existing(cur, "tbl_scheme_level_risk_v2", "isin_map", isin)
        risk_rows = _extract_risk_rows(fund)
        for r in risk_rows:
            r["from_date"] = r.get("from_date") or now
            _insert_row(cur, "tbl_scheme_level_risk_v2", r)
        stats["risk"] = len(risk_rows)

        # ── 3. Sector holdings (upsert per fund; fallback to isin_map when scheme_code missing) ──
        if use_scheme_code_key:
            _delete_existing(cur, "tbl_scheme_sector_holding_v2", "scheme_code", scheme_code)
        else:
            _delete_existing(cur, "tbl_scheme_sector_holding_v2", "isin_map", isin)
        sector_rows = _extract_sector_rows(fund)
        for r in sector_rows:
            _insert_row(cur, "tbl_scheme_sector_holding_v2", r)
        stats["sector"] = len(sector_rows)

        # ── 4. Security holdings (upsert per fund; fallback to isin_map when scheme_code missing) ──
        if use_scheme_code_key:
            _delete_existing(cur, "tbl_scheme_security_holding_v2", "scheme_code", scheme_code)
        else:
            _delete_existing(cur, "tbl_scheme_security_holding_v2", "isin_map", isin)
        security_rows = _extract_security_rows(fund)
        for r in security_rows:
            _insert_row(cur, "tbl_scheme_security_holding_v2", r)
        stats["security"] = len(security_rows)

        # ── 5. Analytics / asset allocation (upsert by isin_map) ──
        _delete_existing(cur, "tbl_mf_scheme_analytics_v2", "isin_map", isin)
        analytics = _extract_analytics_row(fund)
        if analytics:
            _insert_row(cur, "tbl_mf_scheme_analytics_v2", analytics)
            stats["analytics"] = 1

        conn.commit()
        logger.info(
            "SQL OK %s -> basic=%d risk=%d sector=%d security=%d analytics=%d",
            isin, stats["basic"], stats["risk"], stats["sector"],
            stats["security"], stats["analytics"],
        )

    except Exception as exc:
        conn.rollback()
        logger.error("SQL INSERT failed for %s: %s", isin, exc)
        raise

    return stats


def push_all_merged_funds(merged_dir: Optional[Path] = None) -> dict:
    """
    Read every JSON from data/merged/ and push into SQL v2 tables.
    Returns aggregate stats.
    """
    if merged_dir is None:
        merged_dir = config.MERGED_FUNDS_DIR

    files = sorted(merged_dir.glob("*.json"))
    if not files:
        logger.warning("No merged fund files found in %s", merged_dir)
        return {"total": 0}

    ensure_tables()

    totals = {"total": 0, "success": 0, "failed": 0,
              "basic": 0, "risk": 0, "sector": 0, "security": 0, "analytics": 0}

    for f in files:
        totals["total"] += 1
        try:
            fund = json.loads(f.read_text(encoding="utf-8"))
            s = push_fund_to_sql(fund)
            totals["success"] += 1
            for k in ("basic", "risk", "sector", "security", "analytics"):
                totals[k] += s.get(k, 0)
        except Exception as exc:
            totals["failed"] += 1
            logger.error("Failed %s: %s", f.name, exc)

    logger.info(
        "SQL push complete: %d/%d funds | basic=%d risk=%d sector=%d security=%d analytics=%d",
        totals["success"], totals["total"],
        totals["basic"], totals["risk"], totals["sector"],
        totals["security"], totals["analytics"],
    )
    return totals
