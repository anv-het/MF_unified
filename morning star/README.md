# Morningstar Fund Parser

## Overview

Complete pipeline to scrape and fetch detailed mutual fund data from Morningstar India.

**Flow:**
1. **Selenium Scraper** — Extracts all fund names, codes, and URLs from Morningstar India
2. **API Caller** — Calls 16 Morningstar APIs per fund using the scraped codes
3. **JSON Output** — Saves structured data per fund + combined file
4. **Database** — Optionally stores all data in SQLite/PostgreSQL/MySQL

## Project Structure

```
morning star/
├── main.py                  # Entry point — orchestrates the full pipeline
├── .env                     # Configuration (API switches, auth, DB settings)
├── requirements.txt         # Python dependencies
├── .gitignore
│
├── utils/
│   ├── config.py            # Loads .env, exposes typed config variables
│   ├── session.py           # Creates requests.Session with auth headers
│   └── logger.py            # Logging setup (console + file)
│
├── api/
│   ├── endpoints.py         # All 16 API endpoint definitions + URL builders
│   └── caller.py            # Fetches data from APIs, saves JSON
│
├── scraper/
│   └── fund_scraper.py      # Selenium scraper + CSV loader
│
├── db/
│   └── database.py          # SQLite/PostgreSQL/MySQL storage manager
│
├── output/                  # Generated output directory
│   ├── funds/               # Individual fund JSON files
│   ├── morningstar_all_funds_data.json
│   ├── morningstar_funds.db # SQLite database (if enabled)
│   └── morningstar_parser.log
│
├── selenium_scraper.py      # Original standalone scraper (legacy)
└── morningstar_all_funds_selenium.csv
```

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure .env

You have **two authentication modes**:

#### Option A: AUTO-REFRESH MODE (Recommended) ✨

Tokens are automatically extracted from browser and refreshed when they expire.

```env
# Just enable auto-refresh — that's it!
AUTO_REFRESH_TOKEN=true

# Toggle APIs
API_FUND_QUOTE=true
API_MORNINGSTAR_TAKE=true
...
```

**How it works:**
- First run launches a Selenium browser session
- Captures authentication headers from network traffic
- Automatically refreshes every ~1 hour when tokens expire
- **No manual token copying needed!**

#### Option B: Manual Mode

Extract tokens manually from browser (for advanced users).

```env
AUTO_REFRESH_TOKEN=false

# Get these from browser dev tools (see guide below)
API_BEARER_TOKEN=Bearer eyJhbGci...
API_REALTIME_E=ew0KICAiYWxnIjog...

# Toggle APIs
API_FUND_QUOTE=true
...
```

**Manual Token Extraction:**
1. Visit https://www.morningstar.in
2. Open Dev Tools (F12) → Network tab
3. Filter: `us-api.morningstar.com`
4. Click any API request → Headers tab
5. Copy `Authorization:` header value → paste to `API_BEARER_TOKEN`
6. Copy `x-api-realtime-e:` header value → paste to `API_REALTIME_E`

### 3. Run

```bash
# Use existing CSV, fetch all enabled APIs
python main.py

# Run Selenium scraper first for fresh fund list
python main.py --scrape

# Process only first 5 funds (testing)
python main.py --limit 5

# Process a single fund
python main.py --fund F0GBR06S60

# Dry run — show what would happen
python main.py --dry-run

# Skip DB even if enabled
python main.py --no-db
```

## API Endpoints (16)

| # | .env Switch | Description |
|---|------------|-------------|
| 1 | `API_FUND_QUOTE` | NAV, ratings, expense ratio, basic info |
| 2 | `API_MORNINGSTAR_TAKE` | Analyst commentary, pillar ratings |
| 3 | `API_PERFORMANCE_GRAPH` | Growth of 10K chart data |
| 4 | `API_PERFORMANCE_TABLE` | Trailing/calendar year returns |
| 5 | `API_ASSET_ALLOCATION` | Equity/bond/cash breakdown |
| 6 | `API_PEOPLE` | Fund managers, tenure |
| 7 | `API_PORTFOLIO_HOLDINGS` | Top 100 holdings with weights |
| 8 | `API_OWNERSHIP_ZONE` | Style box zone data |
| 9 | `API_FACTOR_PROFILE` | Style/yield/momentum/quality factors |
| 10 | `API_STOCK_STYLE` | Value/blend/growth style box |
| 11 | `API_MARKET_CAP` | Giant/large/medium/small/micro |
| 12 | `API_SECTOR` | Cyclical/sensitive/defensive sectors |
| 13 | `API_FINANCIAL_METRICS` | P/E, P/B, P/S, dividend yield |
| 14 | `API_RISK_RETURN_SUMMARY` | Risk/return vs category (3/5/10yr) |
| 15 | `API_RISK_VOLATILITY` | Alpha, beta, Sharpe, std dev |
| 16 | `API_MARKET_VOLATILITY` | Upside/downside capture, batting avg |

## Output JSON Structure

Each fund JSON file (`output/funds/{FUND_CODE}.json`):

```json
{
  "fund_name": "Aditya Birla Sun Life Large & Mid Cap Fund Growth",
  "fund_code": "F0GBR06S60",
  "sec_id": "F0GBR06S60",
  "slug": "aditya-birla-sun-life-large-mid-cap-fund-growth",
  "fund_house": "Aditya Birla Sun Life AMC Ltd",
  "api_data": {
    "fund_quote": { ... },
    "morningstar_take": { ... },
    "performance_table": { ... },
    "portfolio_holdings": { ... }
  },
  "api_errors": {}
}
```

## Notes

- **Auto-Refresh (Recommended)**: Set `AUTO_REFRESH_TOKEN=true` and tokens are automatically extracted and refreshed every hour
- **Manual Mode**: Tokens expire after ~1 hour. You'll get 401 errors when expired — extract fresh tokens from browser
- **Rate Limiting**: `REQUEST_DELAY` (default 1s) adds delay between API calls
- **~467 funds**: At 16 APIs each with 1s delay, full processing takes ~2+ hours
- **Resume**: Individual fund JSONs are saved as they complete — safe to interrupt and restart

## Legal Notice

- Use responsibly and for personal/educational use only
- Respect rate limits and add appropriate delays
- Don't overload servers
