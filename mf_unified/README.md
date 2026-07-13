# MF Unified Scraper

**Dual-source mutual fund data aggregator** combining Dhan + Morningstar APIs with automatic fallback logic.

---

## Features

- ✅ **Dual Source Support:** Dhan (India) + Morningstar (Global)
- ✅ **Smart Fallback:** Auto-switch sources if data completeness < 60%
- ✅ **MongoDB Storage:** Source-aware upserts (ISIN for Dhan, fund_code for MS)
- ✅ **JSON Export:** Per-fund detailed JSON files
- ✅ **Resume Support:** Skip already-processed funds
- ✅ **Rate Limit Handling:** Auto-retry with exponential backoff
- ✅ **Selenium Integration:** Auto-extract Morningstar auth tokens
- ✅ **Smart Pagination:** Stop fetching when reaching END_INDEX limit

---

## Installation

```bash
# 1. Activate venv
F:/Shubham/checking/.venv/Scripts/Activate.ps1

# 2. Navigate to project
cd mf_unified

# 3. Install dependencies
pip install -r requirements.txt
```

---

## Quick Start

### 1. Test Configuration
```bash
python main.py --dry-run
```
Shows config without making API calls.

### 2. Fetch First 100 Funds (Dhan Only, No Fallback)
```bash
# Edit .env first:
# END_INDEX=100
# FALLBACK_ENABLED=false

python main.py --source dhan --no-fallback
```
**Result:** Fetches ~7 pages (15/page), stops at 100 funds, saves to MongoDB + JSON.

### 3. Use Cached List for Next Run
```bash
python main.py --source dhan --no-fallback --use-cache --start 100 --end 200
```
Skips pagination, uses existing `fund_identifiers.json`.

### 4. Start Scheduler from main.py
```bash
python main.py --schedule
```
Runs the same twice-monthly scheduler loop from the main entry point and keeps health API available on port 8282.

---

## Configuration (.env)

### Key Settings for Limiting Funds

```bash
# ── Stop pagination early ──
END_INDEX=400              # Fetch only up to 400 funds (Dhan stops at page 27)
START_INDEX=0              # Start from index 0

# ── Disable fallback for faster runs ──
FALLBACK_ENABLED=false     # Set to true to enable Morningstar fallback
FALLBACK_THRESHOLD=60      # If data < 60%, try other source

# ── Data Source ──
PRIMARY_SOURCE=dhan        # dhan | morningstar

# ── Output Control ──
SAVE_JSON=true             # Save per-fund JSON files
SAVE_MONGO=true            # Save to MongoDB
```

### MongoDB Settings

```bash
MONGO_URI=mongodb://sa:963852@192.168.102.120
MONGO_DB=mf_database
MONGO_COLLECTION=unified_funds
```

### Dhan Settings

```bash
DHAN_BASE_URL=https://mf-openweb-search.dhan.co
DHAN_PAGE_SIZE=15          # Records per page
DHAN_TOKEN_ID=9c5688945773312281d7
```

### Morningstar Settings

```bash
MS_API_BASE_URL=https://www.us-api.morningstar.com/sal/sal-service
MS_AUTO_REFRESH_TOKEN=false  # Set to true to auto-extract token via Selenium
MS_REQUEST_DELAY=20.0        # Seconds between API calls
```

---

## Usage Examples

### Dhan Examples

#### Basic: Fetch First 400 Funds
```bash
# 1. Edit .env: END_INDEX=400, FALLBACK_ENABLED=false
# 2. Run:
python main.py --source dhan --no-fallback
```

#### Search by Name
```bash
python main.py --search "HDFC" --no-fallback
```

#### Single Fund by ISIN
```bash
python main.py --isin INF767K01GW5 --no-fallback
```

#### Filter by Subcategory
```bash
python main.py --subcategory "Large Cap Fund" --no-fallback
```

#### Custom Range
```bash
python main.py --source dhan --no-fallback --start 100 --end 200
```

#### NFO (New Fund Offers)
```bash
python main.py --nfo --no-fallback
```

#### Peer Comparison
```bash
python main.py --peer "Large & Mid Cap Fund" --no-fallback
```

---

### Morningstar Examples

#### Fetch First 400 Funds from CSV
```bash
# 1. Edit .env: END_INDEX=400
# 2. Ensure CSV exists (or run --scrape first)
# 3. Run:
python main.py --source morningstar
```

#### Scrape Fund List (One-Time Setup)
```bash
python main.py --scrape
```
Saves ~15K funds to `data/morningstar_all_funds_selenium.csv` (takes ~30 mins).

#### Single Fund by secId
```bash
python main.py --source morningstar --fund F00000XXXX
```

#### Resume (Skip Already Saved)
```bash
python main.py --source morningstar --resume
```

#### Filter by Year
```bash
python main.py --source morningstar --filter-year 2026
```

---

### Advanced Examples

#### Use Cache (Skip List Fetch)
```bash
python main.py --use-cache --no-fallback --start 0 --end 100
```

#### List Only (No Detail Scraping)
```bash
python main.py --list-only --no-fallback
```

#### Skip MongoDB
```bash
python main.py --source dhan --no-db --no-fallback
```

#### Dry Run (Test Config)
```bash
python main.py --dry-run
```

---

## Multi-PC Setup (Parallel Processing)

### Step 1: Generate Master List on PC 1
```bash
# PC 1: Fetch list and process 0-500
python main.py --source dhan --no-fallback --start 0 --end 500
```

### Step 2: Copy Identifier File to Other PCs
Copy `data/fund_identifiers.json` from PC 1 to PC 2, PC 3, etc.

### Step 3: Process Different Ranges
```bash
# PC 2: Process 500-1000
python main.py --source dhan --no-fallback --use-cache --start 500 --end 1000

# PC 3: Process 1000-1500
python main.py --source dhan --no-fallback --use-cache --start 1000 --end 1500
```

**⚠️ Important:** Ensure **no range overlap** when using same MongoDB to avoid conflicts.

---

## How the Limit Works

### Before (Without Limit):
```
Fetch page 0 → 15 funds
Fetch page 1 → 15 funds
Fetch page 2 → 15 funds
...
Fetch page 159 → 15 funds  ❌ Fetches 2400 funds, then throws away 2000
─────────────────────────────
Then process funds [0:400]
```

### After (With END_INDEX=400):
```
Fetch page 0 → 15 funds
Fetch page 1 → 15 funds
...
Fetch page 26 → 15 funds (total = 405)
STOP ✓ Reached 400 limit      ✅ Only fetches 27 pages
─────────────────────────────
Then process funds [0:400]
```

**Result:** ~85% faster list fetch!

---

## Output Files

```
mf_unified/
├── data/
│   ├── all_mutual_funds.json              ← Full list from Dhan (limited by END_INDEX)
│   ├── fund_identifiers.json              ← Extracted ISIN codes
│   ├── last_run_summary.json              ← Run statistics
│   ├── morningstar_all_funds_selenium.csv ← Scraped MS list
│   └── funds/
│       ├── HDFC_Balanced_Advantage_Fund.json
│       └── ...
│
└── logs/
    └── 2026-03-06_10-10-00.log            ← Detailed logs
```

---

## Fallback Logic

### When Enabled (FALLBACK_ENABLED=true):

```
┌─────────────────────────┐
│ Fetch from Dhan         │
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│ Data completeness: 45%  │  ← Below 60% threshold
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│ Try Morningstar         │
│ Data completeness: 87%  │  ← Better!
└────────┬────────────────┘
         │
         ▼
┌─────────────────────────┐
│ Use MS data as primary  │
│ Attach Dhan as fallback │
└─────────────────────────┘
```

**Disable with:** `--no-fallback` or `.env` setting.

---

## Troubleshooting

| Issue | Solution |
|---|---|
| **Slow Selenium startup** | Set `MS_AUTO_REFRESH_TOKEN=false` or use `--no-fallback` |
| **Dhan rate limited** | Increase `MIN_DELAY` and `MAX_DELAY` in `.env` |
| **MongoDB connection error** | Verify URI or use `--no-db` flag |
| **MS 401 Unauthorized** | Delete cached token, set `MS_AUTO_REFRESH_TOKEN=true` |
| **Memory issues** | Use `--start`/`--end` to process smaller batches |
| **Still fetching all pages** | Check that END_INDEX is set correctly in `.env` |

---

## CLI Reference

```bash
python main.py [OPTIONS]

Source Control:
  --source {dhan,morningstar}  Override PRIMARY_SOURCE from .env
  --no-fallback                Disable automatic fallback

Range Control:
  --start N                    Start fund index
  --end N                      End fund index
  --limit N                    Limit number of funds (0=all)

Dhan Options:
  --search QUERY               Search funds by name
  --isin CODE                  Single fund by ISIN
  --subcategory NAME           Filter by subcategory
  --nfo                        Fetch NFO details
  --peer NAME                  Peer comparison

Morningstar Options:
  --scrape                     Run Selenium scraper
  --fund CODE                  Single fund by secId
  --filter-year YEAR           Filter by NAV year
  --start-from N               Resume scraper from Nth fund house
  --resume                     Skip already-saved funds

Execution Control:
  --list-only                  Fetch list only, skip details
  --use-cache                  Use cached fund_identifiers.json
  --dry-run                    Show config, no API calls
  --no-db                      Skip MongoDB saving
```

---

## Performance Tips

1. **Set END_INDEX low** → Faster pagination (e.g., `END_INDEX=400`)
2. **Disable fallback** → Skip slow Morningstar startup (`--no-fallback`)
3. **Use cache** → Skip re-fetching list (`--use-cache`)
4. **Process in batches** → `--start 0 --end 100`, then `--start 100 --end 200`
5. **Skip MongoDB on dev** → `--no-db` for faster testing
6. **Increase delays if blocked** → Edit `MIN_DELAY`/`MAX_DELAY`

---

## Documentation

- [Architecture](docs/architecture.md) — System design, fallback logic
- [API Reference](docs/api_reference.md) — All 10 Dhan + 16 MS endpoints
- [Flow](docs/flow.md) — Execution pipeline, error handling

---

## MongoDB Document Structure

### Dhan Fund
```json
{
  "_id": ObjectId("..."),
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
  "fallback_used": false,
  "updated_at": "2026-03-06T10:10:00Z"
}
```

### With Fallback
```json
{
  "source": "dhan",
  "data_completeness_primary": 50.0,
  "fallback_used": true,
  "fallback_data": {
    "source": "morningstar",
    "fund_code": "F00000XXXX",
    "api_data": { ... }
  },
  "data_completeness_fallback": 93.75
}
```

---

## License

Internal use only.

---

## Support

For issues, check `logs/` directory or run with `--dry-run` to validate config.
