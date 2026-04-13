"""Health API startup helpers."""

from __future__ import annotations

from pathlib import Path

from config.settings import HEALTH_API_ENABLED, HEALTH_API_HOST, HEALTH_API_PORT


def start_health_api_if_enabled(root_dir: Path, logger=None):
    """Start the health API server in a background thread when enabled.

    Returns the thread on success, or None when disabled or startup fails.
    """
    if not HEALTH_API_ENABLED:
        return None

    try:
        from health.api_server import start_health_api_server

        thread = start_health_api_server(HEALTH_API_HOST, HEALTH_API_PORT, root_dir)
        message = f"Health API started on http://{HEALTH_API_HOST}:{HEALTH_API_PORT}/docs"
        if logger is not None:
            logger.info(message)
        else:
            print(f"[HEALTH] {message}")
        return thread
    except OSError as exc:
        message = f"Health API could not start on {HEALTH_API_HOST}:{HEALTH_API_PORT}: {exc}"
        if logger is not None:
            logger.warning(message)
        else:
            print(f"[HEALTH] {message}")
        return None
    except Exception as exc:
        message = f"Health API startup failed: {exc}"
        if logger is not None:
            logger.warning(message)
        else:
            print(f"[HEALTH] {message}")
        return None