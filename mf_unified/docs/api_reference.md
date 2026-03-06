# API Reference

## Dhan Mutual Fund API

All Dhan endpoints use `POST` method with JSON body.  
**Base URL:** `https://mf-openweb-search.dhan.co`

---

### 1. SearchScript — Fund List (Paginated)

**Endpoint:** `/SearchScript`  
**Purpose:** Get paginated list of ALL mutual funds.

**Payload:**
```json
{
  "entity_id": "Openweb",
  "source": "W",
  "token_id": "9c5688945773312281d7",
  "data": {
    "filedSearch": "",
    "search": "",
    "page": 0,
    "fieldSearchValue": "",
    "filter": {},
    "size": 15,
    "sort": { "dmfm_scheme_3_year_return": "desc" },
    "tags_needed": ""
  }
}
```

**Key response fields per fund:**
- `dmfm_scheme_name` — Full scheme name
- `dmfm_isin_code` — ISIN code (primary identifier)
- `dmfm_bse_scheme_code` — BSE code
- `dmfm_cmots_scheme_code` — CMOTS code
- `dmfm_seo_symbol` — SEO-friendly slug
- `dmfm_scheme_plan` — DIRECT / NORMAL
- `dmfm_latest_nav_value` — Latest NAV
- `dmfm_scheme_aum` — AUM in crores

---

### 2. NewSearchScript — Full Fund Info

**Endpoint:** `/NewSearchScript`  
**Purpose:** Get detailed fund info (REGULAR + DIRECT plans) by ISIN.

**Payload:**
```json
{
  "entity_id": "Openweb",
  "source": "W",
  "token_id": "9c5688945773312281d7",
  "data": {
    "filter": { "dmfm_isin_code": "INF767K01GW5" },
    "sort": { "dmfm_scheme_3_year_return": "desc" }
  }
}
```

---

### 3. RegularReturns — Performance Metrics

**Endpoint:** `/RegularReturns`  
**Purpose:** Get return percentages (1W, 1M, 3M, 6M, 1Y, 3Y, 5Y, max).

**Payload:**
```json
{
  "entity_id": "Openweb",
  "source": "W",
  "token_id": "9c5688945773312281d7",
  "data": { "coCode": "LCIRG1-DGR" }
}
```

**Note:** `coCode` = BSE scheme code

---

### 4. SectorAllocation — Portfolio Holdings

**Endpoint:** `/SectorAllocation`  
**Purpose:** Get portfolio holdings with sector/industry breakdown.

**Payload:**
```json
{
  "entity_id": "DhanWeb",
  "source": "W",
  "token_id": "9c5688945773312281d7",
  "data": { "scheme_isin": "INF767K01GW5" }
}
```

---

### 5. Chart — NAV History

**Endpoint:** `/chart`  
**Purpose:** Get historical NAV data.

**Payload:**
```json
{
  "entity_id": "Openweb",
  "source": "W",
  "data": { "sCode": "15766", "period": "max" }
}
```

**Period options:** `1M`, `3M`, `6M`, `1Y`, `3Y`, `5Y`, `max`

---

### 6. MonthlyReturns

**Endpoint:** `/monthlyreturns`  
**Payload:** `{ "data": { "mf_schcode": "15766" } }`

---

### 7. YearlyReturns

**Endpoint:** `/yearlyreturns`  
**Payload:** `{ "data": { "mf_schcode": "15766" } }`

---

### 8. AumDetails

**Endpoint:** `/getAumDetails`  
**Payload:** `{ "data": { "schemeCode": "15766" } }`

---

### 9. AssetData

**Endpoint:** `/getAssetData`  
**Purpose:** Asset allocation breakdown (equity %, cash %, bond %, etc.).

**Payload:**
```json
{
  "entity_id": "OpenWeb",
  "source": "W",
  "token_id": "9c5688945773312281d7",
  "data": { "scheme_isin": ["INF767K01GW5"] }
}
```

---

### 10. NFODetails

**Endpoint:** `/NFODetails`  
**Purpose:** Get list of currently open NFOs (New Fund Offers).

---

### Dhan Identifier Mapping

| API | Parameter | Source Field |
|---|---|---|
| NewSearchScript | `dmfm_isin_code` | `dmfm_isin_code` |
| RegularReturns | `coCode` | `dmfm_bse_scheme_code` |
| SectorAllocation | `scheme_isin` | `dmfm_isin_code` |
| Chart | `sCode` | `dmfm_cmots_scheme_code` |
| MonthlyReturns | `mf_schcode` | `dmfm_cmots_scheme_code` |
| YearlyReturns | `mf_schcode` | `dmfm_cmots_scheme_code` |
| AumDetails | `schemeCode` | `dmfm_cmots_scheme_code` |
| AssetData | `scheme_isin` | `dmfm_isin_code` |

---

## Morningstar API

All Morningstar endpoints use `GET` method with Bearer token authentication.  
**Base URL:** `https://www.us-api.morningstar.com/sal/sal-service`

### Authentication

**Required Headers:**
```
Authorization: Bearer <token_extracted_via_selenium>
realtime-e: <realtime_e_cookie>
x-sal-contenttype: nNsGdN3REOnPMlKDShOYjlk6VYiEVLSdpfpXAm7o2Tk=
```

**Token Extraction:**
- Uses Selenium to open `https://www.morningstar.in/default.aspx`
- Extracts Bearer token from `localStorage.API_ACCESS_TOKEN`
- Extracts `realtime-e` from cookies
- Auto-refreshes on 401 Unauthorized

---

### Morningstar Endpoints

All endpoints use `{secId}` (fund_code) as identifier.

| # | API Name | Path Template |
|---|---|---|
| 1 | fund_quote | `/fund/v1/intl/data/{secId}/quote` |
| 2 | morningstar_take | `/fund/v1/intl/data/take/{secId}` |
| 3 | performance_graph | `/fund/v1/intl/data/performancegraph/{secId}` |
| 4 | performance_table | `/fund/v1/intl/data/performancetable/{secId}` |
| 5 | asset_allocation | `/fund/v1/allocation/data/assetallocation/{secId}` |
| 6 | people | `/fund/people/data/people/{secId}` |
| 7 | portfolio_holdings | `/fund/portfolio/data/holdings/{secId}` |
| 8 | ownership_zone | `/fund/ownershipzone/v2/data/{secId}` |
| 9 | factor_profile | `/fund/portfolio/data/factorprofile/{secId}` |
| 10 | stock_style | `/fund/portfolio/data/stockintersection/{secId}` |
| 11 | market_cap | `/fund/portfolio/data/marketcap/{secId}` |
| 12 | sector | `/fund/portfolio/data/sector/{secId}` |
| 13 | financial_metrics | `/fund/portfolio/data/financialmetrics/{secId}` |
| 14 | risk_return_summary | `/fund/riskreward/data/riskRewardSummary/{secId}` |
| 15 | risk_volatility | `/fund/riskreward/data/volatility/{secId}` |
| 16 | market_volatility | `/fund/riskreward/data/marketVolatilityMeasures/{secId}` |

---

### Common Query Parameters

```
?languageId=en-IN
&locale=en
&clientId=RSIN_SAL
&benchmarkId=mstarorcat
&component=sal-components-mip-summary
&version=4.81.0
```

---

### API Switches

Each Morningstar API can be enabled/disabled via `.env`:

```
MS_API_FUND_QUOTE=true
MS_API_MORNINGSTAR_TAKE=true
MS_API_PERFORMANCE_GRAPH=true
MS_API_PERFORMANCE_TABLE=true
MS_API_ASSET_ALLOCATION=true
MS_API_PEOPLE=true
MS_API_PORTFOLIO_HOLDINGS=true
MS_API_OWNERSHIP_ZONE=true
MS_API_FACTOR_PROFILE=true
MS_API_STOCK_STYLE=true
MS_API_MARKET_CAP=true
MS_API_SECTOR=true
MS_API_FINANCIAL_METRICS=true
MS_API_RISK_RETURN_SUMMARY=true
MS_API_RISK_VOLATILITY=true
MS_API_MARKET_VOLATILITY=true
```

---

### Rate Limiting & Error Handling

| Status | Behavior |
|---|---|
| **200** | Success — parse JSON |
| **401 Unauthorized** | Auto-refresh token via Selenium |
| **429 Too Many Requests** | Exponential backoff (5s → 10s → 20s) |
| **404 / 500** | Log error, skip fund |
| **Timeout** | Retry up to MAX_RETRIES (default: 3) |

---

## Selenium Scraper (Morningstar Fund List)

**Purpose:** Extract complete fund list from Morningstar India web interface

**Target URL:**  
`https://www.morningstar.in/tools/fundscreener/default.aspx`

**Extraction Strategy:**
1. Click through all fund houses (alphabetically paginated)
2. Wait for lazy-loaded table data
3. Extract fund details from each row:
   - Fund name
   - Fund code (secId)
   - Slug (URL path)
   - Fund house
4. Save to CSV: `data/morningstar_all_funds_selenium.csv`

**CLI Usage:**
```bash
python main.py --scrape                # Full scrape (~15K funds)
python main.py --scrape --start-from 5 # Resume from 5th fund house
```

**Configuration:**
- `MS_SELENIUM_HEADLESS=true` — Run browser headless
- `MS_SELENIUM_PAGE_LOAD_WAIT=5` — Wait time after page load (seconds)
- `MS_SELENIUM_FUND_HOUSE_WAIT=3` — Wait time after clicking fund house
