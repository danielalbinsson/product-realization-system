#!/usr/bin/env python3
"""PRO-5 adversarial review: can an event pass evidence/schema/event.schema.json and still be
unusable for the measurements ADR-0003 promises?

Each case below is schema-valid today — `evidence_problems` in tools/validate.py currently
reports zero problems for all three — and each one breaks a concrete claim ADR-0003 makes:

  * the `at` field is "the source of all elapsed-time measures", but the schema's
    `"format": "date-time"` is never enforced because `tools/validate.py` builds its
    `Draft202012Validator` without a `format_checker`;
  * the schema is frozen "so project A and B produce comparable data", but nothing checks a
    `gate.evaluated` event's `gate` id against the gate ids `lifecycle/stages.yaml` actually
    declares, and nothing checks that a `stage.exited` event has a matching `stage.entered`
    in the same run — every line is validated in isolation.

Run: python tools/test_evidence_integrity.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from validate import evidence_problems, load_schema  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


def known_gate_ids() -> set[str]:
    doc = yaml.safe_load((ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))
    return {s["gate"]["id"] for s in doc["stages"]}


def test_reject_non_timestamp_at_field() -> None:
    validator = load_schema("evidence/schema/event.schema.json")
    line = (
        '{"schema_version": 1, "event_id": "evt-0001-not-a-real-timestamp", '
        '"at": "definitely not an RFC3339 timestamp", "project": "pilot-a", '
        '"run": "run-1", "type": "stage.entered", "stage": "discovery"}'
    )
    problems = evidence_problems([line], "fixtures/trail.jsonl", validator)
    record(
        bool(problems),
        "reject: an 'at' value that is not an RFC3339 timestamp must be flagged",
        "evidence_problems() reported no problems for a garbage 'at' field — the schema "
        "declares format: date-time but it is never enforced (Draft202012Validator is "
        "constructed without a format_checker in tools/validate.py:load_schema)",
    )


def test_reject_gate_evaluated_with_unknown_gate_id() -> None:
    validator = load_schema("evidence/schema/event.schema.json")
    gates = known_gate_ids()
    assert "no-such-gate-id-exists" not in gates
    line = (
        '{"schema_version": 1, "event_id": "evt-0002-unknown-gate", '
        '"at": "2026-10-28T10:00:00Z", "project": "pilot-a", "run": "run-1", '
        '"type": "gate.evaluated", "stage": "discovery", '
        '"gate": "no-such-gate-id-exists", "outcome": "pass"}'
    )
    problems = evidence_problems([line], "fixtures/trail.jsonl", validator)
    record(
        bool(problems),
        "reject: gate.evaluated naming a gate id that exists in no stage must be flagged",
        f"evidence_problems() accepted a made-up gate id; known gate ids are {sorted(gates)}",
    )


def test_reject_stage_exited_with_no_matching_entered() -> None:
    validator = load_schema("evidence/schema/event.schema.json")
    # A lone stage.exited for 'release' in a run that never recorded entering it.
    line = (
        '{"schema_version": 1, "event_id": "evt-0003-orphan-exit", '
        '"at": "2026-10-28T10:00:00Z", "project": "pilot-a", "run": "run-1", '
        '"type": "stage.exited", "stage": "release"}'
    )
    problems = evidence_problems([line], "fixtures/trail.jsonl", validator)
    record(
        bool(problems),
        "reject: stage.exited with no matching stage.entered in the same run must be flagged",
        "evidence_problems() has no cross-event check at all — every line is validated in "
        "isolation against the schema and nothing else",
    )


def main() -> int:
    test_reject_non_timestamp_at_field()
    test_reject_gate_evaluated_with_unknown_gate_id()
    test_reject_stage_exited_with_no_matching_entered()

    if failures:
        print(f"test_evidence_integrity: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        return 1

    print(f"test_evidence_integrity: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
