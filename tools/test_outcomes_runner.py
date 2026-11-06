#!/usr/bin/env python3
"""The `outcomes` stage runner (PRO-14, S1b): `delivery/runners/outcomes.py` against
`delivery/stage_runner.py` and `gates/outcome-reported.yaml` — the lifecycle's only
non-blocking gate.

Same discipline as `tools/test_verification_runner.py`: accept and reject cases both, one pair
per criterion. `success-measures.md` is produced by the real `requirements` stage runner
(PRO-38, S2) via `_seed_success_measures` below, rather than hand-written — the hand-seeded
fixture this file used before that runner existed is retired.

Run: python tools/test_outcomes_runner.py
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
from delivery import evidence as evidence_mod  # noqa: E402
from delivery.runners import outcomes as runner  # noqa: E402
from delivery.runners import requirements as requirements_runner  # noqa: E402
from delivery.runners.discovery import PROBLEM_BRIEF_REL  # noqa: E402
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
_STAGE = _CORE_STAGES["outcomes"]
_GATE = effective_gate(_STAGE, None, _GATE_SPECS[_STAGE["gate"]["id"]])

_GENERATED_AT = "2026-11-02T00:00:00Z"


def _seed_success_measures(root: Path, *, measure_ids: tuple[str, ...] = ("M1", "M2")) -> None:
    """A real `success-measures.md`, produced by `delivery.runners.requirements.produce_artifacts`
    (PRO-38) rather than hand-written — see the module docstring. `requirements.py`'s own
    declared input (`problem-brief.md`) is seeded minimally first."""
    problem_brief_path = root / PROBLEM_BRIEF_REL
    problem_brief_path.parent.mkdir(parents=True, exist_ok=True)
    if not problem_brief_path.exists():
        problem_brief_path.write_text("# Problem brief: invoice lookup\n", encoding="utf-8")
    measures = tuple(
        requirements_runner.MeasureRow(
            id=m, measure=f"Measure {m}", source="dashboard", baseline="10", direction="increase",
            target="20", by_when="2026-12-01",
        )
        for m in measure_ids
    )
    doc = requirements_runner.RequirementsInput(
        short_name="invoice lookup",
        requirements=(
            requirements_runner.RequirementRow(
                id="R1", requirement="placeholder", acceptance_condition="AC-1: something observable",
                traces_to="C1", priority="must",
            ),
        ),
        out_of_scope="Nothing.",
        constraints="None.",
        open_questions="None.",
        measures=measures,
        how_each_measure_could_mislead="Volume could rise for unrelated reasons.",
        what_we_are_not_measuring="Qualitative satisfaction.",
    )
    requirements_runner.produce_artifacts(root, doc)


def _seed_trail(trail_path: Path) -> None:
    """A few closed, unrelated stage events — enough for `delivery/ledger.py` to compute a
    real report against, independent of whatever this test's own `outcomes` run adds."""
    evidence_mod.ensure_trail(trail_path)
    for event in (
        {
            "schema_version": 1,
            "event_id": "11111111-1111-1111-1111-111111111111",
            "at": "2026-11-01T00:00:00Z",
            "project": "demo",
            "run": "run-seed",
            "type": "stage.entered",
            "stage": "discovery",
            "work_item": "wi-outcomes",
            "actor": {"kind": "agent"},
        },
        {
            "schema_version": 1,
            "event_id": "22222222-2222-2222-2222-222222222222",
            "at": "2026-11-01T00:05:00Z",
            "project": "demo",
            "run": "run-seed",
            "type": "stage.exited",
            "stage": "discovery",
            "work_item": "wi-outcomes",
            "outcome": "pass",
        },
    ):
        evidence_mod.append(trail_path, event)


def _good_input(measure_ids: tuple[str, ...] = ("M1", "M2")) -> runner.OutcomesInput:
    measures = tuple(
        runner.MeasureOutcome(
            id=m, measure=f"Measure {m}", baseline="10", now="18", direction_asked="increase", verdict="moved as asked"
        )
        for m in measure_ids
    )
    return runner.OutcomesInput(
        short_name="invoice lookup",
        released_date="2026-11-01",
        commit="abc1234567890abc1234567890abc1234567890",
        reported_date="2026-11-02",
        measures=measures,
        measures_caveat="Volume rose independently of this change for M2.",
        process_findings="No unplanned interventions this iteration.",
        data_caveat="This is a validation project; the numbers are real but synthetic.",
        intake_prompt="Invoice lookups timed out during month-end close.",
        intake_ask="Make invoice lookup reliable under burst load.",
        intake_who="Finance ops; AP clerks are affected.",
        prior_iteration="- Previous iteration: this one\n- What shipped: the queue consumer\n- What the measures showed: M1 and M2 moved as asked\n- Why this follows from that: burst load is now absorbed, not dropped",
        constraints="Must not change the invoice API's external contract.",
        conclusion="proceed",
        conclusion_detail="the condition is evidenced; start the next cycle at requirements",
    )


# ---------------------------------------------------------------------------
# Unit: render + evaluate_gate, one accept/reject pair per criterion.
# ---------------------------------------------------------------------------


def case_every_measure_reported_with_a_real_ledger_passes_every_criterion() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_success_measures(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_trail(trail_path)
        runner.produce_artifacts(root, trail_path, _good_input(), generated_at=_GENERATED_AT)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            all(v.verdict == "pass" for v in verdicts.values()),
            "a complete report with a generated ledger and a produced conclusion passes all three criteria",
            str([(k, v.verdict, v.note) for k, v in verdicts.items()]),
        )


def case_measure_missing_from_report_fails_every_measure_reported() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_success_measures(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_trail(trail_path)
        doc = _good_input()
        dropped = runner.OutcomesInput(**{**doc.__dict__, "measures": doc.measures[:1]})
        runner.produce_artifacts(root, trail_path, dropped, generated_at=_GENERATED_AT)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["every-measure-reported"].verdict == "fail",
            "a success measure absent from the outcome report fails every-measure-reported",
            verdicts["every-measure-reported"].verdict,
        )


def case_unrecognised_verdict_fails_every_measure_reported() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_success_measures(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_trail(trail_path)
        doc = _good_input()
        bad_verdict = tuple(
            runner.MeasureOutcome(**{**m.__dict__, "verdict": "looks good"}) if m.id == "M2" else m for m in doc.measures
        )
        runner.produce_artifacts(root, trail_path, runner.OutcomesInput(**{**doc.__dict__, "measures": bad_verdict}), generated_at=_GENERATED_AT)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["every-measure-reported"].verdict == "fail",
            "a measure reported with no recognised verdict fails every-measure-reported",
            verdicts["every-measure-reported"].verdict,
        )


def case_no_measures_declared_fails_every_measure_reported() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_success_measures(root, measure_ids=())
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_trail(trail_path)
        doc = _good_input(measure_ids=())
        runner.produce_artifacts(root, trail_path, doc, generated_at=_GENERATED_AT)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["every-measure-reported"].verdict == "fail",
            "no success measures declared fails rather than vacuously passing",
            verdicts["every-measure-reported"].verdict,
        )


def case_hand_typed_ledger_section_fails_ledger_attached() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_success_measures(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_trail(trail_path)
        runner.produce_artifacts(root, trail_path, _good_input(), generated_at=_GENERATED_AT)
        path = root / runner.OUTCOME_REPORT_REL
        body = path.read_text(encoding="utf-8")
        section_start = body.index("## Process ledger")
        section_end = body.index("## What the process showed")
        hand_typed = body[:section_start] + "## Process ledger\n\nLead time was about two days, roughly.\n\n" + body[section_end:]
        path.write_text(hand_typed, encoding="utf-8")
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["ledger-attached"].verdict == "fail",
            "a hand-typed process-ledger section with none of the generator's own markers fails ledger-attached",
            verdicts["ledger-attached"].verdict,
        )


def case_missing_conclusion_fails_next_intake_produced() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_success_measures(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_trail(trail_path)
        runner.produce_artifacts(root, trail_path, _good_input(), generated_at=_GENERATED_AT)
        path = root / runner.INTAKE_BRIEF_REL
        gutted = path.read_text(encoding="utf-8").replace("proceed — the condition is evidenced; start the next cycle at requirements\n", "")
        path.write_text(gutted, encoding="utf-8")
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["next-intake-produced"].verdict == "fail",
            "an intake brief with no conclusion recorded fails next-intake-produced",
            verdicts["next-intake-produced"].verdict,
        )


def case_unrecognised_conclusion_word_fails_next_intake_produced() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_success_measures(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_trail(trail_path)
        doc = _good_input()
        bogus = runner.OutcomesInput(**{**doc.__dict__, "conclusion": "maybe"})
        runner.produce_artifacts(root, trail_path, bogus, generated_at=_GENERATED_AT)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["next-intake-produced"].verdict == "fail",
            "a conclusion outside investigate/proceed/stop fails next-intake-produced",
            verdicts["next-intake-produced"].verdict,
        )


def case_stop_conclusion_with_a_reason_passes_next_intake_produced() -> None:
    """templates/intake-brief.md: 'Stop, and why' is a complete, passing answer."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_success_measures(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_trail(trail_path)
        doc = _good_input()
        stop = runner.OutcomesInput(**{**doc.__dict__, "conclusion": "stop", "conclusion_detail": "the condition no longer occurs at the measured volume"})
        runner.produce_artifacts(root, trail_path, stop, generated_at=_GENERATED_AT)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["next-intake-produced"].verdict == "pass",
            "'stop, and why' is a complete, passing intake",
            verdicts["next-intake-produced"].verdict,
        )


def case_missing_success_measures_input_raises_file_not_found() -> None:
    """The trail is seeded so the only missing input is `success-measures.md` — otherwise a
    nonexistent trail file raises its own `FileNotFoundError` from inside the ledger step
    (`read_trail`'s own `trail_path.read_text(...)`), which would make this case pass whether
    or not the guard under test exists at all. Caught exactly this way once already (mutation
    testing the guard with the trail unseeded stayed green with the guard deleted, because the
    exception the test was catching was coming from the wrong place)."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_trail(trail_path)
        try:
            runner.produce_artifacts(root, trail_path, _good_input(), generated_at=_GENERATED_AT)
        except FileNotFoundError:
            record(True, "producing outcomes artifacts without success-measures.md on disk raises, not silently proceeds")
        else:
            record(False, "outcomes must not run without its declared success-measures.md input")


# ---------------------------------------------------------------------------
# End to end: run_stage via FakeAdapter, assert the trail and the gate result.
# Non-blocking gate: a failed criterion rolls up to `skipped`, not `blocked` or `fail`, unless
# a criterion actually fails outright (`roll_up`: `fail` always wins regardless of blocking).
# ---------------------------------------------------------------------------


def case_end_to_end_run_produces_the_declared_trail() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_success_measures(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_trail(trail_path)
        gates_dir = root / ".delivery/artifacts/gates"
        port = FakeAdapter(trail_path=trail_path, project="demo", run="run-outcomes")

        outcome = runner.run(
            port=port,
            trail_path=trail_path,
            work_item="wi-outcomes",
            project_root=root,
            stage=_STAGE,
            gate=_GATE,
            doc=_good_input(),
            generated_at=_GENERATED_AT,
            gate_results_dir=gates_dir,
        )

        record(outcome.status == "exited", "outcomes with no human decision exits in one call", outcome.status)
        record(outcome.outcome == "pass", "a complete outcome report rolls up to pass", str(outcome.outcome))

        events = [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        new_events = events[2:]  # skip the two seeded discovery events
        types = [e["type"] for e in new_events]
        record(
            types == ["stage.entered", "artifact.produced", "artifact.produced", "gate.evaluated", "stage.exited"],
            "event sequence is entered -> 2x artifact -> gate -> exited",
            str(types),
        )
        kinds = {e["artifact"]["kind"] for e in new_events if e["type"] == "artifact.produced"}
        record(kinds == {"outcome-report", "intake.brief"}, "both declared artifacts are recorded", str(kinds))

        validator = load_schema("evidence/schema/event.schema.json")
        lines = trail_path.read_text(encoding="utf-8").splitlines()
        problems = evidence_problems(lines, str(trail_path), validator)
        record(not problems, "end-to-end trail is validate.py-clean", "; ".join(problems))

        gate_event = next(e for e in new_events if e["type"] == "gate.evaluated")
        result_path = Path(gate_event["artifact"]["path"])
        result = json.loads(result_path.read_bytes().decode("utf-8"))
        shape_validator = load_schema("gates/gate-result.schema.json")
        shape_errors = [e.message for e in shape_validator.iter_errors(result)]
        record(not shape_errors, "gate-result matches gates/gate-result.schema.json", "; ".join(shape_errors))
        result_problems = gate_result_problems(result, _GATE_SPECS["outcome-reported"], str(result_path), False)
        record(not result_problems, "gate-result is validate.py-clean", "; ".join(result_problems))


def case_end_to_end_run_with_a_missing_measure_rolls_up_to_blocked_not_pass() -> None:
    """`outcome-reported` is non-blocking, but `roll_up` only turns a *skip* into `skipped` on
    an advisory gate — a `fail` verdict still rolls up to `fail` regardless of `blocking`
    (`delivery/gates.py`). A missing measure is a concrete, decided failure (the proxy says so
    outright), not an unevaluated criterion, so it must not roll up to a silent pass just
    because the gate itself is advisory."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_success_measures(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_trail(trail_path)
        port = FakeAdapter(trail_path=trail_path, project="demo", run="run-outcomes-fail")
        doc = _good_input()
        dropped = runner.OutcomesInput(**{**doc.__dict__, "measures": doc.measures[:1]})

        outcome = runner.run(
            port=port,
            trail_path=trail_path,
            work_item="wi-outcomes-fail",
            project_root=root,
            stage=_STAGE,
            gate=_GATE,
            doc=dropped,
            generated_at=_GENERATED_AT,
        )
        record(
            outcome.outcome == "fail",
            "a dropped measure fails the gate outright, even though outcome-reported is advisory",
            str(outcome.outcome),
        )


def main() -> int:
    for name, func in sorted(globals().items()):
        if name.startswith("case_") and callable(func):
            func()
    print(f"test_outcomes_runner: {passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
