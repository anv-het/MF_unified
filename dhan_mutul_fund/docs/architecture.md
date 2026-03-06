# Architecture

## High-Level Design

```
┌────────────────────────────────────────────────────────────────────┐
│                          main.py                                   │
│   CLI entry point — parses args, orchestrates full pipeline        │
└───────────────┬────────────────────────────────────────────────────┘
                │
        ┌───────▼────────┐
        │  config/       │
        │  settings.py   │  ← Loads .env, exposes typed constants
        └───────┬────────┘
                │
    ┌───────────┼───────────────────┐
    │           │                   │
┌───▼───┐  ┌───▼────────┐   ┌──────▼──────┐
│  api/  │  │ services/  │   │   utils/    │
└───┬────┘  └─────┬──────┘   └──────┬──────┘
    │             │                  │
    │             │                  ├─ logger.py     (dated log files)
    │             │                  ├─ delay.py      (random sleep)
    │             │                  └─ helpers.py    (sanitize, json io)
    │             │
    │             ├─ fund_processor.py   (loop + orchestrate)
    │             ├─ json_saver.py       (write JSON files)
    │             └─ mongo_service.py    (optional MongoDB upsert)
    │
    ├─ session_manager.py   (Chrome-like Session, retries)
    ├─ fund_list_api.py     (paginated fund list)
    └─ fund_detail_api.py   (per-fund multi-endpoint fetch)
```

---

## Module Responsibilities

| Module | Responsibility |
|---|---|
| `config/settings.py` | Loads `.env`, exports typed constants (urls, delays, switches) |
| `api/session_manager.py` | Creates `requests.Session` with Chrome headers, retry logic, warm-up |
| `api/fund_list_api.py` | Paginates `SearchScript` to get all MF records |
| `api/fund_detail_api.py` | Hits 8 endpoints per fund (returns, chart, AUM, etc.) |
| `services/fund_processor.py` | Iterates funds with index range, delay, error handling |
| `services/json_saver.py` | Writes master list + per-fund JSON files |
| `services/mongo_service.py` | Optional MongoDB upsert (lazy connect) |
| `utils/logger.py` | Console + date-stamped file logging |
| `utils/delay.py` | Configurable random sleep |
| `utils/helpers.py` | File sanitization, JSON I/O, safe dict traversal |
| `main.py` | CLI args, pipeline orchestration, summary |

---

## Directory Layout

```
dhan_mutul_fund/
├── main.py                  # Entry point
├── .env                     # Configuration
├── requirements.txt         # Dependencies
│
├── config/
│   └── settings.py          # Env-based config
│
├── api/
│   ├── session_manager.py   # Session creation + requests
│   ├── fund_list_api.py     # Paginated master list
│   └── fund_detail_api.py   # Per-fund detail fetcher
│
├── services/
│   ├── fund_processor.py    # Orchestrator loop
│   ├── json_saver.py        # JSON file writer
│   └── mongo_service.py     # MongoDB integration
│
├── utils/
│   ├── logger.py            # Logging setup
│   ├── delay.py             # Random delay
│   └── helpers.py           # Helpers
│
├── data/                    # Generated JSON output
│   ├── all_mutual_funds.json
│   ├── fund_identifiers.json
│   ├── last_run_summary.json
│   └── funds/
│       ├── Fund_Name_1.json
│       └── Fund_Name_2.json
│
├── logs/                    # Date-stamped log files
├── docs/                    # Documentation
└── tests/                   # Unit / integration tests
```
