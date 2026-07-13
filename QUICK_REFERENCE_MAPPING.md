# 🗺️ Quick Visual Field Mapping Guide

## Table 1: tbl_scheme_basic_details

```
Scraped JSON                          Database Column              Status
─────────────────────────────────────────────────────────────────────────
_id                                   ISIN_Map (NEW)               ✅
fund_identifier.isin                  Same (use for ISIN_Map)      ✅
fund_identifier.cmots_scheme_code     scheme_code                  ✅
amc_code                              ??? NO SOURCE                ❌
amc_details.name                      amc_name                     ✅
fund_basic_info.fund_name             scheme_name                  ✅
fund_basic_info.fund_name_short       scheme_name_unique           ✅
fund_basic_info.inception_date        date_of_inception            ✅
fund_basic_info.category              asset_category               ✅
fund_basic_info.subcategory           asset_sub_category           ✅
fund_basic_info.fund_plan             option_name                  ✅
fund_basic_info.scheme_plan           plan_name                    ✅
ratings.risk_value                    risk_profile                 ✅
ratings.risk_code                     risk_rating                  ✅
nav_info.benchmark                    benchmark                    ✅
nav_info.latest_nav                   nav                          ✅
nav_info.nav_date                     nav_date                     ✅
fund_metrics.aum_crores               fund_size                    ✅
fund_management.fund_manager.name     fund_manager                 ✅
fund_identifier.isin                  isin_dividend_payout...      ✅
                                      isin_dividend_reinvest       ❌ ALT ISIN
                                      bse_txn                      ❌
fund_identifier.bse_scheme_code       bse_code_payout_or_growth    ✅
                                      bse_code_reinvest           ❌ ALT CODE
exit_load.text                        exit_load_period_remark      ✅
exit_load.percent                     exit_load_rate               ✅
                                      exit_load_period             ⚠️ PARSE TEXT
fund_metrics.expense_ratio            expense_ratio                ✅
investment_details.objective          objective                    ✅
amc_details.website                   scheme_doc_url               ⚠️ NOT SCHEME-SPECIFIC
ratings.risk_value                    riskometer                   ✅
ratings.value_research_rating         vr_rating                    ✅
                                      final_benchmark              ❌ NO SOURCE
```

**Summary:** 26/32 columns ✅ | 6 columns missing/partial ❌

---

## Table 2: tbl_scheme_level_risk (CRITICAL)

```
Scraped JSON                                      Database Column       Status
─────────────────────────────────────────────────────────────────────────────
_id                                              ISIN_Map (NEW)        ✅
fund_identifier.cmots_scheme_code                scheme_code           ✅
Loop: 1Y, 3Y, 5Y, etc.                           range                 ✅
risk_metrics.fundRiskVolatility.forXYear.stdDev annual_sd              ✅
risk_metrics.fundRiskVolatility.forXYear.beta   beta                  ✅ (NULL)
risk_metrics.fundRiskVolatility.forXYear.alpha  jensens_alpha         ✅ (NULL)
risk_metrics.fundRiskVolatility.forXYear.sRatio sharpe_ratio          ✅
risk_metrics.fundRiskVolatility.forXYear.rSq   r_squared             ✅ (NULL)
risk_metrics...endDate                           from_date             ✅

                                                 max_draw_down         ❌ MISSING
                                                 upside_capture        ❌ MISSING
                                                 downside_capture      ❌ MISSING
                                                 treynor_ratio         ❌ MISSING
                                                 information_ratio     ❌ MISSING
                                                 sortino_ratio         ❌ MISSING
```

**Summary:** 7/13 columns ✅ | 6 CRITICAL METRICS MISSING ❌❌❌

---

## Table 3: tbl_scheme_sector_holding (COMPLETE!)

```
Scraped JSON                                 Database Column    Status
──────────────────────────────────────────────────────────────────────
_id                                          ISIN_Map           ✅
fund_identifier.cmots_scheme_code            scheme_code        ✅
sector_allocation[].pmd_portfolio_date       as_on_date         ✅
sector_allocation[].pmd_sector               sector             ✅
sector_allocation[].pmd_weighting            holding_perc       ✅
sector_allocation[].pmd_marketvalue          market_value       ✅
```

**Summary:** 5/5 columns ✅ | READY TO INSERT (27 rows)

---

## Table 4: tbl_scheme_security_holding (READY)

```
Scraped JSON                              Database Column        Status
────────────────────────────────────────────────────────────────────────
_id                                       ISIN_Map               ✅
fund_identifier.cmots_scheme_code         scheme_code            ✅
portfolio.portfolio_date                  as_on_date             ✅
portfolio.holdings[].securityName         security               ✅
portfolio.holdings[].numberOfShares       quantity               ✅
portfolio.holdings[].weighting            holding_perc           ✅
portfolio.holdings[].sector               sector                 ✅
portfolio.holdings[].isin                 isin_security          ✅
portfolio.holdings[].marketValue          market_value           ✅

                                          coupon                 ❌ (Bond field)
                                          agency                 ❌ (Bond field)
                                          rating                 ❌ (Bond field)
                                          equiv_rating           ❌ (Bond field)
                                          mkt_cap_category       ⚠️ (Overall only)
```

**Summary:** 9/12 columns ✅ | READY TO INSERT (52 rows)

---

## Data Volumes

```
Table 1 (Basic Details):       1 row     (fund info)
Table 2 (Risk Metrics):         3 rows     (1Y, 3Y, 5Y)
Table 3 (Sector Holdings):     27 rows     (27 sectors)
Table 4 (Security Holdings):   52 rows     (52 stocks)
                               ─────
TOTAL ROWS TO INSERT:          83 rows
```

---

## Status Legend

| Symbol | Meaning | Action |
|---|---|---|
| ✅ | Data available in JSON | Use as-is |
| ⚠️ | Partial/incomplete data | Manual input or logic needed |
| ❌ | Data NOT in scraped JSON | Must find alternative source |

---

## Priority Actions

1. **FIRST:** Add `ISIN_Map` column (VARCHAR 100) to all 4 tables
2. **HIGH:** Resolve Table 2 missing 6 risk metrics
3. **MEDIUM:** Find source for Table 1 missing data (amc_code, final_benchmark)
4. **READY:** Insert Table 3 data (27 rows)
5. **READY:** Insert Table 4 data (52 rows)
6. **LAST:** Populate Table 1 with available fields

---

## Sample INSERT Statements Pattern

### Table 1
```sql
INSERT INTO tbl_scheme_basic_details 
(ISIN_Map, amc_name, scheme_name, scheme_code, nav, nav_date, ...)
VALUES 
('INF209KB16F2', 'Aditya Birla Sun Life AMC Ltd', 
 'Aditya Birla Sun Life Silver ETF Fund of Fund Direct Growth', 
 42641, 41.5759, '2026-03-10', ...)
```

### Table 2 (Create 3 rows: 1Y, 3Y, 5Y)
```sql
INSERT INTO tbl_scheme_level_risk 
(ISIN_Map, scheme_code, range, annual_sd, sharpe_ratio, ...)
VALUES
('INF209KB16F2', 42641, '1Y', 49.667, 2.214, ...),
('INF209KB16F2', 42641, '3Y', 35.097, 1.303, ...),
('INF209KB16F2', 42641, '5Y', NULL, NULL, ...)
```

### Table 3 (Create 27 rows: one per sector)
```sql
INSERT INTO tbl_scheme_sector_holding 
(ISIN_Map, scheme_code, as_on_date, sector, holding_perc, market_value)
VALUES
('INF209KB16F2', 42641, '2025-08', 'Banks', 22.39, 5143.74),
('INF209KB16F2', 42641, '2025-08', 'IT - Software', 9.25, 2124.17),
...
```

### Table 4 (Create 52 rows: one per security)
```sql
INSERT INTO tbl_scheme_security_holding 
(ISIN_Map, scheme_code, as_on_date, security, quantity, holding_perc, sector, isin_security, market_value)
VALUES
('INF209KB16F2', 42641, '2025-08', 'ICICI Bank Ltd', 12648803, 7.7, 'Banks', 'INE090A01021', 1768.05),
('INF209KB16F2', 42641, '2025-08', 'HDFC Bank Ltd', 11055796, 4.58, 'Banks', 'INE040A01034', 1052.07),
...
```

