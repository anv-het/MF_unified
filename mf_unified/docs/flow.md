# Execution Flow

## Dual-Source Pipeline with Automatic Fallback

```
┌─────────────────────────┐
│   python main.py        │
│   --source dhan         │
│   --start 0 --end 100   │
└────────────┬────────────┘
             │
             ▼
┌─────────────────────────┐
│  Load .env via dotenv   │
│  Parse CLI arguments    │
│  Resolve PRIMARY_SOURCE │
└────────────┬────────────┘
             │
             ▼
┌───────────────────────────────────┐
│  Create Primary Session           │
│  ├─ dhan → Chrome-like headers    │
│  │         warm-up GET to dhan.co │
│  └─ morningstar → Bearer token    │
│                   via Selenium    │
└────────────┬──────────────────────┘
             │
             ▼
┌───────────────────────────────────┐
│  Create Fallback Session          │
│  (if FALLBACK_ENABLED=true)       │
│  ├─ Primary=dhan → Create MS sess │
│  └─ Primary=MS → Create Dhan sess │
└────────────┬──────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│  Fetch Fund List                     │
│  ├─ dhan: POST /SearchScript         │
│  │         paginated (15/page)       │
│  │         save all_mutual_funds.json│
│  │         extract identifiers       │
│  │                                   │
│  └─ morningstar: Load from CSV       │
│      (pre-scraped via Selenium)      │
│      or --scrape for fresh list      │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│  Fund Processing Loop                │
│  funds[START:END] with range control │
│                                      │
│  ╔════════════════════════════════╗  │
│  ║  For each fund:                ║  │
│  ╚════════════════════════════════╝  │
│                                      │
│  ┌────────────────────────────────┐  │
│  │ 1. Fetch from PRIMARY source   │  │
│  │    ├─ Dhan: 8 endpoints        │  │
│  │    │   (search, returns, chart,│  │
│  │    │    sector, AUM, etc.)     │  │
│  │    │   Delay 0.5-1.5s between  │  │
│  │    │                           │  │
│  │    └─ Morningstar: 16 APIs     │  │
│  │        (quote, performance,    │  │
│  │         holdings, risk, etc.)  │  │
│  │        Delay 20s between calls │  │
│  └────────────┬───────────────────┘  │
│               │                      │
│  ┌────────────▼───────────────────┐  │
│  │ 2. Compute completeness %      │  │
│  │    Dhan: 8 APIs filled / 8     │  │
│  │    MS: APIs ok / APIs called   │  │
│  └────────────┬───────────────────┘  │
│               │                      │
│         ┌─────▼──────┐               │
│         │ >= 60% ?   │               │
│         └──┬─────┬───┘               │
│        YES │     │ NO                │
│            │     │                   │
│            │     ▼                   │
│            │  ┌────────────────────┐ │
│            │  │ 3. Try FALLBACK    │ │
│            │  │    source (if en-  │ │
│            │  │    abled)          │ │
│            │  └────────┬───────────┘ │
│            │           │             │
│            │  ┌────────▼───────────┐ │
│            │  │ 4. Compare both    │ │
│            │  │    completeness %  │ │
│            │  └────────┬───────────┘ │
│            │           │             │
│            │  ┌────────▼───────────┐ │
│            │  │ 5. Use BETTER one  │ │
│            │  │    Attach other as │ │
│            │  │    fallback_data   │ │
│            │  └────────┬───────────┘ │
│            │           │             │
│            └───────────┼─────────────┘
│                        │
│  ┌─────────────────────▼──────────┐  │
│  │ 6. Save Results                │  │
│  │    ├─ JSON (if enabled)        │  │
│  │    │   funds/<name>.json       │  │
│  │    │                           │  │
│  │    └─ MongoDB (if enabled)     │  │
│  │        Upsert with source-     │  │
│  │        aware key (isin/code)   │  │
│  └────────────┬───────────────────┘  │
│               │                      │
│  ┌────────────▼───────────────────┐  │
│  │ 7. Random Delay                │  │
│  │    (MIN_DELAY–MAX_DELAY)       │  │
│  │    Default: 2-6 seconds        │  │
│  └────────────┬───────────────────┘  │
│               │                      │
│               ▼                      │
│     ───── Next Fund ─────            │
│                                      │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│  Summary & Cleanup                   │
│  ▸ Print counts (success/fail/       │
│    fallback/switched)                │
│  ▸ Save last_run_summary.json        │
│  ▸ Close primary session             │
│  ▸ Close fallback session            │
│  ▸ Close MongoDB connection          │
└──────────────────────────────────────┘
```

---

## CLI Usage Modes

### 1. Full Scrape (Primary Source Only)
```bash
python main.py
```
Uses `PRIMARY_SOURCE` from `.env`, processes all funds.

---

### 2. Source Override
```bash
python main.py --source dhan
python main.py --source morningstar
```
Override primary source for this run.

---

### 3. Range Control (Dhan)
```bash
python main.py --source dhan --start 0 --end 100
```
Process funds 0–100 from Dhan paginated list.

---

### 4. Limit (Morningstar)
```bash
python main.py --source morningstar --limit 50
```
Process first 50 funds from Morningstar CSV.

---

### 5. Search & Scrape (Dhan)
```bash
python main.py --search "HDFC"
```
Search for funds matching "HDFC", then scrape details.

---

### 6. Single Fund by ISIN (Dhan)
```bash
python main.py --isin INF767K01GW5
```

---

### 7. Subcategory Filter (Dhan)
```bash
python main.py --subcategory "Large Cap Fund"
```

---

### 8. NFO Details (Dhan)
```bash
python main.py --nfo
```

---

### 9. Peer Comparison (Dhan)
```bash
python main.py --peer "Large & Mid Cap Fund"
```

---

### 10. Selenium Scraper (Morningstar)
```bash
python main.py --scrape
python main.py --scrape --start-from 5  # Resume from 5th fund house
```

---

### 11. List Only (No Detail Scraping)
```bash
python main.py --list-only
```
Fetches fund list, saves master JSON, skips detail scraping.

---

### 12. Use Cached List
```bash
python main.py --use-cache
```
Skips list fetch, uses existing `fund_identifiers.json`.

---

### 13. Dry Run
```bash
python main.py --dry-run
```
Prints config summary, validates setup, no API calls.

---

### 14. Disable Database
```bash
python main.py --no-db
```
Skip MongoDB even if `SAVE_MONGO=true`.

---

### 15. Disable Fallback
```bash
python main.py --no-fallback
```
Force single-source mode (no automatic fallback).

---

## Delay Strategy

| Stage | Delay | Purpose |
|---|---|---|
| **Dhan: Between list pages** | 1–3 sec | Pagination throttle |
| **Dhan: Between APIs within fund** | 0.5–1.5 sec | Per-endpoint throttle |
| **MS: Between APIs within fund** | 20 sec (configurable) | Rate limit compliance |
| **Between funds** | MIN_DELAY–MAX_DELAY (2–6s) | Primary anti-blocking |
| **Batch delay** | 600s after 100 funds (MS) | Long-running batch throttle |

---

## Fallback Decision Flow

```
┌─────────────────────────────┐
│ Primary fetch complete      │
└──────────┬──────────────────┘
           │
           ▼
┌─────────────────────────────┐
│ Calculate completeness:     │
│  - Dhan: filled APIs / 8    │
│  - MS: success APIs / total │
└──────────┬──────────────────┘
           │
     ┌─────▼──────┐
     │ >= THRESH? │ (default: 60%)
     └─────┬──────┘
      YES  │  NO
           │  │
           │  ▼
           │ ┌──────────────────────┐
           │ │ FALLBACK_ENABLED?    │
           │ └─────┬─────────┬──────┘
           │  YES  │         │ NO
           │       │         │
           │       ▼         ▼
           │  ┌─────────┐ ┌──────────────┐
           │  │ Fetch   │ │ Use primary  │
           │  │ fallback│ │ data as-is   │
           │  └────┬────┘ └──────────────┘
           │       │
           │       ▼
           │  ┌─────────────────────┐
           │  │ Compare:            │
           │  │  primary_pct vs     │
           │  │  fallback_pct       │
           │  └────┬────────────────┘
           │       │
           │       ▼
           │  ┌─────────────────────┐
           │  │ Use higher %        │
           │  │ Attach other under  │
           │  │ "fallback_data" key │
           │  │ Set fallback_used   │
           │  └────┬────────────────┘
           │       │
           └───────┼─────────────────┐
                   │                 │
                   ▼                 ▼
            ┌──────────────────────────┐
            │ Save merged result       │
            │ (JSON + MongoDB)         │
            └──────────────────────────┘
```

**Key Metadata Added:**
- `data_completeness_primary`: Float (0–100)
- `data_completeness_fallback`: Float (0–100) if fallback triggered
- `fallback_used`: Boolean
- `fallback_data`: Dict with other source's full response

---

## Error Handling

| Error Type | Behavior |
|---|---|
| **Session HTTP error** | Retry 3x with exponential backoff |
| **Per-fund failure** | Log error, continue to next fund |
| **Token expired (MS 401)** | Auto-refresh via Selenium, retry |
| **Rate limit (MS 429)** | Exponential backoff (5s → 10s → 20s) |
| **Selenium timeout** | Retry page load 3x, then skip |
| **MongoDB connection fail** | Log warning, continue without DB |
| **Ctrl+C interrupt** | Graceful cleanup (sessions, DB, summary) |

---

## Resumption Strategies

### Dhan
```bash
python main.py --source dhan --start 100 --end 200  # Continue from index 100
```

### Morningstar
```bash
python main.py --source morningstar --resume  # Skip already-saved funds
python main.py --scrape --start-from 10       # Resume scraper from 10th fund house
```

---

## Output Files

| File | Description |
|---|---|
| `data/all_mutual_funds.json` | Full list from source (Dhan only) |
| `data/fund_identifiers.json` | Extracted ISIN/codes for batch processing |
| `data/morningstar_all_funds_selenium.csv` | Scraped Morningstar fund list |
| `data/funds/<name>.json` | Per-fund detail (if SAVE_JSON=true) |
| `data/last_run_summary.json` | Run statistics (counts, timing, errors) |
| `logs/<date>_<time>.log` | Dated log file with all events |

---

## MongoDB Document Structure

### Dhan Source
```json
{
  "_id": ObjectId("..."),
  "source": "dhan",
  "isin_code": "INF767K01GW5",
  "scheme_name": "HDFC Balanced Advantage Fund",
  "search_data": { /* NewSearchScript response */ },
  "regular_returns": { /* RegularReturns response */ },
  "sector_allocation": { /* SectorAllocation response */ },
  "chart": { /* Chart response */ },
  "monthly_returns": { /* MonthlyReturns response */ },
  "yearly_returns": { /* YearlyReturns response */ },
  "aum_details": { /* AumDetails response */ },
  "asset_data": { /* AssetData response */ },
  "data_completeness_primary": 87.5,
  "fallback_used": false,
  "updated_at": "2026-03-06T14:27:42Z"
}
```

### Morningstar Source
```json
{
  "_id": ObjectId("..."),
  "source": "morningstar",
  "fund_code": "F00000XXXX",
  "fund_name": "Aditya Birla Sun Life Tax Relief 96 Growth",
  "slug": "/funds/.../.../.../.aspx",
  "fund_house": "Aditya Birla Sun Life Mutual Fund",
  "api_data": {
    "fund_quote": { /* quote data */ },
    "performance_graph": { /* graph data */ },
    /* ... other enabled APIs ... */
  },
  "api_errors": {
    "ownership_zone": "404: Not Found"
  },
  "data_completeness_primary": 93.75,
  "fallback_used": false,
  "updated_at": "2026-03-06T14:27:42Z"
}
```

### With Fallback
```json
{
  "source": "dhan",
  "isin_code": "INF767K01GW5",
  "data_completeness_primary": 50.0,
  "fallback_used": true,
  "fallback_data": {
    "source": "morningstar",
    "fund_code": "F00000XXXX",
    "api_data": { /* ... */ }
  },
  "data_completeness_fallback": 87.5
}
```
