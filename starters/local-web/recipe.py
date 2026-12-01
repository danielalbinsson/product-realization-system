"""Reviewed stdlib-only check recipe; setup snapshots these bytes into Git metadata."""
from __future__ import annotations

from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import secrets
import subprocess
import sys
import tempfile
import time


def compile_source():
    root = Path.cwd().resolve()
    files = sorted(set(root.glob("*.py")) | set((root / "tests").rglob("*.py")))
    if not files:
        raise RuntimeError("There are no Python source files to check.")
    for path in files:
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise RuntimeError("Source check refuses files outside this project.")
        compile(path.read_bytes(), str(path), "exec")
    print(json.dumps({"check": "compile", "files": len(files), "passed": True}))


def unit_tests():
    result = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                            capture_output=True, text=True, timeout=120)
    print(result.stdout, end="")
    print(result.stderr, end="", file=sys.stderr)
    if result.returncode:
        raise SystemExit(result.returncode)
    if "Ran 0 tests" in result.stderr or "Ran 0 test" in result.stderr:
        raise RuntimeError("At least one actual test must run.")


def smoke():
    process = None
    port = None
    with tempfile.TemporaryFile(mode="w+b") as output, tempfile.TemporaryFile(mode="w+b") as errors:
        try:
            # Inherit the outer host check's process group. Its timeout must
            # still be able to stop this child if the recipe is interrupted.
            nonce = secrets.token_hex(24)
            process = subprocess.Popen([sys.executable, "app.py", "--port", "0"], stdout=output, stderr=errors,
                                       env={**os.environ, "DELIVERY_SMOKE_TOKEN": nonce})
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                output.seek(0)
                line = output.read(4097).split(b"\n", 1)[0]
                if len(line) > 4096:
                    raise RuntimeError("Server startup output exceeded its bound.")
                if line:
                    try:
                        value = json.loads(line)
                        if type(value.get("port")) is int and 1 <= value["port"] <= 65535:
                            port = value["port"]
                            break
                    except (ValueError, AttributeError):
                        pass
                if process.poll() is not None:
                    raise RuntimeError("Server exited before reporting a bound local port.")
                time.sleep(0.02)
            if port is None:
                raise RuntimeError("Server did not become ready within ten seconds.")
            connection = HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                connection.request("GET", "/")
                response = connection.getresponse()
                body = response.read(65537)
                if response.status != 200 or b"<html" not in body.lower() or len(body) > 65536:
                    raise RuntimeError("The local app did not serve a bounded HTML document successfully.")
                connection.request("GET", "/health")
                health = connection.getresponse()
                health_body = health.read(4097)
                if health.status != 200 or len(health_body) > 4096 or json.loads(health_body).get("smoke_token") != nonce:
                    raise RuntimeError("The HTTP response did not come from this smoke server invocation.")
            finally:
                connection.close()
        finally:
            if process is not None:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=2)
                else:
                    process.wait(timeout=2)
    if port is not None:
        with socket.socket() as probe:
            probe.settimeout(0.3)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                raise RuntimeError("Smoke server port is still accepting connections after cleanup.")
    print(json.dumps({"check": "smoke", "server_started": True, "http_status": 200, "server_stopped": True}))


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"compile", "unit", "smoke"}:
        raise SystemExit("Choose the frozen compile, unit or smoke check.")
    {"compile": compile_source, "unit": unit_tests, "smoke": smoke}[sys.argv[1]]()
