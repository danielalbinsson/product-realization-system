#!/usr/bin/env python3
"""The stage runner (PRO-14): a stage genuinely enters, gates, pauses, resumes, and exits.

Five PRs declared the seven stages and built everything one needs to run; this is the first
suite that actually runs one, against `FakeAdapter` — the one adapter everything in this repo
tests the port's contract against (ADR-0002). Same discipline as the rest of this programme's
test suites: accept and reject cases both, so a runner that refused everything could not pass
this file by doing nothing.

Run: python tools/test_stage_runner.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import yaml  # noqa: E402

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from delivery.orchestration.port import DecisionOption  # noqa: E402
from delivery.stages import effective_gate  # noqa: E402
from delivery import stage_runner as runner  # noqa: E402
from validate import (  # noqa: E402
    evidence_problems,
    gate_result_problems,
    gate_specs_by_id,
    load_schema,
)

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


# ---------------------------------------------------------------------------
# Shared fixtures: the core's own lifecycle/stages.yaml and gate specs.
# ---------------------------------------------------------------------------

_STAGES_DOC = yaml.safe_load((ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))
_CORE_STAGES = {s["id"]: s for s in _STAGES_DOC["stages"]}
_GATE_SPECS = gate_specs_by_id(list(_CORE_STAGES.values()), ROOT)


def _gate_for(stage_id: str) -> dict:
    stage = _CORE_STAGES[stage_id]
    spec = _GATE_SPECS[stage["gate"]["id"]]
    return effective_gate(stage, None, spec)


def _all_pass(verdicts_for: Sequence[str]) -> list[runner.CriterionVerdict]:
    return [runner.CriterionVerdict(id=cid, verdict="pass") for cid in verdicts_for]


def _criterion_ids(gate: dict) -> list[str]:
    return [c["id"] for c in gate["criteria"]]


def _new_trail(tmp: Path) -> Path:
    return tmp / "trail.jsonl"


def _event_validator():
    return load_schema("evidence/schema/event.schema.json")


def _trail_events(trail_path: Path) -> list[dict]:
    if not trail_path.exists():
        return []
    return [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _assert_trail_valid(trail_path: Path, label: str) -> None:
    lines = trail_path.read_text(encoding="utf-8").splitlines() if trail_path.exists() else []
    problems = evidence_problems(lines, str(trail_path), _event_validator())
    record(not problems, f"{label}: trail is validate.py-clean", "; ".join(problems))


def _assert_gate_result_valid(path: Path, gate_id: str, blocking: bool, label: str) -> None:
    result = json.loads(path.read_text(encoding="utf-8"))
    spec = _GATE_SPECS[gate_id]
    validator = load_schema("gates/gate-result.schema.json")
    shape_errors = [e.message for e in validator.iter_errors(result)]
    record(not shape_errors, f"{label}: gate-result matches schema", "; ".join(shape_errors))
    problems = gate_result_problems(result, spec, str(path), blocking)
    record(not problems, f"{label}: gate-result is validate.py-clean", "; ".join(problems))


# ---------------------------------------------------------------------------
# Accept: a stage with no human decision runs straight through, under every roll-up outcome.
# ---------------------------------------------------------------------------


def case_fresh_run_no_decision_blocking_pass() -> None:
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        port = FakeAdapter(trail_path=trail_path)
        gate = _gate_for("discovery")

        outcome = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-1",
            stage_id="discovery",
            gate=gate,
            human_decision=_CORE_STAGES["discovery"]["human_decision"],
            produce_artifacts=lambda: [runner.ArtifactSpec(kind="problem-brief", path="x/problem-brief.md")],
            evaluate_gate=lambda artifacts: _all_pass(_criterion_ids(gate)),
            gate_results_dir=tmp / "gates",
        )
        record(outcome.status == "exited", "no-decision stage exits in one call", outcome.status)
        record(outcome.outcome == "pass", "all-pass criteria roll up to pass", str(outcome.outcome))

        events = _trail_events(trail_path)
        types = [e["type"] for e in events]
        record(
            types == ["stage.entered", "artifact.produced", "gate.evaluated", "stage.exited"],
            "event sequence is entered -> artifact -> gate -> exited",
            str(types),
        )
        _assert_trail_valid(trail_path, "no-decision/pass")
        _assert_gate_result_valid(tmp / "gates" / "discovery-evidence-sufficiency.json", "evidence-sufficiency", True, "no-decision/pass")


def case_blocking_gate_with_a_skip_rolls_up_to_blocked_not_pass() -> None:
    """The correction delivery/gates.py exists to make (PR #6): a skip on a blocking gate must
    never roll up to pass, so a runner cannot report a stage clean by skipping its criteria."""
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        port = FakeAdapter(trail_path=trail_path)
        gate = _gate_for("discovery")
        ids = _criterion_ids(gate)

        def half_skipped(_artifacts):
            verdicts = _all_pass(ids)
            verdicts[0] = runner.CriterionVerdict(id=ids[0], verdict="skipped", note="not evaluated in this run")
            return verdicts

        outcome = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-2",
            stage_id="discovery",
            gate=gate,
            human_decision=_CORE_STAGES["discovery"]["human_decision"],
            produce_artifacts=lambda: [runner.ArtifactSpec(kind="problem-brief", path="x/problem-brief.md")],
            evaluate_gate=half_skipped,
            gate_results_dir=tmp / "gates",
        )
        record(outcome.outcome == "blocked", "a skip on a blocking gate rolls up to blocked", str(outcome.outcome))
        _assert_trail_valid(trail_path, "blocking-gate/skip")
        _assert_gate_result_valid(tmp / "gates" / "discovery-evidence-sufficiency.json", "evidence-sufficiency", True, "blocking-gate/skip")


def case_advisory_gate_with_a_skip_rolls_up_to_skipped() -> None:
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        port = FakeAdapter(trail_path=trail_path)
        gate = _gate_for("outcomes")  # blocking: false in the core
        ids = _criterion_ids(gate)

        def half_skipped(_artifacts):
            verdicts = _all_pass(ids)
            verdicts[0] = runner.CriterionVerdict(id=ids[0], verdict="skipped", note="not evaluated in this run")
            return verdicts

        outcome = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-3",
            stage_id="outcomes",
            gate=gate,
            human_decision=_CORE_STAGES["outcomes"]["human_decision"],
            produce_artifacts=lambda: [runner.ArtifactSpec(kind="outcome-report", path="x/outcome-report.md")],
            evaluate_gate=half_skipped,
            gate_results_dir=tmp / "gates",
        )
        record(outcome.outcome == "skipped", "a skip on an advisory gate rolls up to skipped, not blocked", str(outcome.outcome))
        _assert_trail_valid(trail_path, "advisory-gate/skip")
        _assert_gate_result_valid(tmp / "gates" / "outcomes-outcome-reported.json", "outcome-reported", False, "advisory-gate/skip")


# ---------------------------------------------------------------------------
# Accept: the requirements stage — the one declaring a required human decision — pauses and
# resumes correctly across three separate calls, exactly as a re-entrant runner must.
# ---------------------------------------------------------------------------

REQUIREMENTS_GATE = None  # populated lazily inside the cases below, so import order doesn't matter


def _requirements_decision(request_key: str) -> runner.DecisionRequest:
    return runner.DecisionRequest(
        request_key=request_key,
        prompt="Approve the requirements and success measures?",
        options=(
            DecisionOption(id="approve", label="Approve"),
            DecisionOption(id="approve-with-changes", label="Approve with changes"),
            DecisionOption(id="reject", label="Reject"),
        ),
    )


def _produce_requirements_artifacts() -> list[runner.ArtifactSpec]:
    return [
        runner.ArtifactSpec(kind="requirements", path="x/requirements.md"),
        runner.ArtifactSpec(kind="success-measures", path="x/success-measures.md"),
    ]


def case_requirements_stage_pauses_then_resumes_to_approved() -> None:
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        # decide=None: no one has answered yet. The fake adapter's default auto-answer is
        # explicitly disabled here, because the whole point of this case is that open does not
        # mean answered.
        port = FakeAdapter(trail_path=trail_path, decide=lambda _p, _o: None)
        gate = _gate_for("requirements")
        ids = _criterion_ids(gate)

        # Call 1: fresh. Must pause, not block, and must not raise waiting for an answer.
        outcome1 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-req",
            stage_id="requirements",
            gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=_produce_requirements_artifacts,
            evaluate_gate=lambda artifacts: _all_pass(ids),
            decision=_requirements_decision("approve-measures:digest-v1"),
            gate_results_dir=tmp / "gates",
        )
        record(outcome1.status == "paused", "fresh requirements call pauses, does not block", outcome1.status)
        record(outcome1.decision_handle is not None, "pause returns a decision handle")
        record(
            outcome1.decision_handle.request_key == "approve-measures:digest-v1",
            "handle carries the caller's request_key",
        )
        record(
            runner.classify_stage(trail_path, "requirements", work_item="wi-req") == "paused_on_human",
            "trail now classifies as paused_on_human",
        )
        events_after_1 = [e["type"] for e in _trail_events(trail_path)]
        record(
            events_after_1 == ["stage.entered", "artifact.produced", "artifact.produced", "gate.evaluated", "human.decision_requested"],
            "pausing call records entry/artifacts/gate/request and nothing past it",
            str(events_after_1),
        )

        # Call 2: resume before anyone has answered. Must pause again, must not re-run the work.
        outcome2 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-req",
            stage_id="requirements",
            gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=lambda: (_ for _ in ()).throw(AssertionError("work must not re-run while paused")),
            evaluate_gate=lambda artifacts: _all_pass(ids),
            gate_results_dir=tmp / "gates",
        )
        record(outcome2.status == "paused", "resuming before an answer pauses again", outcome2.status)
        events_after_2 = [e["type"] for e in _trail_events(trail_path)]
        record(events_after_2 == events_after_1, "an unanswered resume adds no new events", str(events_after_2))

        # The human answers, out of band, same as a later Paperclip run waking with an answer.
        port.answer(outcome1.decision_handle.id, "approve", reason="measures look right")

        # Call 3: resume with an answer. Must exit, and must not re-run the work either.
        outcome3 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-req",
            stage_id="requirements",
            gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=lambda: (_ for _ in ()).throw(AssertionError("work must not re-run on answered resume")),
            evaluate_gate=lambda artifacts: _all_pass(ids),
            gate_results_dir=tmp / "gates",
        )
        record(outcome3.status == "exited", "resuming with an answer exits the stage", outcome3.status)
        record(outcome3.outcome == "pass", "approved exit carries the gate's own outcome", str(outcome3.outcome))

        final_types = [e["type"] for e in _trail_events(trail_path)]
        record(
            final_types[-2:] == ["human.decision_answered", "stage.exited"],
            "the answered resume appends exactly the answer and the exit",
            str(final_types),
        )
        _assert_trail_valid(trail_path, "requirements/approved")
        _assert_gate_result_valid(tmp / "gates" / "requirements-definition-of-ready.json", "definition-of-ready", True, "requirements/approved")


def case_requirements_stage_rejected_records_rework_and_fails() -> None:
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        port = FakeAdapter(trail_path=trail_path, decide=lambda _p, _o: None)
        gate = _gate_for("requirements")
        ids = _criterion_ids(gate)

        outcome1 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-rej",
            stage_id="requirements",
            gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=_produce_requirements_artifacts,
            evaluate_gate=lambda artifacts: _all_pass(ids),
            decision=_requirements_decision("approve-measures:digest-v2"),
            gate_results_dir=tmp / "gates",
        )
        port.answer(outcome1.decision_handle.id, "reject", reason="baseline is guessed, not sourced")

        outcome2 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-rej",
            stage_id="requirements",
            gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=lambda: (_ for _ in ()).throw(AssertionError("work must not re-run on a reject resume")),
            evaluate_gate=lambda artifacts: _all_pass(ids),
            gate_results_dir=tmp / "gates",
        )
        record(outcome2.status == "exited", "a rejected decision still exits the stage")
        record(outcome2.outcome == "fail", "a rejection forces outcome=fail regardless of the gate's own roll-up", str(outcome2.outcome))

        events = _trail_events(trail_path)
        rework = [e for e in events if e["type"] == "rework.started"]
        record(len(rework) == 1, "exactly one rework.started is recorded for the rejection")
        record(
            bool(rework) and rework[0].get("reason", "").startswith("decision:approve-measures"),
            "rework.started's reason is classified under the decision's own code (ADR-0006)",
            rework[0].get("reason") if rework else "<none>",
        )
        _assert_trail_valid(trail_path, "requirements/rejected")


# ---------------------------------------------------------------------------
# Reject: the ambiguous paused_on_other state is refused, not guessed at.
# ---------------------------------------------------------------------------


def case_paused_on_other_is_refused_not_resumed() -> None:
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        port = FakeAdapter(trail_path=trail_path)
        # Plant the violation directly on the trail: a stage.entered with nothing pending,
        # exactly what a crashed or still-mid-flight run would leave behind.
        port.record_evidence({"type": "stage.entered", "stage": "architecture", "work_item": "wi-crash", "actor": {"kind": "agent"}})

        record(
            runner.classify_stage(trail_path, "architecture", work_item="wi-crash") == "paused_on_other",
            "classify_stage names the ambiguous state correctly",
        )

        gate = _gate_for("architecture")
        raised = False
        try:
            runner.run_stage(
                port=port,
                trail_path=trail_path,
                work_item="wi-crash",
                stage_id="architecture",
                gate=gate,
                human_decision=_CORE_STAGES["architecture"]["human_decision"],
                produce_artifacts=lambda: (_ for _ in ()).throw(AssertionError("must not re-run the stage")),
                evaluate_gate=lambda artifacts: [],
            )
        except runner.StageBlockedOnUnknownState:
            raised = True
        record(raised, "run_stage refuses a paused_on_other stage instead of silently re-entering it")

        # Mutation proof this guard is load-bearing, not cosmetic: what the guard prevents —
        # entering the stage again on top of the open one — is not merely "different", it is a
        # trail tools/validate.py already rejects. Simulating the write the guard stops shows
        # that concretely, rather than asserting it by comment.
        port.record_evidence({"type": "stage.entered", "stage": "architecture", "work_item": "wi-crash", "actor": {"kind": "agent"}})
        lines = trail_path.read_text(encoding="utf-8").splitlines()
        problems = evidence_problems(lines, str(trail_path), _event_validator())
        record(
            any("no stage.exited" in p and "architecture" in p for p in problems),
            "bypassing the guard produces exactly the double-entry defect validate.py catches",
            "; ".join(problems) or "<no problems reported>",
        )


def case_missing_decision_request_is_refused_before_anything_is_recorded() -> None:
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        port = FakeAdapter(trail_path=trail_path)
        gate = _gate_for("requirements")
        ids = _criterion_ids(gate)

        raised = False
        try:
            runner.run_stage(
                port=port,
                trail_path=trail_path,
                work_item="wi-missing",
                stage_id="requirements",
                gate=gate,
                human_decision=_CORE_STAGES["requirements"]["human_decision"],
                produce_artifacts=_produce_requirements_artifacts,
                evaluate_gate=lambda artifacts: _all_pass(ids),
                decision=None,
            )
        except ValueError:
            raised = True
        record(raised, "a required decision with no DecisionRequest is refused")
        record(_trail_events(trail_path) == [], "the refusal writes nothing to the trail")


def case_invalid_decision_request_is_refused_before_anything_is_recorded() -> None:
    """The upfront validation this case targets is what stands between a caller bug (an empty
    request_key) and a half-entered stage: without it, stage.entered/artifact.produced/
    gate.evaluated would all be written before port.open_human_decision ever got a chance to
    refuse the empty key itself — leaving an open stage.entered with no decision pending, i.e.
    exactly the paused_on_other state case_paused_on_other_is_refused_not_resumed proves this
    runner will not resume automatically. Proving the guard fires here is what keeps that state
    from being reachable through this path at all."""
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        port = FakeAdapter(trail_path=trail_path)
        gate = _gate_for("requirements")
        ids = _criterion_ids(gate)
        bad_decision = runner.DecisionRequest(request_key="   ", prompt="Approve?", options=(DecisionOption(id="approve", label="Approve"),))

        raised = False
        try:
            runner.run_stage(
                port=port,
                trail_path=trail_path,
                work_item="wi-badkey",
                stage_id="requirements",
                gate=gate,
                human_decision=_CORE_STAGES["requirements"]["human_decision"],
                produce_artifacts=_produce_requirements_artifacts,
                evaluate_gate=lambda artifacts: _all_pass(ids),
                decision=bad_decision,
            )
        except ValueError:
            raised = True
        record(raised, "a blank request_key is refused before any evidence is written")
        record(_trail_events(trail_path) == [], "the refusal writes nothing to the trail — no half-entered stage")


# ---------------------------------------------------------------------------
# Accept: two separate projects (two separate trails) running the same stage id do not
# interfere — each trail is its own lifecycle, which is the actual scope of "open" that
# tools/validate.py's evidence_problems enforces (globally per stage id *within one trail*,
# not scoped by work_item — a second concurrent work item for the same stage in the *same*
# trail is not a supported shape under that invariant, so this runner does not pretend it is).
# ---------------------------------------------------------------------------


def case_two_separate_trails_running_the_same_stage_do_not_interfere() -> None:
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_a = tmp / "a" / "trail.jsonl"
        trail_b = tmp / "b" / "trail.jsonl"
        port_a = FakeAdapter(trail_path=trail_a, decide=lambda _p, _o: None)
        port_b = FakeAdapter(trail_path=trail_b, decide=lambda _p, _o: None)
        gate = _gate_for("requirements")
        ids = _criterion_ids(gate)

        outcome_a = runner.run_stage(
            port=port_a, trail_path=trail_a, work_item="wi-A", stage_id="requirements", gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=_produce_requirements_artifacts, evaluate_gate=lambda a: _all_pass(ids),
            decision=_requirements_decision("approve-measures:a"),
        )
        outcome_b = runner.run_stage(
            port=port_b, trail_path=trail_b, work_item="wi-B", stage_id="requirements", gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=_produce_requirements_artifacts, evaluate_gate=lambda a: _all_pass(ids),
            decision=_requirements_decision("approve-measures:b"),
        )
        record(outcome_a.status == "paused" and outcome_b.status == "paused", "both independent projects pause")

        port_a.answer(outcome_a.decision_handle.id, "approve")
        outcome_a2 = runner.run_stage(
            port=port_a, trail_path=trail_a, work_item="wi-A", stage_id="requirements", gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=lambda: (_ for _ in ()).throw(AssertionError("must not re-run")),
            evaluate_gate=lambda a: _all_pass(ids),
        )
        record(outcome_a2.status == "exited", "project A resolves independently of B")
        record(
            runner.classify_stage(trail_b, "requirements", work_item="wi-B") == "paused_on_human",
            "project B is still paused — A resolving did not touch B's trail",
        )
        _assert_trail_valid(trail_a, "two-trails/a")
        _assert_trail_valid(trail_b, "two-trails/b")


CASES = [
    case_fresh_run_no_decision_blocking_pass,
    case_blocking_gate_with_a_skip_rolls_up_to_blocked_not_pass,
    case_advisory_gate_with_a_skip_rolls_up_to_skipped,
    case_requirements_stage_pauses_then_resumes_to_approved,
    case_requirements_stage_rejected_records_rework_and_fails,
    case_paused_on_other_is_refused_not_resumed,
    case_missing_decision_request_is_refused_before_anything_is_recorded,
    case_invalid_decision_request_is_refused_before_anything_is_recorded,
    case_two_separate_trails_running_the_same_stage_do_not_interfere,
]


def main() -> int:
    for case in CASES:
        try:
            case()
        except Exception as exc:  # noqa: BLE001 — a case raising is itself a failure to report
            failures.append(f"{case.__name__}: raised {exc!r}")

    if failures:
        print(f"test_stage_runner: {len(failures)} failure(s) across {passes + len(failures)} check(s)\n")
        for f in failures:
            print(f"  FAIL  {f}")
        return 1

    print(f"test_stage_runner: {passes} check(s) passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
