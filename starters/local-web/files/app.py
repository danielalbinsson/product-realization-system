"""Local web starter. The factory implements the requested first feature separately."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path

PROJECT_NAME = __PROJECT_NAME_PY__
ROOT = Path(__file__).resolve().parent


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def send_bytes(self, status: int, data: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        files = {"/": ("index.html", "text/html; charset=utf-8"),
                 "/static/style.css": ("style.css", "text/css; charset=utf-8"),
                 "/static/app.js": ("app.js", "text/javascript; charset=utf-8")}
        if self.path == "/health":
            health = {"status": "ok", "project": PROJECT_NAME}
            if os.environ.get("DELIVERY_SMOKE_TOKEN"):
                health["smoke_token"] = os.environ["DELIVERY_SMOKE_TOKEN"]
            self.send_bytes(200, json.dumps(health).encode(), "application/json")
        elif self.path in files:
            name, content_type = files[self.path]
            self.send_bytes(200, (ROOT / "static" / name).read_bytes(), content_type)
        else:
            self.send_bytes(404, b"Not found", "text/plain; charset=utf-8")


def make_server(port: int = 0) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run this project locally.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    server = make_server(args.port)
    print(json.dumps({"port": server.server_address[1]}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
