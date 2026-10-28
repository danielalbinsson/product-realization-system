#!/usr/bin/env python3
"""Validate the core's own contracts against their fixtures.

Three things, each of which would otherwise rot silently:

  1. lifecycle/stages.yaml parses, declares the seven stages, and every gate is well formed.
  2. Every fixture .delivery/config.yaml satisfies config/config.schema.json, and names
     only stage ids that lifecycle/stages.yaml declares.
  3. Every line of every fixture evidence trail satisfies evidence/schema/event.schema.json.

Fixtures exist so these schemas are exercised from the first commit rather than from the
first project that happens to break them.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_STAGES = [
    "discovery",
    "requirements",
    "architecture",
    "implementation",
    "verification",
    "release",
    "outcomes",
]

errors: list[str] = []
checks = 0


def fail(msg: str) -> None:
    errors.append(msg)


def load_schema(rel: str) -> Draft202012Validator:
    schema = json.loads((ROOT / rel).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def check_stages() -> list[str]:
    global checks
    doc = yaml.safe_load((ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))
    ids = [s["id"] for s in doc["stages"]]
    checks += 1

    if ids != EXPECTED_STAGES:
        fail(f"lifecycle/stages.yaml: stages are {ids}, expected {EXPECTED_STAGES}")

    for stage in doc["stages"]:
        where = f"lifecycle/stages.yaml[{stage['id']}]"
        for field in ("name", "purpose", "role", "inputs", "outputs", "gate", "human_decision"):
            if field not in stage:
                fail(f"{where}: missing '{field}'")
        gate = stage.get("gate") or {}
        if not gate.get("criteria"):
            fail(f"{where}: gate declares no criteria — an unfalsifiable gate is not a gate")
        if "blocking" not in gate:
            fail(f"{where}: gate does not say whether it blocks")

    release = next((s for s in doc["stages"] if s["id"] == "release"), {})
    if (release.get("human_decision") or {}).get("required") is not True:
        fail("lifecycle/stages.yaml[release]: the release decision must require a human")

    return ids


def check_configs(stage_ids: list[str]) -> None:
    global checks
    validator = load_schema("config/config.schema.json")
    found = sorted(ROOT.glob("fixtures/**/config.yaml"))
    if not found:
        fail("no fixture config found under fixtures/ — the config schema is untested")

    for path in found:
        rel = path.relative_to(ROOT).as_posix()
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        checks += 1
        for err in sorted(validator.iter_errors(doc), key=lambda e: list(e.path)):
            loc = "/".join(str(p) for p in err.path) or "<root>"
            fail(f"{rel}: {loc}: {err.message}")
        for sid in (doc.get("stages") or {}):
            if sid not in stage_ids:
                fail(f"{rel}: stage '{sid}' is not declared in lifecycle/stages.yaml")


def check_evidence() -> None:
    global checks
    validator = load_schema("evidence/schema/event.schema.json")
    found = sorted(ROOT.glob("fixtures/**/*.jsonl"))
    if not found:
        fail("no fixture evidence trail found under fixtures/ — the event schema is untested")

    for path in found:
        rel = path.relative_to(ROOT).as_posix()
        seen: set[str] = set()
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            checks += 1
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                fail(f"{rel}:{lineno}: not valid JSON — {exc}")
                continue
            for err in sorted(validator.iter_errors(event), key=lambda e: list(e.path)):
                loc = "/".join(str(p) for p in err.path) or "<root>"
                fail(f"{rel}:{lineno}: {loc}: {err.message}")
            eid = event.get("event_id")
            if eid in seen:
                fail(f"{rel}:{lineno}: duplicate event_id '{eid}' — the trail is append-only")
            seen.add(eid)


def main() -> int:
    stage_ids = check_stages()
    check_configs(stage_ids)
    check_evidence()

    if errors:
        print(f"validate: {len(errors)} problem(s)\n")
        for e in errors:
            print(f"  {e}")
        return 1

    print(f"validate: clean — {checks} check(s) across stages, config and evidence")
    return 0


if __name__ == "__main__":
    sys.exit(main())
