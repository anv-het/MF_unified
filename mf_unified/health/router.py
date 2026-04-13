"""Router for MF Unified health API endpoints."""

from __future__ import annotations

from urllib.parse import parse_qs

from health.controllers import HealthApiControllers


API_PREFIX = "/MF_Unified/api"


class HealthApiRouter:
    """Dispatches API requests to controller methods."""

    def __init__(self, controllers: HealthApiControllers):
        self.controllers = controllers

    def handle(self, path: str, query: str) -> tuple[int, dict]:
        """Route a request and return (status, payload)."""
        params = parse_qs(query)

        # Health endpoints
        if path == f"{API_PREFIX}/health":
            return self.controllers.health_status()

        if path == f"{API_PREFIX}/health/system":
            return self.controllers.health_system()

        if path == f"{API_PREFIX}/health/scheduler":
            return self.controllers.health_scheduler()

        # Crons endpoints
        if path == f"{API_PREFIX}/crons":
            return self.controllers.crons_list()

        crons_prefix = f"{API_PREFIX}/crons/"
        if path.startswith(crons_prefix):
            parts = path.split(crons_prefix)[1].strip("/").split("/")
            category = parts[0]

            if len(parts) == 1:
                return self.controllers.cron_status(category)

            if len(parts) == 2 and parts[1] == "sources":
                return self.controllers.cron_sources(category)

            return 404, {"statusCode": 404, "message": "Not found"}

        # Log endpoints
        if path == f"{API_PREFIX}/logs":
            return self.controllers.list_logs()

        if path == f"{API_PREFIX}/logs/read":
            file_path = params.get("path", [""])[0]
            limit = self._int_param(params, "limit", 1000)
            return self.controllers.read_log(file_path, limit)

        if path == f"{API_PREFIX}/logs/download":
            file_path = params.get("path", [""])[0]
            return self.controllers.download_log(file_path)

        # Endpoint catalog
        if path == f"{API_PREFIX}/endpoints":
            return self.controllers.list_endpoints()

        # Documentation endpoints
        if path == f"{API_PREFIX}/docs":
            return self.controllers.list_docs()

        if path == f"{API_PREFIX}/docs/read":
            file_path = params.get("path", [""])[0]
            return self.controllers.read_doc(file_path)

        if path == f"{API_PREFIX}/docs/download":
            file_path = params.get("path", [""])[0]
            return self.controllers.download_doc(file_path)

        return 404, {"statusCode": 404, "message": "Not found"}

    @staticmethod
    def _int_param(params: dict, key: str, default: int) -> int:
        try:
            val = params.get(key, [str(default)])[0]
            return int(val)
        except (ValueError, IndexError):
            return default
