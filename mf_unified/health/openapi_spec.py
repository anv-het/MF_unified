"""OpenAPI 3.0 specification builder for MF Unified health API."""


def _paths_definition() -> dict:
    return {
        "/MF_Unified/api/health": {
            "get": {
                "tags": ["Health"],
                "summary": "Overall system health status",
                "description": "Returns health state, UP/DOWN system status, current uptime, and scraper job counts.",
                "responses": {"200": {"description": "Health status payload."}},
            }
        },
        "/MF_Unified/api/health/system": {
            "get": {
                "tags": ["Health"],
                "summary": "System runtime information",
                "description": "Returns Python version, platform, CPU count, and machine details.",
                "responses": {"200": {"description": "System information."}},
            }
        },
        "/MF_Unified/api/health/scheduler": {
            "get": {
                "tags": ["Health"],
                "summary": "Scheduler runtime metrics",
                "description": "Returns scheduler uptime, launch/trigger counters, funds processed count, failed funds count, and error counters.",
                "responses": {"200": {"description": "Scheduler health payload."}},
            }
        },
        "/MF_Unified/api/crons": {
            "get": {
                "tags": ["Jobs"],
                "summary": "List all scraper job statuses",
                "description": "Returns status of all configured scraper jobs (dhan, morningstar, merged, etc.).",
                "responses": {"200": {"description": "List of all job statuses."}},
            }
        },
        "/MF_Unified/api/crons/{category}": {
            "get": {
                "tags": ["Jobs"],
                "summary": "Get specific scraper job status",
                "description": "Returns detailed status for one job including uptime, last execution, records fetched, errors, and source failures.",
                "parameters": [
                    {
                        "name": "category",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string", "example": "dhan"},
                        "description": "Job category (dhan, morningstar, merged, etc.).",
                    }
                ],
                "responses": {"200": {"description": "Job status payload."}},
            }
        },
        "/MF_Unified/api/crons/{category}/sources": {
            "get": {
                "tags": ["Jobs"],
                "summary": "Source-level failure report",
                "description": "Returns failures and error counts for each data source in a job category.",
                "parameters": [
                    {
                        "name": "category",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string", "example": "dhan"},
                        "description": "Job category name.",
                    }
                ],
                "responses": {"200": {"description": "Source failure report."}},
            }
        },
        "/MF_Unified/api/logs": {
            "get": {
                "tags": ["Logs"],
                "summary": "List available log files",
                "description": "Lists all log files organized by date (YYYY-MM-DD) with file metadata.",
                "responses": {"200": {"description": "Log files list."}},
            }
        },
        "/MF_Unified/api/logs/read": {
            "get": {
                "tags": ["Logs"],
                "summary": "Read log file content",
                "description": "Reads and returns lines from a log file with optional limit.",
                "parameters": [
                    {
                        "name": "path",
                        "in": "query",
                        "required": True,
                        "schema": {"type": "string", "example": "2026-03-30/scraper.log"},
                        "description": "Log file path relative to logs directory (YYYY-MM-DD/filename).",
                    },
                    {
                        "name": "limit",
                        "in": "query",
                        "required": False,
                        "schema": {"type": "integer", "default": 1000},
                        "description": "Return only the last N lines.",
                    },
                ],
                "responses": {"200": {"description": "Log lines."}},
            }
        },
        "/MF_Unified/api/logs/download": {
            "get": {
                "tags": ["Logs"],
                "summary": "Download log file",
                "description": "Downloads a log file as an attachment.",
                "parameters": [
                    {
                        "name": "path",
                        "in": "query",
                        "required": True,
                        "schema": {"type": "string", "example": "2026-03-30/scraper.log"},
                        "description": "Log file path.",
                    }
                ],
                "responses": {"200": {"description": "Binary file response."}},
            }
        },
        "/MF_Unified/api/endpoints": {
            "get": {
                "tags": ["Meta"],
                "summary": "List all API endpoints",
                "description": "Returns a catalog of all available endpoints with descriptions.",
                "responses": {"200": {"description": "Endpoint catalog."}},
            }
        },
        "/MF_Unified/api/docs": {
            "get": {
                "tags": ["Docs"],
                "summary": "List all documentation files",
                "description": "Lists markdown docs available in the project.",
                "responses": {"200": {"description": "Documentation file list."}},
            }
        },
        "/MF_Unified/api/docs/read": {
            "get": {
                "tags": ["Docs"],
                "summary": "Read a documentation file",
                "description": "Returns markdown content for a selected doc path.",
                "parameters": [
                    {
                        "name": "path",
                        "in": "query",
                        "required": True,
                        "schema": {"type": "string", "example": "health/health.md"},
                        "description": "Documentation file path from /MF_Unified/api/docs list.",
                    }
                ],
                "responses": {"200": {"description": "Documentation content."}},
            }
        },
        "/MF_Unified/api/docs/download": {
            "get": {
                "tags": ["Docs"],
                "summary": "Download a documentation file",
                "description": "Downloads a markdown documentation file as attachment.",
                "parameters": [
                    {
                        "name": "path",
                        "in": "query",
                        "required": True,
                        "schema": {"type": "string", "example": "health/health.md"},
                        "description": "Documentation file path.",
                    }
                ],
                "responses": {"200": {"description": "Binary file response."}},
            }
        },
    }


def build_openapi_spec() -> dict:
    """Build OpenAPI 3.0.0 specification for the health API."""
    return {
        "openapi": "3.0.0",
        "info": {
            "title": "MF Unified Health API",
            "version": "1.0.0",
            "description": "Health monitoring and status API for MF Unified Scraper — provides system status, scraper job tracking, logs, and documentation.",
            "contact": {
                "name": "MF Unified Project",
            },
        },
        "servers": [
            {
                "url": "/",
                "description": "Same origin as docs host",
            }
        ],
        "paths": _paths_definition(),
        "tags": [
            {
                "name": "Health",
                "description": "Overall system health endpoints",
            },
            {
                "name": "Jobs",
                "description": "Scraper job status and monitoring",
            },
            {
                "name": "Logs",
                "description": "Log file access and management",
            },
            {
                "name": "Docs",
                "description": "Documentation file access",
            },
            {
                "name": "Meta",
                "description": "API metadata endpoints",
            },
        ],
    }
