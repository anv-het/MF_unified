"""
Helper module for scraper processes to report status to the health monitoring system.

Usage in scraper job (e.g., main.py):
    from health.reporter import get_reporter
    
    reporter = get_reporter("dhan")
    reporter.mark_execution_start()
    reporter.mark_data_fetch(records_count=150)
    reporter.mark_source_failure("nse", "Connection timeout")
    reporter.mark_execution_error(500, "Failed to process data")
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional


class StatusReporter:
    """Reports execution metrics and errors to the health monitoring system."""

    def __init__(self, category: str):
        self.category = category
        # Lazy import to avoid circular dependency
        self._state = None

    @property
    def state(self):
        if self._state is None:
            try:
                from health.state import get_state_manager
                self._state = get_state_manager()
            except Exception:
                self._state = None
        return self._state

    def mark_execution_start(self) -> None:
        """Mark the start of a scraper execution."""
        if self.state:
            self.state.mark_execution(self.category)

    def mark_execution_end(self, exit_code: int = 0) -> None:
        """Mark the end of a scraper execution."""
        if self.state:
            self.state.mark_stopped(self.category, exit_code)

    def mark_data_fetch(self, records: int = 0) -> None:
        """Report data fetched in this execution."""
        if self.state:
            self.state.mark_data_fetch(self.category, records)

    def mark_source_failure(self, source: str, error: str) -> None:
        """Report a failure for a specific data source."""
        if self.state:
            self.state.mark_source_failure(self.category, source, error)

    def mark_execution_error(self, code: int, message: str) -> None:
        """Report an execution error."""
        if self.state:
            self.state.mark_error(self.category, code, message)

    def is_available(self) -> bool:
        """Check if the reporter is connected to the state manager."""
        return self.state is not None


def get_reporter(category: str) -> StatusReporter:
    """Get a status reporter for a category.
    
    This is safe to call even if the state manager is not available
    (e.g., running in dev/test mode).
    
    Args:
        category: Category name (dhan, morningstar, merged, etc)
        
    Returns:
        StatusReporter instance
    """
    return StatusReporter(category)
