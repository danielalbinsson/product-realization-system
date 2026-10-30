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
    declares, and nothing checks that a `stage.exited`/`gate.evaluated`/`human.intervened`/
    `rework.started` event correlates with a `stage.entered` at all — every line is validated
    in isolation.

A follow-up round (PRO-7) rejected the first fix for that last gap: it required a prior
*unmatched stage.entered in the same run*, which equates one stage execution with one agent
run. That is false — a stage can span multiple runs (a CI job resumes it, a human reviews it
after the agent run ended), and the documented failure handoff (`stage.entered` ->
`stage.exited(outcome=fail)` -> `rework.started`) records the last event *after* the stage has
already closed. The acceptance tests below pin both of those as valid; the rejection tests
alongside them pin down what is still, correctly, rejected as orphaned.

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
    """A `stage.entered` for the same run and stage precedes the `gate.evaluated` here so the
    only thing this line can be flagged for is the unknown gate id — without it, M1-6's
    cross-event referential-integrity check (a gate.evaluated needs a prior stage.entered in
    its own run) would also flag the line, for an unrelated reason, and this test would pass
    for the wrong reason if the gate-id check itself ever regressed."""
    validator = load_schema("evidence/schema/event.schema.json")
    gates = known_gate_ids()
    assert "no-such-gate-id-exists" not in gates
    entered = (
        '{"schema_version": 1, "event_id": "evt-0002-entered", '
        '"at": "2026-10-28T09:59:00Z", "project": "pilot-a", "run": "run-1", '
        '"type": "stage.entered", "stage": "discovery"}'
    )
    line = (
        '{"schema_version": 1, "event_id": "evt-0002-unknown-gate", '
        '"at": "2026-10-28T10:00:00Z", "project": "pilot-a", "run": "run-1", '
        '"type": "gate.evaluated", "stage": "discovery", '
        '"gate": "no-such-gate-id-exists", "outcome": "pass"}'
    )
    problems = evidence_problems([entered, line], "fixtures/trail.jsonl", validator)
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


def test_accept_stage_spanning_multiple_runs() -> None:
    """A stage execution is not one agent run. The schema's `run` groups events from one run
    or CI job, not from one stage's lifetime — a human reviewing a stage, a CI job resuming a
    stage, or the system evaluating a gate after the agent run ended all legitimately name a
    different `run` than the one that opened the stage. The sponsor rejected a version of this
    check that required a prior *unmatched stage.entered in the same run*; this pins the
    rejection down as a regression test."""
    validator = load_schema("evidence/schema/event.schema.json")
    entered = (
        '{"schema_version": 1, "event_id": "evt-0005-entered", '
        '"at": "2026-10-28T09:00:00Z", "project": "pilot-a", "run": "run-a", '
        '"type": "stage.entered", "stage": "requirements"}'
    )
    intervened = (
        '{"schema_version": 1, "event_id": "evt-0005-intervened", '
        '"at": "2026-10-28T09:05:00Z", "project": "pilot-a", "run": "run-b", '
        '"type": "human.intervened", "stage": "requirements", "reason": '
        '"decision:approve-measures — approved"}'
    )
    exited = (
        '{"schema_version": 1, "event_id": "evt-0005-exited", '
        '"at": "2026-10-28T09:10:00Z", "project": "pilot-a", "run": "run-c", '
        '"type": "stage.exited", "stage": "requirements", "outcome": "pass"}'
    )
    problems = evidence_problems([entered, intervened, exited], "fixtures/trail.jsonl", validator)
    record(
        not problems,
        "accept: a stage entered in one run may be intervened on and exited by other runs",
        f"evidence_problems() flagged a stage spanning three runs as if it were orphaned: {problems}",
    )


def test_accept_documented_failure_sequence() -> None:
    """The documented failure handoff (SKILL.md, evidence-recording): a stage exits with
    `outcome: fail`, and `rework.started` records the decision to redo work. By the time
    `rework.started` is recorded the stage it concerns has already closed — it must not need
    a still-open stage.entered in the same run to be accepted."""
    validator = load_schema("evidence/schema/event.schema.json")
    entered = (
        '{"schema_version": 1, "event_id": "evt-0006-entered", '
        '"at": "2026-10-28T10:00:00Z", "project": "pilot-a", "run": "run-1", '
        '"type": "stage.entered", "stage": "verification"}'
    )
    exited_fail = (
        '{"schema_version": 1, "event_id": "evt-0006-exited", '
        '"at": "2026-10-28T10:05:00Z", "project": "pilot-a", "run": "run-1", '
        '"type": "stage.exited", "stage": "verification", "outcome": "fail"}'
    )
    rework = (
        '{"schema_version": 1, "event_id": "evt-0006-rework", '
        '"at": "2026-10-28T10:06:00Z", "project": "pilot-a", "run": "run-2", '
        '"type": "rework.started", "stage": "verification", "reason": '
        '"Verification gate failed: AC-3 uncovered"}'
    )
    problems = evidence_problems([entered, exited_fail, rework], "fixtures/trail.jsonl", validator)
    record(
        not problems,
        "accept: stage.entered -> stage.exited(outcome=fail) -> rework.started must validate",
        f"evidence_problems() flagged the documented failure sequence as invalid: {problems}",
    )


def test_reject_stage_entered_twice_without_exit() -> None:
    """A second stage.entered for a stage still open is not legal — a stage execution does not
    overlap itself. Dropping the per-run key must not also drop this check."""
    validator = load_schema("evidence/schema/event.schema.json")
    first = (
        '{"schema_version": 1, "event_id": "evt-0007-first", '
        '"at": "2026-10-28T11:00:00Z", "project": "pilot-a", "run": "run-1", '
        '"type": "stage.entered", "stage": "discovery"}'
    )
    second = (
        '{"schema_version": 1, "event_id": "evt-0007-second", '
        '"at": "2026-10-28T11:01:00Z", "project": "pilot-a", "run": "run-2", '
        '"type": "stage.entered", "stage": "discovery"}'
    )
    problems = evidence_problems([first, second], "fixtures/trail.jsonl", validator)
    record(
        bool(problems),
        "reject: a second stage.entered before the first exits must be flagged",
        "evidence_problems() accepted two open stage.entered events for the same stage",
    )


def test_reject_rework_for_a_stage_never_entered() -> None:
    """A genuinely orphaned event: rework.started naming a stage the trail never shows
    entering, in any run, at any point. This is what the referential-integrity check exists
    to catch — relaxing the same-run requirement must not relax this away too."""
    validator = load_schema("evidence/schema/event.schema.json")
    line = (
        '{"schema_version": 1, "event_id": "evt-0008-orphan-rework", '
        '"at": "2026-10-28T12:00:00Z", "project": "pilot-a", "run": "run-1", '
        '"type": "rework.started", "stage": "architecture", "reason": "no such stage ever ran"}'
    )
    problems = evidence_problems([line], "fixtures/trail.jsonl", validator)
    record(
        bool(problems),
        "reject: rework.started for a stage with no stage.entered anywhere must be flagged",
        "evidence_problems() accepted rework.started for a stage never entered in the trail",
    )


def test_reject_stage_entered_with_no_stage() -> None:
    """M1-6 follow-up: the schema's `allOf` requires `stage` for gate.evaluated,
    human.intervened and rework.started, but not for stage.entered/stage.exited — the two
    event types whose whole purpose is naming a stage. Tightening the schema's `required`
    needs a version bump (ADR-0003: M0 is a compatibility surface), so this is enforced in
    evidence_problems() instead."""
    validator = load_schema("evidence/schema/event.schema.json")
    line = (
        '{"schema_version": 1, "event_id": "evt-0004-no-stage", '
        '"at": "2026-10-28T10:00:00Z", "project": "pilot-a", "run": "run-1", '
        '"type": "stage.entered"}'
    )
    problems = evidence_problems([line], "fixtures/trail.jsonl", validator)
    record(
        bool(problems),
        "reject: stage.entered with no 'stage' field must be flagged",
        "evidence_problems() accepted a stage.entered naming no stage — the schema does not "
        "require 'stage' for stage.entered/stage.exited, so nothing else catches this",
    )


# ---------------------------------------------------------------------------
# M1-10: human decisions are two correlated events (ADR-0002 amendment).
# ---------------------------------------------------------------------------


def _decision_line(event_id: str, etype: str, decision: dict, *, stage: str = "release") -> str:
    import json as _json

    event = {
        "schema_version": 1,
        "event_id": event_id,
        "at": "2026-10-29T12:00:00Z",
        "project": "pilot-a",
        "run": "run-1",
        "type": etype,
        "stage": stage,
        "decision": decision,
    }
    return _json.dumps(event, sort_keys=True)


_ENTERED_RELEASE = (
    '{"schema_version": 1, "event_id": "evt-enter-release", "at": "2026-10-29T11:59:00Z", '
    '"project": "pilot-a", "run": "run-1", "type": "stage.entered", "stage": "release"}'
)

_OPEN_DECISION = {
    "id": "dec-1",
    "prompt": "Ship it?",
    "options": ["yes", "no"],
    "request_key": "approve-release:commit-aaa:attempt-1",
}


def test_accept_decision_requested_and_answered() -> None:
    validator = load_schema("evidence/schema/event.schema.json")
    lines = [
        _ENTERED_RELEASE,
        _decision_line("evt-dec-req", "human.decision_requested", _OPEN_DECISION),
        _decision_line("evt-dec-ans", "human.decision_answered", {**_OPEN_DECISION, "selected_option_id": "yes"}),
    ]
    problems = evidence_problems(lines, "fixtures/trail.jsonl", validator)
    record(not problems, "accept: a requested decision followed by its answer is valid", str(problems))


def test_accept_decision_requested_and_never_answered() -> None:
    """A decision nobody has answered yet is the normal state of a paused run, not a defect.
    Same asymmetry as stage.entered with no stage.exited."""
    validator = load_schema("evidence/schema/event.schema.json")
    lines = [_ENTERED_RELEASE, _decision_line("evt-dec-req", "human.decision_requested", _OPEN_DECISION)]
    problems = evidence_problems(lines, "fixtures/trail.jsonl", validator)
    record(not problems, "accept: a decision opened and not yet answered is valid", str(problems))


def test_reject_decision_answered_with_no_request() -> None:
    validator = load_schema("evidence/schema/event.schema.json")
    lines = [
        _ENTERED_RELEASE,
        _decision_line("evt-dec-ans", "human.decision_answered", {**_OPEN_DECISION, "selected_option_id": "yes"}),
    ]
    problems = evidence_problems(lines, "fixtures/trail.jsonl", validator)
    record(bool(problems), "reject: an answer with no prior request must be flagged", str(problems))


def test_reject_decision_answered_twice() -> None:
    """The double-count the port's own guard prevents, checked again at the trail, because a
    trail can also be written by hand or by an adapter that bypasses the port."""
    validator = load_schema("evidence/schema/event.schema.json")
    answered = {**_OPEN_DECISION, "selected_option_id": "yes"}
    lines = [
        _ENTERED_RELEASE,
        _decision_line("evt-dec-req", "human.decision_requested", _OPEN_DECISION),
        _decision_line("evt-dec-ans-1", "human.decision_answered", answered),
        _decision_line("evt-dec-ans-2", "human.decision_answered", answered),
    ]
    problems = evidence_problems(lines, "fixtures/trail.jsonl", validator)
    record(bool(problems), "reject: the same decision answered twice must be flagged", str(problems))


def test_reject_decision_answered_with_an_unoffered_option() -> None:
    validator = load_schema("evidence/schema/event.schema.json")
    lines = [
        _ENTERED_RELEASE,
        _decision_line("evt-dec-req", "human.decision_requested", _OPEN_DECISION),
        _decision_line("evt-dec-ans", "human.decision_answered", {**_OPEN_DECISION, "selected_option_id": "maybe"}),
    ]
    problems = evidence_problems(lines, "fixtures/trail.jsonl", validator)
    record(bool(problems), "reject: an answer naming an option that was never offered must be flagged", str(problems))


def test_reject_decision_requested_for_a_stage_never_entered() -> None:
    validator = load_schema("evidence/schema/event.schema.json")
    lines = [_decision_line("evt-dec-req", "human.decision_requested", _OPEN_DECISION, stage="release")]
    problems = evidence_problems(lines, "fixtures/trail.jsonl", validator)
    record(bool(problems), "reject: a decision in a stage the trail never entered must be flagged", str(problems))


def test_reject_duplicate_decision_id() -> None:
    validator = load_schema("evidence/schema/event.schema.json")
    lines = [
        _ENTERED_RELEASE,
        _decision_line("evt-dec-req-1", "human.decision_requested", _OPEN_DECISION),
        _decision_line("evt-dec-req-2", "human.decision_requested", _OPEN_DECISION),
    ]
    problems = evidence_problems(lines, "fixtures/trail.jsonl", validator)
    record(bool(problems), "reject: two decisions sharing one id must be flagged — ids are the correlation key", str(problems))


# ---------------------------------------------------------------------------
# PRO-18: a decision attempt has an identity of its own, and the trail must show it.
# ---------------------------------------------------------------------------


def test_reject_decision_requested_with_no_request_key() -> None:
    """A requested event with no attempt identity cannot be told apart from any other asking
    of the same question, which is the hole `request_key` exists to close."""
    validator = load_schema("evidence/schema/event.schema.json")
    keyless = {k: v for k, v in _OPEN_DECISION.items() if k != "request_key"}
    lines = [_ENTERED_RELEASE, _decision_line("evt-dec-req", "human.decision_requested", keyless)]
    problems = evidence_problems(lines, "fixtures/trail.jsonl", validator)
    record(bool(problems), "reject: a decision carrying no request_key must be flagged", str(problems))


def test_reject_one_request_key_opening_two_decisions() -> None:
    """The duplicate a retry used to leave behind: one attempt, two decisions on the platform,
    two request events. The ledger would count one human decision as two."""
    validator = load_schema("evidence/schema/event.schema.json")
    lines = [
        _ENTERED_RELEASE,
        _decision_line("evt-dec-req-1", "human.decision_requested", _OPEN_DECISION),
        _decision_line("evt-dec-req-2", "human.decision_requested", {**_OPEN_DECISION, "id": "dec-2"}),
    ]
    problems = evidence_problems(lines, "fixtures/trail.jsonl", validator)
    record(
        any("request_key" in p for p in problems),
        "reject: one request_key opening two different decisions must be flagged",
        str(problems),
    )


def test_accept_two_attempts_with_identical_wording_but_distinct_keys() -> None:
    """The other half, and the one a stricter rule would break: asking the same question again
    is not a defect. `approve-release` is word-for-word identical every time it is asked, so a
    second attempt after rework looks exactly like the first apart from its key — and must be
    accepted, or the trail could not record a re-approval at all."""
    validator = load_schema("evidence/schema/event.schema.json")
    second = {
        **_OPEN_DECISION,
        "id": "dec-2",
        "request_key": "approve-release:commit-bbb:attempt-1",
    }
    lines = [
        _ENTERED_RELEASE,
        _decision_line("evt-dec-req-1", "human.decision_requested", _OPEN_DECISION),
        _decision_line("evt-dec-ans-1", "human.decision_answered", {**_OPEN_DECISION, "selected_option_id": "yes"}),
        _decision_line("evt-dec-req-2", "human.decision_requested", second),
        _decision_line("evt-dec-ans-2", "human.decision_answered", {**second, "selected_option_id": "yes"}),
    ]
    problems = evidence_problems(lines, "fixtures/trail.jsonl", validator)
    record(
        not problems,
        "accept: two attempts with identical wording and distinct request keys are valid",
        str(problems),
    )


def test_reject_answer_naming_another_attempts_request_key() -> None:
    """An answer has to name the attempt it answers. A `decision_answered` whose key belongs
    to a different decision is the stale-approval defect written straight into the trail."""
    validator = load_schema("evidence/schema/event.schema.json")
    second = {**_OPEN_DECISION, "id": "dec-2", "request_key": "approve-release:commit-bbb:attempt-1"}
    lines = [
        _ENTERED_RELEASE,
        _decision_line("evt-dec-req-1", "human.decision_requested", _OPEN_DECISION),
        _decision_line("evt-dec-req-2", "human.decision_requested", second),
        # Answers dec-2, but under dec-1's attempt key.
        _decision_line(
            "evt-dec-ans",
            "human.decision_answered",
            {**second, "request_key": _OPEN_DECISION["request_key"], "selected_option_id": "yes"},
        ),
    ]
    problems = evidence_problems(lines, "fixtures/trail.jsonl", validator)
    record(
        any("request_key" in p for p in problems),
        "reject: an answer carrying another attempt's request_key must be flagged",
        str(problems),
    )


def main() -> int:
    test_reject_non_timestamp_at_field()
    test_reject_gate_evaluated_with_unknown_gate_id()
    test_reject_stage_exited_with_no_matching_entered()
    test_accept_stage_spanning_multiple_runs()
    test_accept_documented_failure_sequence()
    test_reject_stage_entered_twice_without_exit()
    test_reject_rework_for_a_stage_never_entered()
    test_reject_stage_entered_with_no_stage()
    test_accept_decision_requested_and_answered()
    test_accept_decision_requested_and_never_answered()
    test_reject_decision_answered_with_no_request()
    test_reject_decision_answered_twice()
    test_reject_decision_answered_with_an_unoffered_option()
    test_reject_decision_requested_for_a_stage_never_entered()
    test_reject_duplicate_decision_id()
    test_reject_decision_requested_with_no_request_key()
    test_reject_one_request_key_opening_two_decisions()
    test_accept_two_attempts_with_identical_wording_but_distinct_keys()
    test_reject_answer_naming_another_attempts_request_key()

    if failures:
        print(f"test_evidence_integrity: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        return 1

    print(f"test_evidence_integrity: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
