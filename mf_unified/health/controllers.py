"""Controllers for MF Unified health and monitoring APIs."""

from __future__ import annotations

import mimetypes
import os
import platform
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from health.state import get_state_manager


class HealthApiControllers:
    """Controller methods for health and monitoring endpoints."""

    def __init__(self, root_dir: Path):
        self.root_dir = Path(root_dir)
        self.state = get_state_manager()
        self.logs_dir = self.root_dir / "logs"
        self.docs_dirs = [
            self.root_dir / "DOCS",
            self.root_dir / "health",
        ]

    def health_status(self) -> tuple[int, dict]:
        """Overall system health status."""
        health = self.state.health_check()
        return 200, health

    def health_system(self) -> tuple[int, dict]:
        """System information."""
        return 200, {
            "statusCode": 200,
            "data": {
                "python": platform.python_version(),
                "machine": platform.machine(),
                "platform": platform.platform(),
                "cpu_count": os.cpu_count(),
                "timestamp": datetime.utcnow().isoformat() + "Z",
            },
            "message": "System details",
        }

    def health_scheduler(self) -> tuple[int, dict]:
        """Scheduler-specific health and counters."""
        scheduler_status = self.state.get_status("scheduler") or {}

        scheduler_state_file = self.root_dir / "data" / "scheduler_state.json"
        state_data = {}
        if scheduler_state_file.exists():
            try:
                import json

                with open(scheduler_state_file, "r", encoding="utf-8") as fh:
                    loaded = json.load(fh)
                    if isinstance(loaded, dict):
                        state_data = loaded
            except Exception:
                state_data = {}

        scheduler_meta = state_data.get("__scheduler_meta__", {})
        if not isinstance(scheduler_meta, dict):
            scheduler_meta = {}

        window_entries = [
            value
            for key, value in state_data.items()
            if isinstance(value, dict) and not str(key).startswith("__")
        ]
        completed_windows = sum(1 for item in window_entries if item.get("status") == "completed")
        failed_windows = sum(1 for item in window_entries if item.get("status") == "failed")

        return 200, {
            "statusCode": 200,
            "data": {
                "scheduler": {
                    "status": scheduler_status.get("status", "UNKNOWN"),
                    "is_running": scheduler_status.get("is_running", False),
                    "uptime_seconds": scheduler_status.get("uptime_seconds", 0),
                    "last_execution": scheduler_status.get("last_execution"),
                    "last_error": {
                        "code": scheduler_status.get("error_code"),
                        "message": scheduler_status.get("error_message", ""),
                        "time": scheduler_status.get("error_time"),
                    },
                },
                "counters": {
                    "launch_count": int(scheduler_meta.get("launch_count") or 0),
                    "trigger_count": int(scheduler_meta.get("total_trigger_count") or 0),
                    "total_funds_processed": int(scheduler_meta.get("total_funds_processed") or 0),
                    "total_failed_funds": int(scheduler_meta.get("total_failed_funds") or 0),
                    "total_error_events": int(scheduler_meta.get("total_error_events") or 0),
                    "completed_windows": completed_windows,
                    "failed_windows": failed_windows,
                },
                "timestamps": {
                    "scheduler_started_at": scheduler_meta.get("scheduler_started_at"),
                    "last_run_at": scheduler_meta.get("last_run_at"),
                    "last_success_at": scheduler_meta.get("last_success_at"),
                    "last_failure_at": scheduler_meta.get("last_failure_at"),
                },
                "state_file": str(scheduler_state_file),
            },
            "message": "Scheduler health and counters",
        }

    def crons_list(self) -> tuple[int, dict]:
        """List all crons with status."""
        all_status = self.state.get_all_status()
        return 200, {
            "statusCode": 200,
            "data": list(all_status.values()),
            "count": len(all_status),
            "message": "All scraper jobs status",
        }

    def cron_status(self, category: str) -> tuple[int, dict]:
        """Get status of a single cron."""
        status = self.state.get_status(category)
        if not status:
            return 404, {
                "statusCode": 404,
                "data": None,
                "message": f"Job category '{category}' not found",
            }
        return 200, {
            "statusCode": 200,
            "data": status,
            "message": f"Status for {category}",
        }

    def cron_sources(self, category: str) -> tuple[int, dict]:
        """Get source-level failures for a cron."""
        status = self.state.get_status(category)
        if not status:
            return 404, {
                "statusCode": 404,
                "data": None,
                "message": f"Job category '{category}' not found",
            }
        return 200, {
            "statusCode": 200,
            "data": status.get("source_failures", {}),
            "message": f"Source failures for {category}",
        }

    def list_logs(self) -> tuple[int, dict]:
        """List available log files organized by date."""
        if not self.logs_dir.exists():
            return 200, {
                "statusCode": 200,
                "data": [],
                "count": 0,
                "message": "No logs directory found",
            }

        logs_by_date = {}
        for log_file in sorted(self.logs_dir.glob("**/*.log")):
            date_key = log_file.parent.name if log_file.parent != self.logs_dir else "root"
            if date_key not in logs_by_date:
                logs_by_date[date_key] = []
            logs_by_date[date_key].append({
                "name": log_file.name,
                "path": str(log_file.relative_to(self.logs_dir)),
                "size": log_file.stat().st_size,
                "modified": log_file.stat().st_mtime,
            })

        return 200, {
            "statusCode": 200,
            "data": logs_by_date,
            "message": "Log files organized by date",
        }

    def read_log(self, file_path: str, limit: int = 1000) -> tuple[int, dict]:
        """Read log file content."""
        if not file_path:
            return 400, {
                "statusCode": 400,
                "message": "path parameter required",
            }

        full_path = self.logs_dir / file_path
        
        # Security: prevent path traversal
        try:
            full_path.resolve().relative_to(self.logs_dir.resolve())
        except ValueError:
            return 403, {
                "statusCode": 403,
                "message": "Access denied",
            }

        if not full_path.exists():
            return 404, {
                "statusCode": 404,
                "message": f"Log file not found: {file_path}",
            }

        try:
            with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()
            
            # Return last N lines
            if limit > 0:
                lines = lines[-limit:]
            
            return 200, {
                "statusCode": 200,
                "data": {
                    "path": file_path,
                    "lines": lines,
                    "count": len(lines),
                },
                "message": "Log content",
            }
        except Exception as e:
            return 500, {
                "statusCode": 500,
                "message": f"Error reading log: {str(e)}",
            }

    def download_log(self, file_path: str) -> tuple[int, dict | tuple]:
        """Download log file."""
        if not file_path:
            return 400, {
                "statusCode": 400,
                "message": "path parameter required",
            }

        full_path = self.logs_dir / file_path
        
        # Security: prevent path traversal
        try:
            full_path.resolve().relative_to(self.logs_dir.resolve())
        except ValueError:
            return 403, {
                "statusCode": 403,
                "message": "Access denied",
            }

        if not full_path.exists():
            return 404, {
                "statusCode": 404,
                "message": f"Log file not found: {file_path}",
            }

        try:
            with open(full_path, "rb") as f:
                content = f.read()
            
            mime_type, _ = mimetypes.guess_type(str(full_path))
            mime_type = mime_type or "text/plain"
            
            return 200, (200, {
                "Content-Type": mime_type,
                "Content-Disposition": f"attachment; filename={full_path.name}",
                "Content-Length": str(len(content)),
            }, content)
        except Exception as e:
            return 500, {
                "statusCode": 500,
                "message": f"Error downloading log: {str(e)}",
            }

    def list_endpoints(self) -> tuple[int, dict]:
        """List all available endpoints."""
        endpoints = [
            {
                "path": "/MF_Unified/api/health",
                "method": "GET",
                "description": "Overall system health status",
            },
            {
                "path": "/MF_Unified/api/health/system",
                "method": "GET",
                "description": "System runtime information",
            },
            {
                "path": "/MF_Unified/api/health/scheduler",
                "method": "GET",
                "description": "Scheduler uptime, run counters, fund processed counts, and errors",
            },
            {
                "path": "/MF_Unified/api/crons",
                "method": "GET",
                "description": "List all scraper job statuses",
            },
            {
                "path": "/MF_Unified/api/crons/{category}",
                "method": "GET",
                "description": "Get specific job status",
            },
            {
                "path": "/MF_Unified/api/crons/{category}/sources",
                "method": "GET",
                "description": "Source-level failure report",
            },
            {
                "path": "/MF_Unified/api/logs",
                "method": "GET",
                "description": "List available log files",
            },
            {
                "path": "/MF_Unified/api/logs/read",
                "method": "GET",
                "description": "Read log file content",
            },
            {
                "path": "/MF_Unified/api/logs/download",
                "method": "GET",
                "description": "Download log file",
            },
            {
                "path": "/MF_Unified/api/endpoints",
                "method": "GET",
                "description": "List all API endpoints",
            },
            {
                "path": "/MF_Unified/api/docs",
                "method": "GET",
                "description": "List documentation files",
            },
            {
                "path": "/docs",
                "method": "GET",
                "description": "Swagger UI documentation",
            },
        ]
        
        return 200, {
            "statusCode": 200,
            "data": endpoints,
            "count": len(endpoints),
            "message": "API endpoint catalog",
        }

    def list_docs(self) -> tuple[int, dict]:
        """List documentation files."""
        docs = {}
        
        for docs_dir in self.docs_dirs:
            if not docs_dir.exists():
                continue
            
            dir_name = docs_dir.name
            docs[dir_name] = []
            
            for doc_file in sorted(docs_dir.glob("*.md")):
                docs[dir_name].append({
                    "name": doc_file.name,
                    "path": f"{dir_name}/{doc_file.name}",
                    "size": doc_file.stat().st_size,
                })
        
        return 200, {
            "statusCode": 200,
            "data": docs,
            "message": "Documentation files",
        }

    def read_doc(self, file_path: str) -> tuple[int, dict]:
        """Read documentation file."""
        if not file_path:
            return 400, {
                "statusCode": 400,
                "message": "path parameter required",
            }

        # Parse the path
        parts = file_path.split("/", 1)
        if len(parts) != 2:
            return 400, {
                "statusCode": 400,
                "message": "Invalid path format (use dir/file.md)",
            }

        dir_name, file_name = parts
        full_path = None
        
        for docs_dir in self.docs_dirs:
            if docs_dir.name == dir_name:
                full_path = docs_dir / file_name
                break
        
        if not full_path or not full_path.exists():
            return 404, {
                "statusCode": 404,
                "message": f"Documentation file not found: {file_path}",
            }

        try:
            with open(full_path, "r", encoding="utf-8") as f:
                content = f.read()
            
            return 200, {
                "statusCode": 200,
                "data": {
                    "path": file_path,
                    "content": content,
                },
                "message": "Documentation content",
            }
        except Exception as e:
            return 500, {
                "statusCode": 500,
                "message": f"Error reading documentation: {str(e)}",
            }

    def download_doc(self, file_path: str) -> tuple[int, dict | tuple]:
        """Download documentation file."""
        if not file_path:
            return 400, {
                "statusCode": 400,
                "message": "path parameter required",
            }

        parts = file_path.split("/", 1)
        if len(parts) != 2:
            return 400, {
                "statusCode": 400,
                "message": "Invalid path format (use dir/file.md)",
            }

        dir_name, file_name = parts
        full_path = None
        
        for docs_dir in self.docs_dirs:
            if docs_dir.name == dir_name:
                full_path = docs_dir / file_name
                break
        
        if not full_path or not full_path.exists():
            return 404, {
                "statusCode": 404,
                "message": f"Documentation file not found: {file_path}",
            }

        try:
            with open(full_path, "rb") as f:
                content = f.read()
            
            mime_type, _ = mimetypes.guess_type(str(full_path))
            mime_type = mime_type or "text/markdown"
            
            return 200, (200, {
                "Content-Type": mime_type,
                "Content-Disposition": f"attachment; filename={full_path.name}",
                "Content-Length": str(len(content)),
            }, content)
        except Exception as e:
            return 500, {
                "statusCode": 500,
                "message": f"Error downloading documentation: {str(e)}",
            }
