#!/usr/bin/env python3
"""Prove config/config.schema.json's `core_version` pattern accepts SemVer-with-prerelease
and still rejects malformed versions (M1-1 finding #3, closed in M1-2).

The core's own VERSION carries a milestone suffix (`0.1.0-m0`), and ADR-0001's upgrade path
is "bump core_version and re-run apply" — which could never produce an exact match while the
schema pinned `core_version` to bare `\\d+.\\d+.\\d+`. A pattern loosened without a test for
what it still rejects is just a weaker pattern; this is that test. Same discipline as
tools/test_negative.py: accept and reject cases are both mandatory.

Run: python tools/test_core_version.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from validate import ROOT, load_schema  # noqa: E402

# The surrounding configuration every case shares. Only `core_version` is under test.
BASE: dict[str, Any] = {
    "schema_version": 1,
    "project": {"key": "case", "name": "Core version case"},
    "repository": {
        "forge": "github",
        "owner": "example-owner",
        "name": "example-repo",
        "default_branch": "main",
    },
    "stages": {},
}

ACCEPT = [
    "0.1.0",
    "0.1.0-m0",  # the core's actual VERSION today
    "1.2.3-alpha",
    "1.2.3-alpha.1",
    "12.34.56-rc.10",
    "1.0.0-0.3.7",
]

REJECT = [
    "",
    "0.1",
    "0.1.0.0",
    "v0.1.0",
    "0.1.0+build.1",  # build metadata is not part of the chosen pattern
    "0.1.0-",
    "0.1.0_rc",
    "x.y.z",
    "0.1.0-m0 ",  # trailing whitespace
]

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


def errors_for(value: str) -> list[str]:
    validator = load_schema("config/config.schema.json")
    doc = dict(BASE)
    doc["core_version"] = value
    return [e.message for e in validator.iter_errors(doc) if list(e.path) == ["core_version"]]


def main() -> int:
    for v in ACCEPT:
        errs = errors_for(v)
        record(not errs, f"core_version={v!r} — must be accepted", str(errs))

    for v in REJECT:
        errs = errors_for(v)
        record(bool(errs), f"core_version={v!r} — must be rejected", "schema accepted it")

    real_version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    errs = errors_for(real_version)
    record(
        not errs,
        f"the core's own VERSION ({real_version!r}) must satisfy its own schema",
        str(errs),
    )

    if failures:
        print(f"test_core_version: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        return 1

    print(f"test_core_version: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
