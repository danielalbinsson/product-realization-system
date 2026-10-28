"""Append events to a target repository's `.delivery/evidence/*.jsonl` trail.

The trail is append-only and never truncated (ADR-0003): `ensure_trail` creates it empty if
absent and otherwise leaves it alone, and `append` only ever adds a line.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def ensure_trail(trail_path: Path) -> None:
    trail_path.parent.mkdir(parents=True, exist_ok=True)
    if not trail_path.exists():
        trail_path.write_text("", encoding="utf-8")


def append(trail_path: Path, event: dict[str, Any]) -> None:
    with trail_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, sort_keys=True) + "\n")


def digest_of_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def last_override_digest(trail_path: Path, override: str) -> str | None:
    """The digest recorded by the most recent `core.override_used` event for `override`.

    Re-reading the trail to find this is what lets `apply` tell "this override was already
    recorded, unchanged" apart from "this override is new, or changed since it was last
    recorded" — without it, every apply would re-emit the event and the override count ADR-0001
    relies on would just track how many times `apply` ran, not how many overrides exist.
    """
    if not trail_path.exists():
        return None
    digest: str | None = None
    for line in trail_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("type") == "core.override_used" and event.get("override") == override:
            digest = (event.get("artifact") or {}).get("digest")
    return digest


def new_run_id(prefix: str = "apply") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def base_event(*, project: str, run: str, event_type: str, core_version: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "event_id": str(uuid.uuid4()),
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "project": project,
        "run": run,
        "type": event_type,
        "actor": {"kind": "system"},
        "core_version": core_version,
    }
