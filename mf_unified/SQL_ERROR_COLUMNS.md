# SQL Push Error Map (Per Table)

This document lists, per SQL table, which values can throw errors during insert in `services/mssql_service.py`.

Error seen in logs:
- `object of type 'NoneType' has no len()`

This usually happens when a field is `None` and code or driver expects a non-`None` string/sequence, or when NOT NULL columns receive missing values.

---

## 1) `tbl_scheme_basic_details_v2`

### Values filled from code
- `isin_map` <- `fund_identifier.isin` or `_id`
- `scheme_code` <- `fund_identifier.cmots_scheme_code` (int cast)
- `amc_name`, `scheme_name`, `nav`, `risk_rating`, etc.

### Can throw error if
- `isin_map` becomes empty/None (DB column is `NOT NULL`).
- Unexpected type reaches driver for string columns (rare after `_safe_str`).

### DB constraint risk
- `isin_map NVARCHAR(100) NOT NULL`

---

## 2) `tbl_scheme_level_risk_v2`

### Values filled from code
- `isin_map`
- `scheme_code` <- `fund_identifier.cmots_scheme_code`
- `range` (`1Y/3Y/5Y/10Y`)
- risk metrics from `risk_metrics.fundRiskVolatility.*`

### Can throw error if
- `scheme_code` is missing/None for funds where API has null CMOTS codes.
- `risk_metrics` structure is malformed and produces invalid row values.

### DB constraint risk
- Table DDL defines `scheme_code` as `NOT NULL` in create statement.
- There is an ALTER block intended to relax nullability on existing table; if that ALTER did not apply on server, inserts can fail.

---

## 3) `tbl_scheme_sector_holding_v2`

### Values filled from code
- `isin_map`
- `scheme_code`
- `as_on_date` (derived from multiple portfolio date paths)
- `sector`, `holding_perc`, `market_value`

### Can throw error if
- `sector_allocation` contains unexpected type (not dict/list as assumed).
- date conversion path gets non-string-like unexpected value before safe conversion.

### DB constraint risk
- Columns are mostly nullable; less likely to fail due to DB NOT NULL.

---

## 4) `tbl_scheme_security_holding_v2`

### Values filled from code
- `isin_map`
- `scheme_code` <- `fund_identifier.cmots_scheme_code`
- `as_on_date` <- `portfolio.portfolio_date[:7]`
- `security`, `quantity`, `coupon`, `holding_perc`, etc.

### Can throw error if
- `scheme_code` is null/empty for funds with null CMOTS code.
- `portfolio_date` is `None` and code applies `len(pdate)` / slicing.
- `holdings` is not iterable list-like in malformed payload.

### DB constraint risk
- `scheme_code NVARCHAR(510) NOT NULL`

This table is one of the most common failure points for ETF/FOF funds with missing CMOTS metadata.

---

## 5) `tbl_mf_scheme_analytics_v2`

### Values filled from code
- `isin_map`
- `scheme_code`
- `portfolio_date`
- `equity`, `fixed_income`, `bond`, `cash`, `convertible`, `preferred`, `other`

### Can throw error if
- `isin_map` missing/None (DB requires NOT NULL).
- `asset_allocation` or `globalAllocationMap` shape is unexpected.

### DB constraint risk
- `isin_map NVARCHAR(100) NOT NULL`

---

## Cross-cutting fields most likely to break

1. `scheme_code`
- Source: `fund_identifier.cmots_scheme_code`
- If null in source JSON, risk/security table inserts are vulnerable.

2. `isin_map`
- Source: `fund_identifier.isin` or `_id`
- If both absent, basic/analytics inserts can fail due to NOT NULL.

3. `portfolio.portfolio_date`
- Used for security `as_on_date` formatting.
- If None and not normalized before `len/slice`, Python raises before SQL executes.

---

## Quick server-side checks before SQL push

For each failing JSON, verify:
- `fund_identifier.isin`
- `_id`
- `fund_identifier.cmots_scheme_code`
- `portfolio.portfolio_date`
- `portfolio.holdings` type
- `risk_metrics.fundRiskVolatility` existence

---

## Recommended hardening (summary)

1. Mandatory fallback values:
- `scheme_code = cmots_scheme_code or sec_id or isin or _id`
- `isin_map = isin or _id or sec_id`

2. Normalize date/list safely:
- `pdate = _safe_str(portfolio.get("portfolio_date"), 20) or ""`
- `holdings = portfolio.get("holdings") or []`

3. Add per-table error context logging:
- log table name + key values before insert to pinpoint exact failure quickly.
