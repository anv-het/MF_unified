# API Reference

All endpoints use `POST` method with JSON body.  
Base URL: `https://mf-openweb-search.dhan.co`

---

## 1. SearchScript — Fund List (Paginated)

**Endpoint:** `/SearchScript`  
**Purpose:** Get paginated list of ALL mutual funds.

**Payload:**
```json
{
  "entity_id": "Openweb",
  "source": "W",
  "token_id": "<token>",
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

## 2. NewSearchScript — Full Fund Info

**Endpoint:** `/NewSearchScript`  
**Purpose:** Get detailed fund info (REGULAR + DIRECT plans) by ISIN.

**Payload:**
```json
{
  "entity_id": "Openweb",
  "source": "W",
  "token_id": "<token>",
  "data": {
    "filedSearch": "",
    "search": "",
    "page": 0,
    "fieldSearchValue": "",
    "filter": { "dmfm_isin_code": "INF767K01GW5" },
    "sort": { "dmfm_scheme_3_year_return": "desc" },
    "tags_needed": ""
  }
}
```

**Response:** `data[0].REGULAR` and `data[0].DIRECT` objects with 100+ fields each.

---

## 3. RegularReturns

**Endpoint:** `/RegularReturns`  
**Purpose:** Get return percentages for a fund (1W, 1M, 3M, 6M, 1Y, 3Y, 5Y, max).

**Payload:**
```json
{
  "entity_id": "Openweb",
  "source": "W",
  "token_id": "<token>",
  "iv": "",
  "data": { "coCode": "LCIRG1-DGR" },
  "aes_key": "",
  "ip": ""
}
```

**Note:** `coCode` = BSE scheme code (`dmfm_bse_scheme_code`).

---

## 4. SectorAllocation

**Endpoint:** `/SectorAllocation`  
**Purpose:** Get portfolio holdings with sector/industry breakdown.

**Payload:**
```json
{
  "entity_id": "DhanWeb",
  "source": "W",
  "token_id": "<token>",
  "data": { "scheme_isin": "INF767K01GW5" }
}
```

**Key fields per holding:**
- `pmd_name` — Stock name
- `pmd_weighting` — Portfolio weight %
- `pmd_sector` / `pmd_globalsector` — Sector
- `pmd_globalindustry` — Industry
- `pmd_holdingytdreturn` — YTD return %
- `pmd_marketvalue` — Market value

---

## 5. Chart (NAV History)

**Endpoint:** `/chart`  
**Purpose:** Get historical NAV data.

**Payload:**
```json
{
  "entity_id": "Openweb",
  "source": "W",
  "data": { "client_id": "", "sCode": "15766", "period": "max" },
  "aes_key": "",
  "ip": ""
}
```

**Note:** `sCode` = CMOTS scheme code (`dmfm_cmots_scheme_code`).  
**Period options:** `1M`, `3M`, `6M`, `1Y`, `3Y`, `5Y`, `max`

**Response arrays:**
- `d` — Dates
- `n` — NAV values
- `diff` — Daily differences
- `cgpa` — CAGR values

---

## 6. Monthly Returns

**Endpoint:** `/monthlyreturns`  
**Purpose:** Month-by-month returns broken by year.

**Payload:**
```json
{ "data": { "mf_schcode": "15766" } }
```

**Response structure:** `data[0]["2023"]["June"] = { open_navrs, close_navrs, change, ... }`

---

## 7. Yearly Returns

**Endpoint:** `/yearlyreturns`  
**Purpose:** Year-on-year returns.

**Payload:**
```json
{ "data": { "mf_schcode": "15766" } }
```

**Response structure:** `data[0]["2023"] = { open_navrs, close_navrs, change, ... }`

---

## 8. AUM Details

**Endpoint:** `/getAumDetails`  
**Purpose:** Historical AUM data (monthly).

**Payload:**
```json
{
  "token_id": "",
  "data": { "schemeCode": "15766" },
  "source": "W",
  "entity_id": "dhanMF"
}
```

---

## 9. Asset Data

**Endpoint:** `/getAssetData`  
**Purpose:** Asset allocation breakdown (equity %, cash %, bond %, etc.).

**Payload:**
```json
{
  "entity_id": "OpenWeb",
  "source": "W",
  "token_id": "<token>",
  "iv": "",
  "data": { "scheme_isin": ["INF767K01GW5"] }
}
```

---

## 10. NFO Details

**Endpoint:** `/NFODetails`  
**Purpose:** Get list of currently open NFOs (New Fund Offers).

**Payload:**
```json
{
  "entity_id": "Openweb",
  "source": "W",
  "token_id": "<token>",
  "data": {}
}
```

---

## 11. Peer Comparison (SearchScript with filter)

**Endpoint:** `/SearchScript`  
**Purpose:** Get all funds in a specific subcategory for comparison.

**Payload:**
```json
{
  "entity_id": "Dhanweb",
  "source": "W",
  "data": {
    "filedSearch": "",
    "search": "",
    "page": 0,
    "fieldSearchValue": "",
    "filter": { "dmfm_subcategory_name": "Large & Mid Cap Fund" },
    "size": "1500",
    "sort": { "dmfm_scheme_aum": "desc" },
    "tags_needed": ""
  }
}
```

---

## Identifier Mapping

| API | Key Parameter | Source Field |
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

## Required Headers

All requests must include Chrome-like headers:
```
Accept: */*
Content-Type: application/json; charset=UTF-8
Origin: https://dhan.co
Referer: https://dhan.co/
User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ...
Sec-Fetch-Mode: cors
Sec-Fetch-Site: same-site
```
