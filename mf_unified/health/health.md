# MF Unified Health Folder Guide

This document explains the health monitoring and observability system for the **MF Unified Scraper** project.

## 1) Purpose of the Health Folder

The health folder provides real-time monitoring and observability for the MF Unified scraper system:

- **Runtime Status Visibility** — Know which scraper jobs are running, which have completed, and which have failed
- **API Endpoints for Health & Metrics** — RESTful API to query system status, job status, and source failures
- **Source-Level Failure Reporting** — Track which data sources (Dhan, Morningstar, etc.) failed and why
- **State Persistence** — Track job execution history in `.health/state.json`
- **OpenAPI/Swagger Exposure** — Interactive API documentation at `http://localhost:8282/docs`
- **Log Management** — Access and download scraper logs via API

## 2) Port Configuration

**KEY FEATURE**: All ports are configured via environment variables in `.env`:

```ini
# .env configuration
HEALTH_API_ENABLED=true
HEALTH_API_HOST=127.0.0.1
HEALTH_API_PORT=8282

MASTER_BIND_HOST=127.0.0.1
MASTER_BIND_PORT=8001
```

**To run on a different port:**
1. Edit `.env` and change `HEALTH_API_PORT` (e.g., `8080`, `3000`, `9000`)
2. Restart the scraper
3. Access the API at `http://127.0.0.1:<NEW_PORT>/docs`

## 3) Health Folder Structure

```text
health/
  __init__.py              # Package marker
  api_server.py            # HTTP server & Swagger UI
  controllers.py           # Request handlers & business logic
  openapi_spec.py          # OpenAPI 3.0.0 schema
  router.py                # Request routing
  state.py                 # Thread-safe state manager
  reporter.py              # Job reporting interface
  health.md                # This file
  README.md                # Integration guide
```

## 4) File Responsibilities

### `state.py` — State Management
- Tracks execution status for each scraper category (dhan, morningstar, merged, etc.)
- Thread-safe state updates
- Persists state to `.health/state.json` for recovery after restarts
- Provides `get_state_manager()` singleton

### `reporter.py` — Job Reporting Interface
- Used by scraper jobs to report lifecycle events
- Methods: `mark_execution_start()`, `mark_data_fetch()`, `mark_source_failure()`, `mark_execution_error()`, `mark_execution_end()`
- Safe to use even when state manager is unavailable (graceful degradation)

### `api_server.py` — HTTP Server
- Starts an HTTP server on `HEALTH_API_HOST:HEALTH_API_PORT`
- Serves Swagger UI at `/docs`
- Routes requests to controllers
- Runs in a background daemon thread

### `router.py` — Request Router
- Maps API paths to controller methods
- Parses query parameters
- Validates paths (prevents directory traversal attacks)

### `controllers.py` — Business Logic
- Implements endpoint handlers
- Builds response payloads
- Manages log file access
- Manages documentation access

### `openapi_spec.py` — API Schema
- Builds OpenAPI 3.0.0 specification
- Powers Swagger UI docs
- Defines all available endpoints

## 5) Standard Data Flow

```
main.py or scheduler.py
  ↓
  Start health API server (start_health_api_server)
  ↓
  Start scraper jobs
  ↓
  Scraper job:
    reporter = get_reporter("dhan")
    reporter.mark_execution_start()         ← recorded in state
    reporter.mark_data_fetch(records=1500)  ← recorded in state
    reporter.mark_source_failure("api", "timeout")  ← recorded in state
    reporter.mark_execution_end(0)          ← marked STOPPED_OK

  ↓
  State Manager:
    Updates in-memory state
    Persists to .health/state.json

  ↓
  API Layer (via HTTP):
    GET /MF_Unified/api/crons/dhan
    ↓
    Router → Controllers → State Manager
    ↓
    JSON response with current status
```

## 6) Standard API Endpoints

Base URL: `http://HEALTH_API_HOST:HEALTH_API_PORT` (default: `http://127.0.0.1:8282`)

### Health Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/MF_Unified/api/health` | GET | Overall system health status |
| `/MF_Unified/api/health/system` | GET | System info (Python version, CPU count, etc.) |

### Job Status Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/MF_Unified/api/crons` | GET | List all scraper jobs with status |
| `/MF_Unified/api/crons/{category}` | GET | Get status of a single job (dhan, morningstar, merged, etc.) |
| `/MF_Unified/api/crons/{category}/sources` | GET | Get source-level failures for a job |

### Log Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/MF_Unified/api/logs` | GET | List available log files organized by date |
| `/MF_Unified/api/logs/read?path=...&limit=100` | GET | Read last N lines of a log file |
| `/MF_Unified/api/logs/download?path=...` | GET | Download a log file |

### Documentation Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/MF_Unified/api/docs` | GET | List all documentation files |
| `/MF_Unified/api/docs/read?path=...` | GET | Read a documentation file |
| `/MF_Unified/api/docs/download?path=...` | GET | Download a documentation file |

### Meta Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/MF_Unified/api/endpoints` | GET | List all available endpoints |
| `/docs` | GET | Swagger UI (auto-generated from OpenAPI spec) |

## 7) Typical Metrics Tracked per Job

For each scraper category, the system tracks:

```json
{
  "category": "dhan",
  "status": "RUNNING",
  "is_running": true,
  "uptime_seconds": 3600,
  "process_id": 12345,
  "start_time": 1711824600,
  "exit_code": null,
  "last_execution": 1711824600,
  "last_data_fetch": 1711828000,
  "records_fetched": 1500,
  "error_code": null,
  "error_message": "",
  "source_failures": {
    "api": {
      "name": "api",
      "error_count": 2,
      "last_error": "Connection timeout",
      "last_error_time": 1711827900
    }
  },
  "restart_count": 1
}
```

## 8) How to Integrate Reporter into Scraper Code

### In `main.py` or `scheduler.py`:

```python
from health.api_server import start_health_api_server
from config.settings import HEALTH_API_ENABLED, HEALTH_API_HOST, HEALTH_API_PORT
from pathlib import Path

# Start health API (runs in background thread)
if HEALTH_API_ENABLED:
    start_health_api_server(HEALTH_API_HOST, HEALTH_API_PORT, Path(__file__).parent)
```

### In Scraper Job Code:

```python
from health.reporter import get_reporter

reporter = get_reporter("dhan")

try:
    reporter.mark_execution_start()
    
    # Fetch data from API
    dhan_api = DhanAPI()
    records = dhan_api.fetch_funds()
    
    reporter.mark_data_fetch(records=len(records))
    
    # Save to MongoDB
    for record in records:
        try:
            save_to_db(record)
        except Exception as e:
            reporter.mark_source_failure("mongodb", str(e))
    
    reporter.mark_execution_end(exit_code=0)
    
except Exception as e:
    reporter.mark_execution_error(500, f"Failed to fetch: {str(e)}")
    reporter.mark_execution_end(exit_code=1)
```

## 9) State Persistence

State is automatically saved to `.health/state.json` after each update:

```json
{
  "dhan": {
    "category": "dhan",
    "status": "STOPPED_OK",
    "records_fetched": 1500,
    ...
  },
  "morningstar": {
    "category": "morningstar",
    "status": "RUNNING",
    ...
  },
  "__meta__": {
    "master_started_at": 1711824600,
    "master_stopped_at": null,
    "master_last_uptime_seconds": 0
  }
}
```

## 10) Environment Configuration Summary

Add these to your `.env` file (already done in this project):

```env
# Health API Server Configuration
HEALTH_API_ENABLED=true
HEALTH_API_HOST=127.0.0.1
HEALTH_API_PORT=8282

# Master Process Configuration
MASTER_BIND_HOST=127.0.0.1
MASTER_BIND_PORT=8001
```

**To change the API port globally:**
1. Edit `.env`
2. Change `HEALTH_API_PORT` to your desired port (e.g., `3000`)
3. All scraper jobs will use the new port automatically
4. Access the API at `http://127.0.0.1:<NEW_PORT>/docs`

## 11) Monitoring Typical Job Scenarios

### Scenario 1: Job Running Normally

```bash
curl http://127.0.0.1:8282/MF_Unified/api/crons/dhan
```

Response:
```json
{
  "status": "RUNNING",
  "uptime_seconds": 3600,
  "records_fetched": 1500,
  "error_code": null
}
```

### Scenario 2: Job Failed with Errors

```bash
curl http://127.0.0.1:8282/MF_Unified/api/crons/morningstar
```

Response:
```json
{
  "status": "ERROR",
  "error_code": 500,
  "error_message": "Failed to fetch: API rate limit exceeded",
  "source_failures": {
    "ms_api": {
      "error_count": 3,
      "last_error": "429 Too Many Requests"
    }
  }
}
```

### Scenario 3: Job Stopped Successfully

```bash
curl http://127.0.0.1:8282/MF_Unified/api/crons/merged
```

Response:
```json
{
  "status": "STOPPED_OK",
  "exit_code": 0,
  "records_fetched": 2500,
  "last_execution": 1711828000
}
```

## 12) Troubleshooting

| Issue | Solution |
|---|---|
| **API not accessible** | Check `HEALTH_API_ENABLED=true` in `.env` and ensure port is not in use |
| **Port already in use** | Change `HEALTH_API_PORT` in `.env` to a different port |
| **State file not found** | `.health/state.json` is created automatically on first update |
| **Jobs not showing up** | Ensure scraper code calls `reporter.mark_execution_start()` |
| **No logs visible** | Check that log files exist in `logs/` directory |

## 13) Next Steps

1. ✅ Health folder created with all files
2. ✅ Port configuration in `.env`
3. ⏭️ Integrate into `main.py` (add health API startup)
4. ⏭️ Integrate into `scheduler.py` (add health API startup)
5. ⏭️ Add reporter calls to scraper jobs
6. ⏭️ Test API at `http://127.0.0.1:8282/docs`

---

**Maintainer Note:** This health folder is designed to be self-contained and reusable. Port configuration is completely externalized to `.env` for easy multi-instance deployments.


