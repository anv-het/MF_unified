"""Shared state management for scraper job monitoring and health tracking.

Thread-safe state manager for tracking execution status, data fetches, and errors
across multiple scraper categories (dhan, morningstar, merged, etc).
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional


@dataclass
class SourceFailure:
    """Tracks failures for a single data source."""

    name: str
    error_count: int = 0
    last_error: str = ""
    last_error_time: Optional[float] = None


@dataclass
class CronStatus:
    """Tracks status of a single scraper job."""

    category: str
    process_id: Optional[int] = None
    is_running: bool = False
    start_time: Optional[float] = None
    exit_code: Optional[int] = None
    last_execution: Optional[float] = None
    last_data_fetch: Optional[float] = None
    records_fetched: int = 0
    error_code: Optional[int] = None
    error_message: str = ""
    error_time: Optional[float] = None
    source_failures: Dict[str, SourceFailure] = field(default_factory=dict)
    restart_count: int = 0

    @property
    def uptime_seconds(self) -> int:
        if not self.is_running or not self.start_time:
            return 0
        return int(time.time() - self.start_time)

    @property
    def status(self) -> str:
        if self.is_running:
            return "RUNNING"
        if self.error_code:
            return "ERROR"
        if self.exit_code == 0:
            return "STOPPED_OK"
        return "STOPPED"


class StateManager:
    """Thread-safe state manager for all scraper jobs."""

    def __init__(self, state_file: Optional[Path] = None) -> None:
        self.state_file = state_file or Path(__file__).parent.parent / ".health" / "state.json"
        self.lock = threading.RLock()
        self.crons: Dict[str, CronStatus] = {}
        self.meta: Dict[str, float | int | str | None] = {
            "master_started_at": None,
            "master_stopped_at": None,
            "master_last_uptime_seconds": 0,
        }
        self._load_state()

    def _load_state(self) -> None:
        """Load persisted state from disk if available."""
        if not self.state_file.exists():
            return
        try:
            with open(self.state_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            meta = data.pop("__meta__", None)
            if isinstance(meta, dict):
                self.meta.update(meta)
            for category, cron_data in data.items():
                if category.startswith("__"):
                    continue
                # Reconstruct CronStatus from JSON
                source_failures = {}
                for src_name, src_data in cron_data.pop("source_failures", {}).items():
                    source_failures[src_name] = SourceFailure(**src_data)
                cron_data["source_failures"] = source_failures
                self.crons[category] = CronStatus(**cron_data)
        except Exception:
            pass

    def _save_state(self) -> None:
        """Persist state to disk."""
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.state_file, "w", encoding="utf-8") as f:
                data = {}
                for category, cron in self.crons.items():
                    cron_dict = asdict(cron)
                    cron_dict["source_failures"] = {
                        name: asdict(sf) for name, sf in cron.source_failures.items()
                    }
                    data[category] = cron_dict
                data["__meta__"] = self.meta
                json.dump(data, f, indent=2, default=str)
        except Exception:
            pass

    def mark_master_started(self) -> None:
        """Record master process start."""
        with self.lock:
            self.meta["master_started_at"] = time.time()
            self._save_state()

    def mark_master_stopped(self) -> None:
        """Record master process stop."""
        with self.lock:
            stopped_at = time.time()
            started = self.meta.get("master_started_at")
            if started:
                self.meta["master_last_uptime_seconds"] = int(stopped_at - started)
            self.meta["master_stopped_at"] = stopped_at
            self._save_state()

    def mark_execution(self, category: str) -> None:
        """Mark start of a scraper execution."""
        with self.lock:
            if category not in self.crons:
                self.crons[category] = CronStatus(category=category)
            cron = self.crons[category]
            cron.is_running = True
            cron.process_id = None
            cron.start_time = time.time()
            cron.exit_code = None
            cron.error_code = None
            cron.error_message = ""
            cron.last_execution = time.time()
            cron.restart_count += 1
            self._save_state()

    def mark_stopped(self, category: str, exit_code: int = 0) -> None:
        """Mark end of a scraper execution."""
        with self.lock:
            if category not in self.crons:
                return
            cron = self.crons[category]
            cron.is_running = False
            cron.exit_code = exit_code
            self._save_state()

    def mark_data_fetch(self, category: str, records: int = 0) -> None:
        """Report data fetched in this execution."""
        with self.lock:
            if category not in self.crons:
                self.crons[category] = CronStatus(category=category)
            cron = self.crons[category]
            cron.records_fetched = records
            cron.last_data_fetch = time.time()
            self._save_state()

    def mark_source_failure(self, category: str, source: str, error: str) -> None:
        """Report a failure for a specific data source."""
        with self.lock:
            if category not in self.crons:
                self.crons[category] = CronStatus(category=category)
            cron = self.crons[category]
            if source not in cron.source_failures:
                cron.source_failures[source] = SourceFailure(name=source)
            failure = cron.source_failures[source]
            failure.error_count += 1
            failure.last_error = error
            failure.last_error_time = time.time()
            self._save_state()

    def mark_error(self, category: str, code: int, message: str) -> None:
        """Report an execution error."""
        with self.lock:
            if category not in self.crons:
                self.crons[category] = CronStatus(category=category)
            cron = self.crons[category]
            cron.error_code = code
            cron.error_message = message
            cron.error_time = time.time()
            self._save_state()

    def get_status(self, category: str) -> Optional[Dict]:
        """Get status of a single cron."""
        with self.lock:
            cron = self.crons.get(category)
            if not cron:
                return None
            return {
                "category": cron.category,
                "status": cron.status,
                "is_running": cron.is_running,
                "uptime_seconds": cron.uptime_seconds,
                "process_id": cron.process_id,
                "start_time": cron.start_time,
                "exit_code": cron.exit_code,
                "last_execution": cron.last_execution,
                "last_data_fetch": cron.last_data_fetch,
                "records_fetched": cron.records_fetched,
                "error_code": cron.error_code,
                "error_message": cron.error_message,
                "error_time": cron.error_time,
                "source_failures": {
                    name: asdict(sf) for name, sf in cron.source_failures.items()
                },
                "restart_count": cron.restart_count,
            }

    def get_all_status(self) -> Dict[str, Dict]:
        """Get status of all crons."""
        with self.lock:
            return {cat: self.get_status(cat) for cat in self.crons.keys()}

    def health_check(self) -> Dict:
        """Return overall health status."""
        with self.lock:
            statuses = self.get_all_status()
            running_count = sum(1 for s in statuses.values() if s and s["is_running"])
            error_count = sum(1 for s in statuses.values() if s and s["status"] == "ERROR")
            ok_count = sum(1 for s in statuses.values() if s and s["status"] == "STOPPED_OK")
            
            return {
                "statusCode": 200,
                "status": "UP",
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "data": {
                    "total_crons": len(statuses),
                    "running_count": running_count,
                    "error_count": error_count,
                    "ok_count": ok_count,
                    "master_started_at": self.meta.get("master_started_at"),
                    "master_last_uptime_seconds": self.meta.get("master_last_uptime_seconds"),
                },
                "message": "System health check",
            }


# Global state manager instance
_state_manager: Optional[StateManager] = None


def get_state_manager() -> StateManager:
    """Get the global state manager instance."""
    global _state_manager
    if _state_manager is None:
        from config.settings import HEALTH_STATE_FILE
        _state_manager = StateManager(state_file=HEALTH_STATE_FILE)
    return _state_manager
