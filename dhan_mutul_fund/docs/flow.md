# Execution Flow

## Step-by-Step Pipeline

```
┌─────────────────────────┐
│     python main.py      │
│   (or with --start/end) │
└────────────┬────────────┘
             │
             ▼
┌─────────────────────────┐
│  Load .env via dotenv   │
│  Parse CLI arguments    │
└────────────┬────────────┘
             │
             ▼
┌─────────────────────────┐
│  Create Chrome Session  │
│  ▸ Set realistic headers│
│  ▸ Warm-up GET to       │
│    dhan.co (get cookies)│
└────────────┬────────────┘
             │
             ▼
┌──────────────────────────────┐
│  Fetch ALL Funds (paginated) │
│  ▸ POST /SearchScript        │
│  ▸ page=0, page=1 ...       │
│  ▸ 15 records per page       │
│  ▸ Delay between pages       │
│  ▸ Merge into all_funds[]    │
└────────────┬─────────────────┘
             │
             ▼
┌──────────────────────────────┐
│  Save Master List            │
│  ▸ all_mutual_funds.json     │
│  Extract Identifiers         │
│  ▸ isin_code, bse_code, etc. │
│  ▸ fund_identifiers.json     │
└────────────┬─────────────────┘
             │
             ▼
┌──────────────────────────────┐
│  Fund Processing Loop        │
│  funds[START_INDEX:END_INDEX]│
│                              │
│  For each fund:              │
│  ┌───────────────────────┐   │
│  │ Build payload with    │   │
│  │ isin / bse / cmots    │   │
│  └──────────┬────────────┘   │
│             │                │
│  ┌──────────▼────────────┐   │
│  │ Fetch 8 API endpoints:│   │
│  │  1. NewSearchScript   │   │
│  │  2. RegularReturns    │   │
│  │  3. SectorAllocation  │   │
│  │  4. Chart (NAV)       │   │
│  │  5. MonthlyReturns    │   │
│  │  6. YearlyReturns     │   │
│  │  7. AumDetails        │   │
│  │  8. AssetData         │   │
│  │  (delay between each) │   │
│  └──────────┬────────────┘   │
│             │                │
│  ┌──────────▼────────────┐   │
│  │ Save JSON (if enabled)│   │
│  │ Save Mongo (if on)    │   │
│  └──────────┬────────────┘   │
│             │                │
│  ┌──────────▼────────────┐   │
│  │ Random delay          │   │
│  │ (MIN_DELAY–MAX_DELAY) │   │
│  └──────────┬────────────┘   │
│             │                │
│             ▼                │
│  ─── Next Fund ───           │
└────────────┬─────────────────┘
             │
             ▼
┌──────────────────────────────┐
│  Summary & Cleanup           │
│  ▸ Print success/fail counts │
│  ▸ Save last_run_summary.json│
│  ▸ Close session             │
│  ▸ Close MongoDB connection  │
└──────────────────────────────┘
```

---

## CLI Options

| Flag | Description | Default |
|---|---|---|
| `--start N` | Override START_INDEX from .env | .env value |
| `--end N` | Override END_INDEX from .env | .env value |
| `--list-only` | Only fetch + save master fund list | False |
| `--use-cache` | Skip re-fetching; use `fund_identifiers.json` | False |

---

## Delay Strategy

| Where | Delay Range | Purpose |
|---|---|---|
| Between list pages | 1–3 sec | Pagination throttle |
| Between each API within a fund | 0.5–1.5 sec | Per-endpoint throttle |
| Between funds | MIN_DELAY–MAX_DELAY (env) | Primary anti-blocking |

---

## Error Handling

- **Session retries**: 3 attempts per request with timeout
- **Per-fund try/catch**: Failure on one fund doesn't stop the loop
- **Failed funds tracked**: Logged + saved in summary JSON
- **Graceful Ctrl+C**: Cleanup (close session, MongoDB) on interrupt
