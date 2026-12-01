#!/usr/bin/env python3
"""Render a local recipe for explicit operator registration/review; never execute it."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


def recipe(*, python: str, cargo: str, binary="target/debug/sherlock"):
    root = Path(__file__).resolve().parent
    return {
        "schema_version": 1,
        "id": "native-port-filter",
        "title": "Verify native port filtering and refresh",
        "description": "Guided native owner/CLI comparison and manual/Live refresh against known owned loopback listeners. User actions are checked against owned-window captures and OCR, not accepted as text attestations.",
        "effects": [
            "Build the current local candidate with Cargo --locked --offline; product source must remain unchanged.",
            "Compile the bundled Swift observation helper with the installed macOS SDK; read existing screenshot permission without requesting or changing it.",
            "Open one owned native application window; the user performs its controls because synthetic Accessibility input is unavailable or unnecessary.",
            "Start two owned Python listeners bound only to 127.0.0.1 on OS-assigned ports; stop and replace only the target fixture while preserving the control.",
            "Capture only the owned native application window and run local Vision OCR; record exact CLI results, binary hash and captured observations in protected local evidence.",
            "Close and reap the owned app/fixtures on completion, cancellation, timeout or failure. This does not approve scope, resume QA, accept a candidate or publish anything.",
        ],
        "checks": [
            {"id": "native-owner-match", "title": "Native filtered PID agrees with known listener and CLI; unrelated control excluded"},
            {"id": "manual-refresh", "title": "Paused native snapshot retains stopped owner until guided manual refresh, then removes it with filters unchanged"},
            {"id": "live-refresh", "title": "Native Live refresh removes the replacement stopped owner within 15 seconds with filters unchanged and control alive"},
        ],
        "argv": [python, "{recipe_root}/port_filter.py", "--target", "{target}", "--output", "{output}",
                 "--capture-helper", "{recipe_root}/macos_capture.swift", "--binary", binary,
                 "--build-argv-json", json.dumps([cargo, "build", "--locked", "--offline"]), "--timeout-seconds", "900"],
        "files": [{"source": str(root / name), "path": name} for name in ("port_filter.py", "macos_capture.swift")],
        "timeout_seconds": 930,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--cargo", required=True)
    parser.add_argument("--binary", default="target/debug/sherlock")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    value = json.dumps(recipe(python=args.python, cargo=args.cargo, binary=args.binary), indent=2) + "\n"
    if args.output:
        args.output.write_text(value)
    else:
        print(value, end="")


if __name__ == "__main__":
    main()
