# Health API Integration Guide

This guide explains how to integrate the health monitoring system into the MF Unified Scraper.

## Quick Start

### 1. Start Health API in Main Process

In `main.py`, add this after imports:

```python
from health.api_server import start_health_api_server
from config.settings import HEALTH_API_ENABLED, HEALTH_API_HOST, HEALTH_API_PORT
from pathlib import Path

def main():
    # Start health API server (runs in background daemon thread)
    if HEALTH_API_ENABLED:
        start_health_api_server(HEALTH_API_HOST, HEALTH_API_PORT, Path(__file__).parent)
    
    # Rest of your main logic...
```

### 2. Start Health API in Scheduler

In `scheduler.py`, add:

```python
from health.api_server import start_health_api_server
from config.settings import HEALTH_API_ENABLED, HEALTH_API_HOST, HEALTH_API_PORT
from pathlib import Path

def main():
    # Start health API server
    if HEALTH_API_ENABLED:
        start_health_api_server(HEALTH_API_HOST, HEALTH_API_PORT, Path(__file__).parent)
    
    # Start scheduler loop...
```

### 3. Report from Scraper Jobs

In any scraper job code:

```python
from health.reporter import get_reporter

def scrape_dhan():
    reporter = get_reporter("dhan")
    
    try:
        reporter.mark_execution_start()
        
        # Fetch data
        data = fetch_from_dhan()
        reporter.mark_data_fetch(records=len(data))
        
        # Process and save
        for record in data:
            try:
                save_record(record)
            except Exception as e:
                reporter.mark_source_failure("mongodb", str(e))
        
        reporter.mark_execution_end(exit_code=0)
        
    except Exception as e:
        reporter.mark_execution_error(500, str(e))
        reporter.mark_execution_end(exit_code=1)
        raise
```

## Configuration

All configuration is in `.env`:

```ini
# Enable/disable health API
HEALTH_API_ENABLED=true

# Host and port for health API
HEALTH_API_HOST=127.0.0.1
HEALTH_API_PORT=8282

# Master process lock (prevents duplicate instances)
MASTER_BIND_HOST=127.0.0.1
MASTER_BIND_PORT=8001
```

**To change the port globally:**
- Edit `.env`
- Change `HEALTH_API_PORT` to your desired port (e.g., `3000`, `8080`, `9000`)
- Restart the scraper
- Access API at `http://127.0.0.1:<NEW_PORT>/docs`

## API Endpoints

Once the API is running, access:

- **Swagger UI**: http://127.0.0.1:8282/docs
- **Health Status**: http://127.0.0.1:8282/MF_Unified/api/health
- **All Jobs**: http://127.0.0.1:8282/MF_Unified/api/crons
- **Single Job**: http://127.0.0.1:8282/MF_Unified/api/crons/dhan
- **Scheduler Health**: http://127.0.0.1:8282/MF_Unified/api/health/scheduler
- **Logs**: http://127.0.0.1:8282/MF_Unified/api/logs
- **Endpoints**: http://127.0.0.1:8282/MF_Unified/api/endpoints

## Reporter API

Use `get_reporter(category)` in your scraper code:

```python
from health.reporter import get_reporter

reporter = get_reporter("dhan")  # or "morningstar", "merged", etc

# Mark execution start
reporter.mark_execution_start()

# Report data fetched
reporter.mark_data_fetch(records=150)

# Report source failure
reporter.mark_source_failure("api", "Connection timeout")

# Report execution error
reporter.mark_execution_error(500, "Failed to save to MongoDB")

# Mark execution end
reporter.mark_execution_end(exit_code=0)  # 0 = success, non-zero = failure
```

## State Persistence

State is automatically saved to `.health/state.json` after each update:

```bash
# View current state
cat .health/state.json

# Monitor state changes
watch -n 1 'cat .health/state.json | jq'
```

## Example Usage in main.py

```python
#!/usr/bin/env python3
"""MF Unified Scraper with health monitoring."""

import sys
from pathlib import Path
from datetime import datetime
from config.settings import PRIMARY_SOURCE, print_config_summary, HEALTH_API_ENABLED, HEALTH_API_HOST, HEALTH_API_PORT
from health.api_server import start_health_api_server
from health.reporter import get_reporter

def main():
    print_config_summary()
    
    # Start health API in background
    if HEALTH_API_ENABLED:
        print(f"\n[HEALTH] Starting API on http://{HEALTH_API_HOST}:{HEALTH_API_PORT}/docs")
        start_health_api_server(HEALTH_API_HOST, HEALTH_API_PORT, Path(__file__).parent)
    
    # Get reporter for this scraper
    reporter = get_reporter("main")
    
    try:
        reporter.mark_execution_start()
        
        # Your scraping logic here
        print(f"\n[{datetime.now().isoformat()}] Starting scraper...")
        
        # Example: fetch and process funds
        records_processed = 1500
        reporter.mark_data_fetch(records=records_processed)
        
        print(f"[SUCCESS] Processed {records_processed} funds")
        reporter.mark_execution_end(exit_code=0)
        
    except Exception as e:
        print(f"[ERROR] {str(e)}")
        reporter.mark_execution_error(500, str(e))
        reporter.mark_execution_end(exit_code=1)
        sys.exit(1)

if __name__ == "__main__":
    main()
```

## Monitoring from CLI

```bash
# Check overall health
curl http://127.0.0.1:8282/MF_Unified/api/health | jq

# Check specific job status
curl http://127.0.0.1:8282/MF_Unified/api/crons/dhan | jq

# List all jobs
curl http://127.0.0.1:8282/MF_Unified/api/crons | jq

# Get source failures
curl http://127.0.0.1:8282/MF_Unified/api/crons/morningstar/sources | jq

# Download logs
curl http://127.0.0.1:8282/MF_Unified/api/logs/download?path=2026-03-30/scraper.log > log.txt
```

## Typical Integration Points

### 1. In main.py (list mode)
```python
reporter = get_reporter("list_fetch")
reporter.mark_execution_start()
# fetch list...
reporter.mark_data_fetch(records=2400)
reporter.mark_execution_end(0)
```

### 2. In fund detail fetch
```python
reporter = get_reporter("detail_fetch")
reporter.mark_execution_start()
# fetch details...
reporter.mark_data_fetch(records=2400)
reporter.mark_execution_end(0)
```

### 3. In MongoDB/SQL saves
```python
reporter = get_reporter("db_save")
reporter.mark_execution_start()
try:
    save_to_db(records)
    reporter.mark_data_fetch(records=len(records))
except Exception as e:
    reporter.mark_source_failure("mongodb", str(e))
reporter.mark_execution_end(exit_code)
```

## Troubleshooting

| Problem | Solution |
|---|---|
| **Port already in use** | Change `HEALTH_API_PORT` in `.env` |
| **API not accessible** | Check `HEALTH_API_ENABLED=true` and firewall |
| **Reporter not recording** | Ensure `started_health_api_server()` was called in main orchestrator |
| **State file empty** | Wait for first job execution and API call |

## See Also

- [health.md](health.md) — Detailed architecture documentation
- [router.py](router.py) — API routing logic
- [controllers.py](controllers.py) — Request handlers
- [state.py](state.py) — State management
- [reporter.py](reporter.py) — Reporter interface


