# Architecture

## High-Level Design

```
┌──────────────────────────────────────────────────────────────────────┐
│                          main.py                                     │
│   CLI entry point — parses args, orchestrates dual-source pipeline   │
│   Supports: --source dhan|morningstar, fallback logic, MongoDB       │
└───────────────┬──────────────────────────────────────────────────────┘
                │
        ┌───────▼────────┐
        │  config/       │
        │  settings.py   │  ← Loads .env, exposes typed constants
        └───────┬────────┘    (Dhan + Morningstar settings combined)
                │
    ┌───────────┼───────────────────────────┐
    │           │                           │
┌───▼───┐  ┌───▼────────┐           ┌──────▼──────┐
│  api/  │  │ services/  │           │   utils/    │
└───┬────┘  └─────┬──────┘           └──────┬──────┘
    │             │                          │
    │             │                          ├─ logger.py     (dated log files)
    │             │                          ├─ delay.py      (random sleep)
    │             │                          └─ helpers.py    (sanitize, json io)
    │             │
    │             ├─ fund_processor.py   (dual-source orchestrator + fallback)
    │             ├─ json_saver.py       (write JSON files)
    │             └─ mongo_service.py    (MongoDB upsert with source-aware keys)
    │
    ├─ dhan/
    │  ├─ session_manager.py   (Chrome-like Session, retries)
    │  ├─ fund_list_api.py     (paginated fund list, search, NFO)
    │  └─ fund_detail_api.py   (per-fund 8 endpoints)
    │
    └─ morningstar/
       ├─ auth.py              (Selenium token extraction)
       ├─ session_manager.py   (Bearer auth + auto-refresh)
       ├─ endpoints.py         (16 API endpoint definitions)
       ├─ caller.py            (orchestrate all enabled APIs)
       └─ fund_scraper.py      (Selenium scraper for fund list)
```

---

## Module Responsibilities

| Module | Responsibility |
|---|---|
| **config/settings.py** | Loads `.env`, exports typed constants (PRIMARY_SOURCE, FALLBACK_*, Dhan/MS URLs, switches) |
| **api/dhan/session_manager.py** | Creates `requests.Session` with Chrome headers, retry logic, warm-up |
| **api/dhan/fund_list_api.py** | Paginates `SearchScript` to get all MF records, search, NFO |
| **api/dhan/fund_detail_api.py** | Hits 8 endpoints per fund (returns, chart, AUM, sector, etc.) |
| **api/morningstar/auth.py** | Extracts Bearer token + realtime-e via Selenium from browser session |
| **api/morningstar/session_manager.py** | Creates session with auth headers, auto-refresh on 401, rate-limit handling |
| **api/morningstar/endpoints.py** | Defines 16 API endpoints with URL builders and params |
| **api/morningstar/caller.py** | Fetches all enabled MS APIs for a fund, returns merged dict |
| **api/morningstar/fund_scraper.py** | Selenium scraper for ~15K funds from Morningstar India |
| **services/fund_processor.py** | Dual-source orchestrator with completeness check + automatic fallback |
| **services/json_saver.py** | Writes master list + per-fund JSON files |
| **services/mongo_service.py** | MongoDB upsert with source-aware unique key selection (isin/fund_code) |
| **utils/logger.py** | Console + date-stamped file logging |
| **utils/delay.py** | Configurable random sleep |
| **utils/helpers.py** | File sanitization, JSON I/O, safe dict traversal |
| **main.py** | CLI args (21 flags), dual-source session management, pipeline orchestration |

---

## Directory Layout

```
mf_unified/
├── main.py                     # Entry point with dual-source support
├── .env                        # Configuration (PRIMARY_SOURCE, FALLBACK_*, DHAN_*, MS_*)
├── requirements.txt            # Dependencies (requests, pymongo, selenium, python-dotenv)
│
├── config/
│   └── settings.py             # Env-based config loader (Dhan + Morningstar)
│
├── api/
│   ├── dhan/
│   │   ├── session_manager.py  # Dhan session with Chrome headers
│   │   ├── fund_list_api.py    # Paginated list, search, NFO, peer comparison
│   │   └── fund_detail_api.py  # 8 endpoints per fund
│   │
│   └── morningstar/
│       ├── auth.py             # Token extraction via Selenium
│       ├── session_manager.py  # Bearer auth + auto-refresh
│       ├── endpoints.py        # 16 API definitions
│       ├── caller.py           # Fetch all enabled APIs
│       └── fund_scraper.py     # Selenium scraper for fund list
│
├── services/
│   ├── fund_processor.py       # Dual-source orchestrator with fallback logic
│   ├── json_saver.py           # JSON file writer
│   └── mongo_service.py        # MongoDB integration (source-aware)
│
├── utils/
│   ├── logger.py               # Logging setup
│   ├── delay.py                # Random delay
│   └── helpers.py              # Sanitization, JSON I/O
│
├── data/                       # Generated JSON output
│   ├── all_mutual_funds.json
│   ├── fund_identifiers.json
│   ├── last_run_summary.json
│   ├── morningstar_all_funds_selenium.csv
│   └── funds/
│       ├── Fund_Name_1.json
│       └── Fund_Name_2.json
│
├── logs/                       # Date-stamped log files
└── docs/                       # Documentation
    ├── architecture.md
    ├── api_reference.md
    └── flow.md
```

---

## Source Switching Architecture

### Primary Source Selection
- **Environment variable:** `PRIMARY_SOURCE=dhan` or `morningstar`
- **CLI override:** `--source dhan|morningstar`
- **Default:** `dhan` if not specified

### Fallback Logic

```
┌─────────────────────────────┐
│ Fetch fund from PRIMARY     │
└──────────┬──────────────────┘
           │
           ▼
┌─────────────────────────────┐
│ Compute data completeness   │
│ (% of expected fields filled)│
└──────────┬──────────────────┘
           │
           ▼
     ┌────────────┐
     │ >= 60% ?   │ (configurable via FALLBACK_THRESHOLD)
     └─────┬──────┘
      Yes  │  No
           │  │
           │  ▼
           │ ┌──────────────────────────┐
           │ │ Fetch from OTHER source  │
           │ └──────────┬───────────────┘
           │            │
           │            ▼
           │ ┌──────────────────────────┐
           │ │ Compare completeness     │
           │ └──────────┬───────────────┘
           │            │
           │            ▼
           │ ┌──────────────────────────┐
           │ │ Use BETTER source        │
           │ │ Attach other as nested   │
           │ └──────────┬───────────────┘
           │            │
           ▼            ▼
         ┌──────────────────┐
         │ Save merged data │
         └──────────────────┘
```

**Key Features:**
- Completeness threshold: `FALLBACK_THRESHOLD=60` (default)
- Disable fallback: `FALLBACK_ENABLED=false` or `--no-fallback`
- Nested data: Fallback source data stored under `fallback_data` key
- Metadata: `data_completeness_primary`, `data_completeness_fallback`, `fallback_used`

---

## MongoDB Storage Strategy

### Source-Aware Unique Keys
- **Dhan:** Uses `isin_code` as unique identifier
- **Morningstar:** Uses `fund_code` (secId) as unique identifier
- **Upsert logic:** Automatically selects correct key based on `source` field

### Document Structure
```json
{
  "_id": "ObjectId(...)",
  "source": "dhan",
  "isin_code": "INF767K01GW5",
  "scheme_name": "HDFC Balanced Advantage Fund",
  "search_data": { ... },
  "regular_returns": { ... },
  "sector_allocation": { ... },
  "chart": { ... },
  "monthly_returns": { ... },
  "yearly_returns": { ... },
  "aum_details": { ... },
  "asset_data": { ... },
  "data_completeness_primary": 87.5,
  "fallback_used": true,
  "fallback_data": {
    "source": "morningstar",
    "fund_code": "F00000XXXX",
    "api_data": { ... }
  },
  "data_completeness_fallback": 93.75,
  "updated_at": "2026-03-06T14:27:42Z"
}
```

---

## Error Handling & Resilience

| Layer | Strategy |
|---|---|
| **Session retries** | 3 attempts per request with exponential backoff |
| **Per-fund try/catch** | Failure on one fund doesn't stop the loop |
| **Fallback on low completeness** | Auto-switch to other source if data < threshold |
| **Token auto-refresh** | Morningstar 401 triggers Selenium token re-extraction |
| **Rate limit handling** | 429 → exponential backoff with jitter |
| **Graceful Ctrl+C** | Cleanup (close sessions, MongoDB) on interrupt |
| **Progress tracking** | Logs + summary JSON with success/fail/fallback counts |
