#!/usr/bin/env python3
"""The `implementation` stage runner (PRO-27): `delivery/runners/implementation.py` against
`delivery/stage_runner.py` and `gates/change-scope.yaml` — the lifecycle's only fully
automated gate.

Same discipline as `tools/test_discovery_runner.py`: accept and reject cases both. Every case
here first runs the `architecture` runner to put a real `plan.md` on disk, because
`implementation`'s declared `inputs` (`lifecycle/stages.yaml`) are `[plan, adr]` and this
stage genuinely depends on that file rather than taking paths as free-floating parameters.

Run: python tools/test_implementation_runner.py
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
from delivery.runners import architecture as arch_runner  # noqa: E402
from delivery.runners import implementation as runner  # noqa: E402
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
_STAGE = _CORE_STAGES["implementation"]
_GATE = effective_gate(_STAGE, None, _GATE_SPECS[_STAGE["gate"]["id"]])


def _seed_plan(root: Path, *, change_paths: tuple[str, ...] = ("src/queue/**",)) -> None:
    """Put a real `plan.md` on disk — the architecture runner's own output — rather than
    hand-writing one, so this suite exercises the actual boundary between the two stages."""
    arch_doc = arch_runner.ArchitectureInput(
        short_name="invoice lookup",
        adr_number="0001",
        decision_title="Use a queue between intake and processing",
        date="2026-11-01",
        decides="R1",
        context="Bursts overload synchronous lookup.",
        decision="Queue invoice lookups.",
        consequences="Adds operational complexity.",
        alternatives=(arch_runner.Alternative("Sync + cache", "simple", "cannot absorb bursts"),),
        approach="A queue decouples intake from processing.",
        changes=(arch_runner.PlanChange(1, "Add the queue consumer", change_paths, "R1"),),
        sequence="Single change.",
        risks=(arch_runner.Risk("Backlog grows", "consumer lag rising", "add backpressure"),),
        rollback="Disable the consumer.",
    )
    arch_runner.produce_artifacts(root, arch_doc)


def _good_input() -> runner.ImplementationInput:
    return runner.ImplementationInput(
        title="Add the queue consumer",
        plan_change_number=1,
        what_it_does="Adds a consumer that processes queued invoice lookups asynchronously.",
        satisfies=("R1",),
        adr_ref="ADR-0001",
        changed_paths=("src/queue/consumer.py", "src/queue/__init__.py"),
        verified_with="Ran `npm test` and `npm run lint`; both green.",
        reviewer_focus="The backpressure handling in consumer.py.",
        not_in_change="Producer-side changes; tracked as a separate plan entry.",
    )


# ---------------------------------------------------------------------------
# Unit: render + evaluate_gate, both directions.
# ---------------------------------------------------------------------------


def case_change_within_declared_paths_passes_every_criterion() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_plan(root)
        runner.produce_artifacts(root, _good_input())
        verdicts = runner.evaluate_gate(_GATE, root)
        record(
            [v.verdict for v in verdicts] == ["pass", "pass"],
            "a change confined to the plan's declared paths passes both criteria",
            str([(v.id, v.verdict, v.note) for v in verdicts]),
        )


def case_path_outside_the_plan_fails_paths_within_plan() -> None:
    """The violation `gates/change-scope.yaml`'s `paths-within-plan` exists to catch."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_plan(root)
        doc = _good_input()
        scope_creep = runner.ImplementationInput(
            **{**doc.__dict__, "changed_paths": doc.changed_paths + ("unrelated/other.py",)}
        )
        runner.produce_artifacts(root, scope_creep)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["paths-within-plan"].verdict == "fail",
            "a changed path outside the plan's declared paths fails paths-within-plan",
            verdicts["paths-within-plan"].verdict,
        )
        record(
            verdicts["conventions-satisfied"].verdict == "pass",
            "conventions-satisfied is unaffected by a paths-within-plan failure",
            verdicts["conventions-satisfied"].verdict,
        )


def case_embedded_pipe_in_a_changed_path_fails_closed_not_silently() -> None:
    """PRO-28 review finding on PR #18: `markdown.table()` used to drop any row whose cell
    count didn't match the header instead of failing, so a changed path containing a literal
    `|` vanished from `changed_paths` entirely and `paths-within-plan` came back `pass` even
    though the path was outside the plan. `change-scope` is the lifecycle's only fully
    `automated` gate (gates/change-scope.yaml) — this is the gate the fix has to hold for.

    `markdown.render_row` (added for the PRO-29 follow-up below) now rejects the embedded `|`
    at render time, so the raise moves from `evaluate_gate` to `produce_artifacts` — earlier
    and strictly stronger (the malformed value never reaches disk at all), but still the same
    fail-closed outcome `stage_runner.run_stage` depends on: nothing between here and there
    catches `ValueError`, so either call site crashing leaves the stage correctly un-exited."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_plan(root)
        doc = _good_input()
        pipe_in_path = runner.ImplementationInput(
            **{**doc.__dict__, "changed_paths": doc.changed_paths + ("unrelated/other.py | sneaky",)}
        )
        try:
            runner.produce_artifacts(root, pipe_in_path)
        except ValueError:
            record(True, "an embedded pipe in a changed path fails closed, now at render time")
        else:
            record(False, "an embedded pipe in a changed path must not silently pass change-scope")


def case_embedded_newline_in_a_changed_path_fails_closed_not_silently() -> None:
    """PRO-29 review finding on PR #18: the PRO-28 fix only hardened the single-physical-line
    case (a cell-count mismatch). A `changed_paths` entry with an embedded newline split the
    real, out-of-plan path onto a line that no longer started with `|`, which the old filter
    dropped *before* the cell-count check ever ran — so `paths-within-plan` came back `pass`
    with the dangerous path never appearing in any parsed row at all. Closed two ways: (1)
    `markdown.render_row` now rejects a newline at render time, same as it rejects `|`, so this
    never reaches `table()` in a shape that could be misparsed; (2) `table()` itself now raises
    on any non-blank line inside the table body that doesn't start with `|`, as an independent
    backstop. This test exercises (1), the real renderer path; `tools/test_markdown.py` tests
    (2) directly against the parser with the exact hand-crafted shape from the PRO-29 repro."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_plan(root)
        doc = _good_input()
        newline_in_path = runner.ImplementationInput(
            **{
                **doc.__dict__,
                "changed_paths": doc.changed_paths
                + ("src/queue/sneaky.py | Yes | ok\nreal_outside_path.py",),
            }
        )
        try:
            runner.produce_artifacts(root, newline_in_path)
        except ValueError:
            record(True, "an embedded newline in a changed path fails closed at render time")
        else:
            record(False, "an embedded newline in a changed path must not silently pass change-scope")


def case_reference_to_a_plan_change_that_does_not_exist_is_blocked_not_failed() -> None:
    """Could-not-evaluate and did-not-pass are different findings (gate-evaluation skill):
    a pull request naming a plan change the plan does not have is the former."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_plan(root)
        doc = _good_input()
        dangling_ref = runner.ImplementationInput(**{**doc.__dict__, "plan_change_refs": (1, 7)})
        runner.produce_artifacts(root, dangling_ref)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["paths-within-plan"].verdict == "blocked",
            "a pull request naming a nonexistent plan change is blocked, not failed",
            verdicts["paths-within-plan"].verdict,
        )


def case_missing_section_fails_conventions_satisfied() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_plan(root)
        runner.produce_artifacts(root, _good_input())
        path = root / runner.PULL_REQUEST_REL
        gutted = path.read_text(encoding="utf-8").replace(
            "## How this was verified\n\nRan `npm test` and `npm run lint`; both green.\n", ""
        )
        path.write_text(gutted, encoding="utf-8")
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["conventions-satisfied"].verdict == "fail",
            "a pull request missing a required template section fails conventions-satisfied",
            verdicts["conventions-satisfied"].verdict,
        )


def case_bundling_two_plan_changes_fails_conventions_satisfied() -> None:
    """policies/guardrails.yaml: one pull request per planned change."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_plan(root)
        doc = _good_input()
        bundled = runner.ImplementationInput(**{**doc.__dict__, "plan_change_refs": (1, 1)})
        runner.produce_artifacts(root, bundled)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["conventions-satisfied"].verdict == "fail",
            "a pull request bundling more than one planned change fails conventions-satisfied",
            verdicts["conventions-satisfied"].verdict,
        )


# ---------------------------------------------------------------------------
# End to end: run_stage via FakeAdapter, assert the trail and the gate result.
# ---------------------------------------------------------------------------


def case_end_to_end_run_produces_the_declared_trail() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_plan(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        gates_dir = root / ".delivery/artifacts/gates"
        port = FakeAdapter(trail_path=trail_path, project="demo", run="run-implementation")

        outcome = runner.run(
            port=port,
            trail_path=trail_path,
            work_item="wi-implementation",
            project_root=root,
            stage=_STAGE,
            gate=_GATE,
            doc=_good_input(),
            commit="abc1234567890abc1234567890abc1234567890",
            gate_results_dir=gates_dir,
        )

        record(outcome.status == "exited", "implementation with no human decision exits in one call", outcome.status)
        record(outcome.outcome == "pass", "a scoped change rolls up to pass", str(outcome.outcome))

        events = [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        types = [e["type"] for e in events]
        record(
            types == ["stage.entered", "artifact.produced", "gate.evaluated", "stage.exited"],
            "event sequence is entered -> artifact -> gate -> exited",
            str(types),
        )
        kinds = {e["artifact"]["kind"] for e in events if e["type"] == "artifact.produced"}
        record(kinds == {"pull-request"}, "the declared pull-request artifact is recorded", str(kinds))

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
        result_problems = gate_result_problems(result, _GATE_SPECS["change-scope"], str(result_path), True)
        record(not result_problems, "gate-result is validate.py-clean", "; ".join(result_problems))


def main() -> int:
    for name, func in sorted(globals().items()):
        if name.startswith("case_") and callable(func):
            func()
    print(f"test_implementation_runner: {passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
