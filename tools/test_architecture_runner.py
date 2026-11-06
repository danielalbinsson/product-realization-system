#!/usr/bin/env python3
"""The `architecture` stage runner (PRO-27): `delivery/runners/architecture.py` against
`delivery/stage_runner.py` and `gates/decision-record.yaml`.

Same discipline as `tools/test_discovery_runner.py`: accept and reject cases both.

Run: python tools/test_architecture_runner.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import yaml  # noqa: E402

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from delivery.runners import architecture as runner  # noqa: E402
from delivery.stages import effective_gate  # noqa: E402
from validate import evidence_problems, gate_result_problems, gate_specs_by_id, load_schema  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


_STAGES_DOC = yaml.safe_load((ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))
_CORE_STAGES = {s["id"]: s for s in _STAGES_DOC["stages"]}
_GATE_SPECS = gate_specs_by_id(list(_CORE_STAGES.values()), ROOT)
_STAGE = _CORE_STAGES["architecture"]
_GATE = effective_gate(_STAGE, None, _GATE_SPECS[_STAGE["gate"]["id"]])


def _good_input() -> runner.ArchitectureInput:
    return runner.ArchitectureInput(
        short_name="invoice lookup",
        adr_number="0001",
        decision_title="Use a queue between intake and processing",
        date="2026-11-01",
        decides="R1, R2",
        context="Invoice lookup requests arrive in bursts that overload synchronous processing.",
        decision="We will queue invoice lookup requests and process them asynchronously.",
        consequences="Adds the operational complexity of a queue; lookups become eventually consistent.",
        alternatives=(
            runner.Alternative(
                "Synchronous lookup with a cache", "simpler to reason about and to operate",
                "cannot absorb bursts without requests timing out",
            ),
        ),
        approach="A queue decouples intake from processing so bursts are absorbed rather than timed out.",
        changes=(runner.PlanChange(1, "Add the queue consumer", ("src/queue/**",), "R1"),),
        sequence="Single change; no ordering constraint.",
        risks=(runner.Risk("Queue backlog grows unbounded", "consumer lag metric rising", "add backpressure"),),
        rollback="Disable the consumer and fall back to synchronous lookup.",
    )


# ---------------------------------------------------------------------------
# Unit: render + evaluate_gate, both directions.
# ---------------------------------------------------------------------------


def case_good_input_passes_every_criterion() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        runner.produce_artifacts(root, _good_input())
        verdicts = runner.evaluate_gate(_GATE, root)
        record(
            [v.verdict for v in verdicts] == ["pass", "pass", "pass"],
            "a well-formed ADR and plan pass all three criteria",
            str([(v.id, v.verdict, v.note) for v in verdicts]),
        )


def case_adr_with_empty_context_and_decision_fails_adr_exists() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = _good_input()
        empty = runner.ArchitectureInput(**{**doc.__dict__, "context": "", "decision": ""})
        runner.produce_artifacts(root, empty)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["adr-exists"].verdict == "fail",
            "an ADR with no context or decision fails adr-exists",
            verdicts["adr-exists"].verdict,
        )


def case_blank_alternatives_section_fails_alternatives_rejected_with_reason() -> None:
    """An ADR that is simply silent on alternatives — no bullets, and no honest "only one
    option" declaration either — is the actual violation this criterion exists to catch.
    `runner.produce_artifacts` with `alternatives=()` is deliberately *not* this case (see
    the companion accept case): it renders the honest declaration automatically, which is
    correct behaviour, not a gap in this test."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = _good_input()
        body = runner.render_adr(doc).replace(
            "\n".join(
                f"- **{a.name}** — attractive because {a.attractive}. Rejected because {a.rejected_because}"
                for a in doc.alternatives
            ),
            "",
        )
        (root / runner.ADR_REL).parent.mkdir(parents=True, exist_ok=True)
        (root / runner.ADR_REL).write_text(body, encoding="utf-8")
        (root / runner.PLAN_REL).parent.mkdir(parents=True, exist_ok=True)
        (root / runner.PLAN_REL).write_text(runner.render_plan(doc), encoding="utf-8")
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["alternatives-rejected-with-reason"].verdict == "fail",
            "a blank alternatives section fails alternatives-rejected-with-reason",
            verdicts["alternatives-rejected-with-reason"].verdict,
        )


def case_declaring_only_one_option_considered_passes() -> None:
    """The role prompt's legitimate honest case: say only one option was considered, rather
    than inventing a straw alternative to pad the section."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = _good_input()
        honest = runner.ArchitectureInput(**{**doc.__dict__, "alternatives": ()})
        body = runner.render_adr(honest).replace(
            "Only one approach was considered; no alternative was evaluated.",
            "Only one approach was considered: the deadline left no time to evaluate a second.",
        )
        (root / runner.ADR_REL).parent.mkdir(parents=True, exist_ok=True)
        (root / runner.ADR_REL).write_text(body, encoding="utf-8")
        (root / runner.PLAN_REL).parent.mkdir(parents=True, exist_ok=True)
        (root / runner.PLAN_REL).write_text(runner.render_plan(doc), encoding="utf-8")
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["alternatives-rejected-with-reason"].verdict == "pass",
            "declaring only one option considered, with why, passes rather than fails",
            str(verdicts["alternatives-rejected-with-reason"]),
        )


def case_alternative_with_no_rejection_reason_fails() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = _good_input()
        straw = runner.ArchitectureInput(
            **{**doc.__dict__, "alternatives": (runner.Alternative("Do nothing", "no effort required", ""),)}
        )
        runner.produce_artifacts(root, straw)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["alternatives-rejected-with-reason"].verdict == "fail",
            "an alternative with no stated rejection reason fails alternatives-rejected-with-reason",
            verdicts["alternatives-rejected-with-reason"].verdict,
        )


def case_change_with_no_declared_paths_fails_plan_decomposes() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = _good_input()
        unscoped = runner.ArchitectureInput(
            **{**doc.__dict__, "changes": (runner.PlanChange(1, "Add the queue consumer", (), "R1"),)}
        )
        runner.produce_artifacts(root, unscoped)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["plan-decomposes-to-reviewable-changes"].verdict == "fail",
            "a change declaring no paths fails plan-decomposes-to-reviewable-changes",
            verdicts["plan-decomposes-to-reviewable-changes"].verdict,
        )


def case_plan_with_no_changes_fails_plan_decomposes() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = _good_input()
        empty_plan = runner.ArchitectureInput(**{**doc.__dict__, "changes": ()})
        runner.produce_artifacts(root, empty_plan)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["plan-decomposes-to-reviewable-changes"].verdict == "fail",
            "a plan with zero changes fails plan-decomposes-to-reviewable-changes",
            verdicts["plan-decomposes-to-reviewable-changes"].verdict,
        )


# ---------------------------------------------------------------------------
# End to end: run_stage via FakeAdapter, assert the trail and the gate result.
# ---------------------------------------------------------------------------


def case_end_to_end_run_produces_the_declared_trail() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        gates_dir = root / ".delivery/artifacts/gates"
        port = FakeAdapter(trail_path=trail_path, project="demo", run="run-architecture")

        outcome = runner.run(
            port=port,
            trail_path=trail_path,
            work_item="wi-architecture",
            project_root=root,
            stage=_STAGE,
            gate=_GATE,
            doc=_good_input(),
            commit="abc1234567890abc1234567890abc1234567890",
            gate_results_dir=gates_dir,
        )

        record(outcome.status == "exited", "architecture with no human decision exits in one call", outcome.status)
        record(outcome.outcome == "pass", "a complete ADR and plan roll up to pass", str(outcome.outcome))

        events = [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        types = [e["type"] for e in events]
        record(
            types == ["stage.entered", "artifact.produced", "artifact.produced", "gate.evaluated", "stage.exited"],
            "event sequence is entered -> 2x artifact -> gate -> exited",
            str(types),
        )
        kinds = {e["artifact"]["kind"] for e in events if e["type"] == "artifact.produced"}
        record(kinds == {"adr", "plan"}, "both declared artifacts are recorded", str(kinds))

        gate_event = next(e for e in events if e["type"] == "gate.evaluated")
        record("digest" in gate_event["artifact"], "gate.evaluated carries an artifact digest")
        record(
            gate_event.get("commit") == "abc1234567890abc1234567890abc1234567890",
            "gate.evaluated carries the candidate commit (PRO-38 S2 continued)",
            gate_event.get("commit"),
        )

        validator = load_schema("evidence/schema/event.schema.json")
        lines = trail_path.read_text(encoding="utf-8").splitlines()
        problems = evidence_problems(lines, str(trail_path), validator)
        record(not problems, "end-to-end trail is validate.py-clean", "; ".join(problems))

        result_path = Path(gate_event["artifact"]["path"])
        result = json.loads(result_path.read_bytes().decode("utf-8"))
        shape_validator = load_schema("gates/gate-result.schema.json")
        shape_errors = [e.message for e in shape_validator.iter_errors(result)]
        record(not shape_errors, "gate-result matches gates/gate-result.schema.json", "; ".join(shape_errors))
        result_problems = gate_result_problems(result, _GATE_SPECS["decision-record"], str(result_path), True)
        record(not result_problems, "gate-result is validate.py-clean", "; ".join(result_problems))


def main() -> int:
    for name, func in sorted(globals().items()):
        if name.startswith("case_") and callable(func):
            func()
    print(f"test_architecture_runner: {passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
