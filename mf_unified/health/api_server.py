"""HTTP API server for MF Unified health monitoring with Swagger UI."""

import json
import threading
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

from health.controllers import HealthApiControllers
from health.openapi_spec import build_openapi_spec
from health.router import HealthApiRouter


API_PREFIX = "/MF_Unified/api"


class HealthApiHandler(SimpleHTTPRequestHandler):
    """HTTP request handler for health API and Swagger UI."""

    root_dir: Path | None = None
    api_router: HealthApiRouter | None = None

    def log_message(self, format, *args):
        """Suppress default HTTP logging."""
        pass

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        # Swagger UI
        if path in ("/docs", "/docs/"):
            self._serve_swagger_ui()
            return

        # OpenAPI spec
        if path == "/openapi.json":
            self._send_json(build_openapi_spec())
            return

        # API endpoints
        if path.startswith(f"{API_PREFIX}/"):
            self._handle_api(path, parsed.query)
            return

        # Root redirect
        if path == "/" or path == "":
            self._send_redirect("/docs")
            return

        self.send_error(404)

    def _handle_api(self, path: str, query: str) -> None:
        if not self.api_router:
            self._send_json({"error": "API router not initialized"}, 500)
            return

        status, payload = self.api_router.handle(path, query)

        # Handle file downloads
        if isinstance(payload, tuple) and len(payload) == 3:
            status, headers, body = payload
            self.send_response(status)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            for header, value in headers.items():
                self.send_header(header, value)
            self.end_headers()
            self.wfile.write(body)
        else:
            self._send_json(payload, status)

    def _serve_swagger_ui(self) -> None:
        """Serve Swagger UI HTML."""
        html = """
<!DOCTYPE html>
<html>
  <head>
    <title>MF Unified Health API</title>
    <meta charset="utf-8"/>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@3/swagger-ui.css">
    <style>
      html{
        box-sizing: border-box;
        overflow: -moz-scrollbars-vertical;
        overflow-y: scroll;
      }
      *,
      *:before,
      *:after{
        box-sizing: inherit;
      }
      body{
        margin:0;
        padding: 0;
      }
    </style>
  </head>
  <body>
    <div id="swagger-ui"></div>
    <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@3/swagger-ui-bundle.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@3/swagger-ui-standalone-preset.js"></script>
    <script>
    window.onload = function() {
      if (typeof SwaggerUIBundle === "undefined") {
        document.getElementById("swagger-ui").innerHTML = "<div style='padding:16px;font-family:Segoe UI,Arial,sans-serif;'>Failed to load Swagger UI assets from CDN. Check network access and refresh.</div>";
        return;
      }

      window.ui = SwaggerUIBundle({
        url: "/openapi.json",
        dom_id: '#swagger-ui',
        deepLinking: true,
        presets: [
          SwaggerUIBundle.presets.apis,
          SwaggerUIBundle.SwaggerUIStandalonePreset
        ],
        plugins: [
          SwaggerUIBundle.plugins.DownloadUrl
        ],
        layout: "BaseLayout"
      })
    }
  </script>
  </body>
</html>
        """
        self.send_response(200)
        self.send_header("Content-type", "text/html")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))

    def _send_json(self, data: dict, status: int = 200) -> None:
        """Send JSON response."""
        self.send_response(status)
        self.send_header("Content-type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()
        self.wfile.write(json.dumps(data, default=str).encode("utf-8"))

    def _send_redirect(self, location: str) -> None:
        """Send redirect response."""
        self.send_response(302)
        self.send_header("Location", location)
        self.end_headers()


def start_health_api_server(host: str, port: int, root_dir: Path) -> threading.Thread:
    """Start the health API server in a background thread.
    
    Args:
        host: Host to bind to
        port: Port to bind to
        root_dir: Root directory of the project
        
    Returns:
        Thread object (already started)
    """
    HealthApiHandler.root_dir = root_dir
    HealthApiHandler.api_router = HealthApiRouter(HealthApiControllers(root_dir))

    server = HTTPServer((host, port), HealthApiHandler)
    
    def run_server():
        print(f"[HEALTH API] Starting on http://{host}:{port}/docs")
        server.serve_forever()

    thread = threading.Thread(target=run_server, daemon=True)
    thread.start()
    
    return thread
