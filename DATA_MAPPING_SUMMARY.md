# 🗂️ Data Mapping Summary: Scraped JSON ↔ Database Tables

**Fund:** Aditya Birla Sun Life Silver ETF Fund of Fund Direct Growth  
**ISIN:** `INF209KB16F2`  
**Scheme Code:** `42641`  
**Last Updated:** March 11, 2026

---

## 📌 Key Concept: ISIN_Map Column

**NEW** column to be added to **ALL 4 tables** as the universal linking key:
- **Column Name:** `ISIN_Map`
- **Value for this fund:** `INF209KB16F2`
- **Purpose:** Link all data from scraped JSON → database tables
- **Location in JSON:** `_id` or `fund_identifier.isin`

---

## 📊 Table 1: tbl_scheme_basic_details

### Overview
- **Total Columns:** 32 (+ 1 new: `ISIN_Map`)
- **Data Available:** 26/32 ✅
- **Data Missing:** 6/32 ❌

### Available Mappings ✅

| DB Column | Scraped JSON Field | Value (Example) |
|---|---|---|
| `ISIN_Map` | `_id` | `INF209KB16F2` |
| `amc_name` | `amc_details.name` | Aditya Birla Sun Life AMC Ltd |
| `scheme_name` | `fund_basic_info.fund_name` | Aditya Birla Sun Life Silver ETF Fund of Fund Direct Growth |
| `scheme_name_unique` | `fund_basic_info.fund_name_short` | Aditya Birla Sun Life Silver ETF FoF Fund Direct - Growth |
| `scheme_code` | `fund_identifier.cmots_scheme_code` | 42641 |
| `date_of_inception` | `fund_basic_info.inception_date` | 2022-02-03 |
| `asset_category` | `fund_basic_info.category` | Other |
| `asset_sub_category` | `fund_basic_info.subcategory` | NULL |
| `option_name` | `fund_basic_info.fund_plan` | Growth |
| `plan_name` | `fund_basic_info.scheme_plan` | DIRECT |
| `risk_profile` | `ratings.risk_value` | Very High |
| `risk_rating` | `ratings.risk_code` | 7 |
| `benchmark` | `nav_info.benchmark` | Domestic Price of Silver (based on LBMA Silver da) |
| `nav` | `nav_info.latest_nav` | 41.5759 |
| `nav_date` | `nav_info.nav_date` | 2026-03-10 12:00:02 |
| `fund_size` | `fund_metrics.other_metrics.aum_crores` | 1724.3572005 |
| `fund_manager` | `fund_management.fund_manager.name` | Priya Sridhar |
| `isin_dividend_payout_or_growth` | `fund_identifier.isin` | INF209KB16F2 |
| `bse_code_payout_or_growth` | `fund_identifier.bse_scheme_code` | BS100Y-GR |
| `exit_load_rate` | `fund_metrics.fees_and_charges.exit_load_percent` | 0.5 |
| `exit_load_period_remark` | `fund_metrics.fees_and_charges.exit_load` | Exit load of 0.5% if redeemed within 30 days. |
| `expense_ratio` | `fund_metrics.fees_and_charges.expense_ratio` | 0.65 |
| `objective` | `investment_details.objective` | The investment objective of the scheme is... |
| `riskometer` | `ratings.risk_value` | Very High |
| `vr_rating` | `ratings.value_research_rating` | 0 |

### Missing Data ❌ (Need from other sources)

| DB Column | Status | Notes |
|---|---|---|
| `amc_code` | ❌ MISSING | No AMC code in scraped data |
| `isin_dividend_reinvest` | ❌ MISSING | Alternative ISIN not provided |
| `bse_txn` | ❌ MISSING | BSE transaction flag not available |
| `bse_code_reinvest` | ❌ MISSING | Alternative BSE code not available |
| `exit_load_period` | ⚠️ PARTIAL | Only text available: "0 to 1" - needs parsing |
| `final_benchmark` | ❌ MISSING | Different from `benchmark` - not provided |
| `scheme_doc_url` | ⚠️ PARTIAL | Only AMC website available, not scheme-specific doc URL |

---

## 📊 Table 2: tbl_scheme_level_risk ⚠️ CRITICAL

### Overview
- **Total Columns:** 13 (+ 1 new: `ISIN_Map`)
- **Data Available:** 7/13 ✅
- **Data Missing:** 6/13 ❌❌❌

### Available Mappings ✅

| DB Column | Scraped JSON Field | 1Y | 3Y | 5Y |
|---|---|---|---|---|
| `ISIN_Map` | `_id` | INF209KB16F2 | INF209KB16F2 | INF209KB16F2 |
| `scheme_code` | `fund_identifier.cmots_scheme_code` | 42641 | 42641 | 42641 |
| `range` | Derives from period | 1Y | 3Y | 5Y |
| `annual_sd` | `risk_metrics.fundRiskVolatility.forXYear.standardDeviation` | 49.667 | 35.097 | NULL |
| `sharpe_ratio` | `risk_metrics.fundRiskVolatility.forXYear.sharpeRatio` | 2.214 | 1.303 | NULL |
| `beta` | `risk_metrics.fundRiskVolatility.forXYear.beta` | NULL | NULL | NULL |
| `jensens_alpha` | `risk_metrics.fundRiskVolatility.forXYear.alpha` | NULL | NULL | NULL |
| `r_squared` | `risk_metrics.fundRiskVolatility.forXYear.rSquared` | NULL | NULL | NULL |
| `from_date` | `risk_metrics.fundRiskVolatility.endDate` | 2026-02-10 | 2026-02-10 | 2026-02-10 |

### Missing Data ❌❌❌ (CRITICAL - Need to scrape from additional sources)

| DB Column | Status | What is it? |
|---|---|---|
| `max_draw_down` | ❌ MISSING | Maximum percentage loss from peak to trough |
| `upside_capture` | ❌ MISSING | How much fund captures index upside (%) |
| `downside_capture` | ❌ MISSING | How much fund captures index downside (%) |
| `treynor_ratio` | ❌ MISSING | Excess return per unit of systematic risk |
| `information_ratio` | ❌ MISSING | Excess return vs benchmark per unit of tracking error |
| `sortino_ratio` | ❌ MISSING | Return per unit of downside risk only |

**⚠️ ACTION REQUIRED:** These 6 metrics are NOT in the scraped JSON. You need to:
- Scrape from MorningStar, ValueResearch, or other financial sites, OR
- Calculate them manually, OR
- Leave them as NULL for now

---

## 📊 Table 3: tbl_scheme_sector_holding ✅ COMPLETE

### Overview
- **Total Columns:** 5 (+ 1 new: `ISIN_Map`)
- **Data Available:** 5/5 ✅
- **Data Missing:** 0/5

### Available Mappings ✅

| DB Column | Scraped JSON Field | Example Value |
|---|---|---|
| `ISIN_Map` | `_id` | INF209KB16F2 |
| `scheme_code` | `fund_identifier.cmots_scheme_code` | 42641 |
| `as_on_date` | `sector_allocation[].pmd_portfolio_date` | 2025-08 |
| `sector` | `sector_allocation[].pmd_sector` | Banks, IT - Software, etc. |
| `holding_perc` | `sector_allocation[].pmd_weighting` | 22.39, 9.25, etc. |
| `market_value` | `sector_allocation[].pmd_marketvalue` | 5143.74, 2124.17, etc. |

**✅ STATUS:** All required data is available. Ready to insert.

**Sample Data Ready:**
```
ISIN_Map    scheme_code  as_on_date  sector     holding_perc   market_value
INF209KB16F2  42641      2025-08    Banks      22.39          5143.74
INF209KB16F2  42641      2025-08    IT         9.25           2124.17
INF209KB16F2  42641      2025-08    Autos      6.82           1566.67
... (28 sectors total)
```

---

## 📊 Table 4: tbl_scheme_security_holding

### Overview
- **Total Columns:** 12 (+ 1 new: `ISIN_Map`)
- **Data Available:** 9/12 ✅
- **Data Missing:** 3/12 ❌

### Available Mappings ✅

| DB Column | Scraped JSON Field | Example Value |
|---|---|---|
| `ISIN_Map` | `_id` | INF209KB16F2 |
| `scheme_code` | `fund_identifier.cmots_scheme_code` | 42641 |
| `market_value` | `portfolio.holdings[].marketValue` | 1768.05 |
| `as_on_date` | `portfolio.portfolio_date` | 2025-08 |
| `security` | `portfolio.holdings[].securityName` | ICICI Bank Ltd, HDFC Bank Ltd, etc. |
| `quantity` | `portfolio.holdings[].numberOfShares` | 12648803, 11055796, etc. |
| `holding_perc` | `portfolio.holdings[].weighting` | 7.7, 4.58, etc. |
| `sector` | `portfolio.holdings[].sector` | Banks, IT - Software, etc. |
| `isin_security` | `portfolio.holdings[].isin` | INE090A01021, INE040A01034, etc. |

### Missing Data ❌

| DB Column | Status | Notes |
|---|---|---|
| `coupon` | ❌ MISSING | Interest rate for bonds (not applicable for equity fund) |
| `agency` | ❌ MISSING | Credit rating agency (e.g., CRISIL, ICRA) |
| `rating` | ❌ MISSING | Credit rating (BBB, AA, etc.) |
| `equiv_rating` | ❌ MISSING | Equivalent rating (if rated by different agency) |
| `mkt_cap_category` | ⚠️ PARTIAL | Only available at fund level, not per security |

**✅ STATUS:** Core data available. Missing columns are mostly for bond funds (coupon, rating). This equity fund data can be inserted.

**Sample Data Ready:**
```
ISIN_Map          scheme_code  as_on_date  security          quantity     holding_perc  sector
INF209KB16F2      42641        2025-08    ICICI Bank Ltd    12648803     7.7          Banks
INF209KB16F2      42641        2025-08    HDFC Bank Ltd     11055796     4.58         Banks
INF209KB16F2      42641        2025-08    Infosys Ltd       6229156      3.99         IT
... (52 holdings total)
```

---

## 🎯 Quick Reference: What to Do

### For Table 1 (Basic Details)
✅ **READY to insert** - 26/32 columns available  
⚠️ Gaps are minor (alternate ISIN, AMC code, benchmark variant)

### For Table 2 (Risk Metrics)
❌ **NOT READY** - 6 critical risk metrics missing  
**ACTION REQUIRED:** 
- Option 1: Scrape from additional sources (MorningStar, ValueResearch)
- Option 2: Leave as NULL for now, populate later
- Option 3: Calculate from available data if formula known

### For Table 3 (Sector Holdings)
✅ **READY to insert** - 100% data available  
**27 sectors × 1 fund = 27 rows ready**

### For Table 4 (Security Holdings)
✅ **READY to insert** - Core data available (9/12 columns)  
⚠️ Missing columns mainly for bond funds, not critical for equity  
**52 holdings × 1 fund = 52 rows ready**

---

## 🔄 Data Flow

```
Scraped JSON File
│
├─ fund_identifier → ISIN_Map + scheme_code
├─ fund_basic_info → Table 1 core fields
├─ nav_info → Table 1 nav fields
├─ fund_metrics → Table 1 expense ratio, fund size
├─ ratings → Table 1 risk profile, risk rating
├─ fund_management → Table 1 fund manager
├─ risk_metrics → Table 2 (partial - missing 6 metrics)
├─ sector_allocation → Table 3 ✅ COMPLETE
├─ portfolio.holdings → Table 4 ✅ COMPLETE
└─ [Others: performance, nav_history, aum_history, etc.]
```

---

## 📈 Summary Table

| Component | Status | Ready? | Action |
|---|---|---|---|
| **ISIN_Map Column** | Defined | ✅ | Add to all 4 tables |
| **Table 1** | 26/32 fields mapped | ✅ | Insert with gaps noted |
| **Table 2** | 7/13 fields mapped | ⚠️ | Need 6 risk metrics from elsewhere |
| **Table 3** | 5/5 fields mapped | ✅ | Ready to insert (27 rows) |
| **Table 4** | 9/12 fields mapped | ✅ | Ready to insert (52 rows) |

---

## 🚀 Next Steps

1. **Add `ISIN_Map` column** to all 4 tables as VARCHAR(100)/nvarchar(100)
2. **For Table 1:** Insert data with NULL for missing fields
3. **For Table 2:** 
   - Option A: Insert only available 7 metrics, leave 6 as NULL
   - Option B: Scrape missing metrics from external sources
4. **For Table 3:** Insert all 27 sector rows
5. **For Table 4:** Insert all 52 security rows

---

## 📋 Column Renaming Needed (during INSERT)

When mapping JSON → SQL, rename these fields:

**Table 1:**
```
fund_name → scheme_name
fund_name_short → scheme_name_unique
inception_date → date_of_inception
aum_crores → fund_size
exit_load_percent → exit_load_rate
risk_value → risk_profile / riskometer
```

**Table 2:**
```
standardDeviation → annual_sd
alpha → jensens_alpha
rSquared → r_squared
```

**Table 3:**
```
pmd_portfolio_date → as_on_date
pmd_sector → sector
pmd_weighting → holding_perc
pmd_marketvalue → market_value
```

**Table 4:**
```
portfolio_date → as_on_date
securityName → security
numberOfShares → quantity
weighting → holding_perc
isin → isin_security
```

---

## 📞 Questions to Resolve

1. **Table 1:** Where to get `amc_code` and `final_benchmark`?
2. **Table 2:** How to get the 6 missing risk metrics? Which data source?
3. **Table 4:** Should `coupon`, `rating`, `equiv_rating` be required or optional for equity funds?

