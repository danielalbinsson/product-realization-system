#!/usr/bin/env python3
"""The `verification` stage runner (PRO-14, S1b): `delivery/runners/verification.py` against
`delivery/stage_runner.py` and `gates/verification.yaml`.

Same discipline as `tools/test_implementation_runner.py`: accept and reject cases both, one
pair per criterion. `requirements.md` is hand-seeded rather than produced by a runner — no
`requirements` runner exists yet (it carries a required human decision and is out of scope for
this slice) — in the same shape `test_implementation_runner.py` seeds `plan.md` from a real
`architecture` run, except there is no stage to call, so the fixture is written directly in the
template's own shape.

Run: python tools/test_verification_runner.py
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
from delivery.runners import verification as runner  # noqa: E402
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
_STAGE = _CORE_STAGES["verification"]
_GATE = effective_gate(_STAGE, None, _GATE_SPECS[_STAGE["gate"]["id"]])


def _seed_requirements(root: Path, *, acs: tuple[str, ...] = ("AC-1", "AC-2")) -> None:
    """A real `requirements.md`, hand-written in the template's own shape (no runner exists
    yet to produce it — see the module docstring)."""
    rows = "\n".join(f"| R{n} | Requirement {n} | {ac}: something observable | C1 | must |" for n, ac in enumerate(acs, 1))
    body = f"""---
artifact: requirements
stage: requirements
role: product-analyst
gate: definition-of-ready
---

# Requirements: invoice lookup

## Requirements

| id | Requirement | Acceptance condition | Traces to | Priority |
|---|---|---|---|---|
{rows}

## Out of scope

Nothing.

## Constraints

None.

## Open questions

None.
"""
    path = root / runner.REQUIREMENTS_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def _good_input(acs: tuple[str, ...] = ("AC-1", "AC-2")) -> runner.VerificationInput:
    coverage = tuple(
        runner.AcceptanceCoverageRow(ac=ac, requirement=f"R{n}", test=f"test_r{n}", asserts_it="Yes", result="pass")
        for n, ac in enumerate(acs, 1)
    )
    security = tuple(
        runner.SecurityVerdict(id=item_id, verdict="pass", note="reviewed") for item_id, _ in runner.SECURITY_ITEMS
    )
    return runner.VerificationInput(
        change="invoice lookup",
        commit="abc123",
        pull_request_id="#42",
        test_plan="Unit and integration tests against the queue consumer.",
        workflow_run_id="41000000000",
        ci_concluded="success",
        ci_sha="abc123",
        coverage=coverage,
        uncovered_notes="None.",
        defects=(),
        not_established="Load and concurrency were not exercised.",
        reviewer="Quality, Security & Release Reviewer",
        security_verdicts=security,
    )


# ---------------------------------------------------------------------------
# Unit: render + evaluate_gate, one accept/reject pair per criterion.
# ---------------------------------------------------------------------------


def case_full_coverage_and_complete_checklist_passes_every_criterion() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        runner.produce_artifacts(root, _good_input())
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            all(v.verdict == "pass" for v in verdicts.values()),
            "a fully covered, CI-green, complete-checklist report passes all three criteria",
            str([(k, v.verdict, v.note) for k, v in verdicts.items()]),
        )


def case_ci_not_success_fails_ci_green_on_head() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        doc = _good_input()
        failed_ci = runner.VerificationInput(**{**doc.__dict__, "ci_concluded": "failure"})
        runner.produce_artifacts(root, failed_ci)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["ci-green-on-head"].verdict == "fail",
            "a workflow run that concluded failure fails ci-green-on-head",
            verdicts["ci-green-on-head"].verdict,
        )
        record(
            verdicts["acceptance-conditions-covered"].verdict == "pass",
            "ci-green-on-head failing does not affect acceptance-conditions-covered",
            verdicts["acceptance-conditions-covered"].verdict,
        )


def case_no_recorded_ci_run_fails_ci_green_on_head() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        runner.produce_artifacts(root, _good_input())
        path = root / runner.TEST_REPORT_REL
        gutted = path.read_text(encoding="utf-8").replace(
            "- Workflow run: 41000000000, concluded success, on abc123\n", ""
        )
        path.write_text(gutted, encoding="utf-8")
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["ci-green-on-head"].verdict == "fail",
            "a test report with no recorded workflow run fails ci-green-on-head",
            verdicts["ci-green-on-head"].verdict,
        )


def case_ci_green_on_a_different_commit_fails_ci_green_on_head() -> None:
    """PR #19 independent review: a workflow run recorded `concluded success` passed
    `ci-green-on-head` regardless of which commit it actually ran on — including a fabricated
    or unrelated one, since nothing compared the CI section's `sha` to anything. Reproduces
    that exact shape: a green run, but on a commit that is not this report's own."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        doc = _good_input()
        mismatched_ci = runner.VerificationInput(**{**doc.__dict__, "ci_sha": "ffffff0"})
        runner.produce_artifacts(root, mismatched_ci)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["ci-green-on-head"].verdict == "fail",
            "a green workflow run recorded on a commit other than this report's own fails ci-green-on-head",
            verdicts["ci-green-on-head"].verdict,
        )
        record(
            "ffffff0" in verdicts["ci-green-on-head"].note and doc.commit in verdicts["ci-green-on-head"].note,
            "the failure note names both the run's commit and the report's own recorded commit",
            verdicts["ci-green-on-head"].note,
        )


def case_ci_green_on_the_matching_commit_passes_ci_green_on_head() -> None:
    """Sibling accept case to the one above: the same check must not fail a run that is
    genuinely for this commit."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        runner.produce_artifacts(root, _good_input())
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["ci-green-on-head"].verdict == "pass",
            "a green workflow run recorded on this report's own commit passes ci-green-on-head",
            verdicts["ci-green-on-head"].verdict,
        )


def case_checklist_with_only_one_of_twelve_items_fails_security_checklist_complete() -> None:
    """PR #19 independent review: `evaluate_gate` validated whichever rows happened to be in
    the checklist table and never checked which of the twelve required ids were absent — so a
    hand-authored security-review.md carrying only one row passed. Reproduces that directly:
    a checklist table with a single valid-looking row, not built via `render_security_review`
    (which always emits all twelve), the same shape an implementer could hand-author."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        runner.produce_artifacts(root, _good_input())
        security_path = root / runner.SECURITY_REVIEW_REL
        security_path.write_text(
            """---
artifact: security-review
stage: verification
role: quality-security-reviewer
gate: verification
---

# Security review: invoice lookup

- **Commit:** abc123
- **Reviewer:** Quality, Security & Release Reviewer

## Checklist

| # | Item | Verdict | Note |
|---|---|---|---|
| S1 | Input handling | pass | reviewed |

## Findings

| id | Finding | Severity | Status | Accepted by, if open |
|---|---|---|---|---|

## What was not reviewed

Nothing deliberately excluded.
""",
            encoding="utf-8",
        )
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["security-checklist-complete"].verdict == "fail",
            "a checklist carrying only 1 of the 12 required items fails security-checklist-complete",
            verdicts["security-checklist-complete"].verdict,
        )
        record(
            "S12" in verdicts["security-checklist-complete"].note and "S2" in verdicts["security-checklist-complete"].note,
            "the failure note names the missing items, not just a generic complaint",
            verdicts["security-checklist-complete"].note,
        )


def case_unasserted_acceptance_condition_fails_coverage() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        doc = _good_input()
        coverage = tuple(
            runner.AcceptanceCoverageRow(**{**r.__dict__, "asserts_it": "No"}) if r.ac == "AC-2" else r
            for r in doc.coverage
        )
        runner.produce_artifacts(root, runner.VerificationInput(**{**doc.__dict__, "coverage": coverage}))
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["acceptance-conditions-covered"].verdict == "fail",
            "an acceptance condition the test report does not claim to assert fails coverage",
            verdicts["acceptance-conditions-covered"].verdict,
        )


def case_acceptance_condition_missing_from_report_fails_coverage() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        doc = _good_input()
        runner.produce_artifacts(root, runner.VerificationInput(**{**doc.__dict__, "coverage": doc.coverage[:1]}))
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["acceptance-conditions-covered"].verdict == "fail",
            "an acceptance condition absent from the test report entirely fails coverage",
            verdicts["acceptance-conditions-covered"].verdict,
        )


def case_no_acceptance_conditions_declared_fails_coverage() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root, acs=())
        doc = _good_input()
        runner.produce_artifacts(root, runner.VerificationInput(**{**doc.__dict__, "coverage": ()}))
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["acceptance-conditions-covered"].verdict == "fail",
            "a requirements artifact with no acceptance conditions fails coverage rather than vacuously passing",
            verdicts["acceptance-conditions-covered"].verdict,
        )


def case_missing_security_verdict_fails_checklist_complete() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        doc = _good_input()
        trimmed = tuple(v for v in doc.security_verdicts if v.id != "S5")
        runner.produce_artifacts(root, runner.VerificationInput(**{**doc.__dict__, "security_verdicts": trimmed}))
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["security-checklist-complete"].verdict == "fail",
            "a checklist item with no verdict fails security-checklist-complete",
            verdicts["security-checklist-complete"].verdict,
        )


def case_not_applicable_with_no_reason_fails_checklist_complete() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        doc = _good_input()
        swapped = tuple(
            runner.SecurityVerdict(id="S5", verdict="not-applicable", note="") if v.id == "S5" else v
            for v in doc.security_verdicts
        )
        runner.produce_artifacts(root, runner.VerificationInput(**{**doc.__dict__, "security_verdicts": swapped}))
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["security-checklist-complete"].verdict == "fail",
            "'not-applicable' with no reason fails security-checklist-complete",
            verdicts["security-checklist-complete"].verdict,
        )


def case_not_applicable_with_a_reason_passes_checklist_complete() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        doc = _good_input()
        swapped = tuple(
            runner.SecurityVerdict(id="S10", verdict="not-applicable", note="no new retries introduced") if v.id == "S10" else v
            for v in doc.security_verdicts
        )
        runner.produce_artifacts(root, runner.VerificationInput(**{**doc.__dict__, "security_verdicts": swapped}))
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["security-checklist-complete"].verdict == "pass",
            "'not-applicable' with a stated reason is a legitimate, passing verdict",
            verdicts["security-checklist-complete"].verdict,
        )


def case_missing_requirements_input_raises_file_not_found() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        try:
            runner.produce_artifacts(root, _good_input())
        except FileNotFoundError:
            record(True, "producing verification artifacts without requirements.md on disk raises, not silently proceeds")
        else:
            record(False, "verification must not run without its declared requirements.md input")


# ---------------------------------------------------------------------------
# End to end: run_stage via FakeAdapter, assert the trail and the gate result.
# ---------------------------------------------------------------------------


def case_end_to_end_run_produces_the_declared_trail() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        gates_dir = root / ".delivery/artifacts/gates"
        port = FakeAdapter(trail_path=trail_path, project="demo", run="run-verification")

        outcome = runner.run(
            port=port,
            trail_path=trail_path,
            work_item="wi-verification",
            project_root=root,
            stage=_STAGE,
            gate=_GATE,
            doc=_good_input(),
            gate_results_dir=gates_dir,
        )

        record(outcome.status == "exited", "verification with no human decision exits in one call", outcome.status)
        record(outcome.outcome == "pass", "a clean report rolls up to pass", str(outcome.outcome))

        events = [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        types = [e["type"] for e in events]
        record(
            types == ["stage.entered", "artifact.produced", "artifact.produced", "gate.evaluated", "stage.exited"],
            "event sequence is entered -> 2x artifact -> gate -> exited",
            str(types),
        )
        kinds = {e["artifact"]["kind"] for e in events if e["type"] == "artifact.produced"}
        record(kinds == {"test-report", "security-review"}, "both declared artifacts are recorded", str(kinds))

        validator = load_schema("evidence/schema/event.schema.json")
        lines = trail_path.read_text(encoding="utf-8").splitlines()
        problems = evidence_problems(lines, str(trail_path), validator)
        record(not problems, "end-to-end trail is validate.py-clean", "; ".join(problems))

        gate_event = next(e for e in events if e["type"] == "gate.evaluated")
        result_path = Path(gate_event["artifact"]["path"])
        result = json.loads(result_path.read_bytes().decode("utf-8"))
        shape_validator = load_schema("gates/gate-result.schema.json")
        shape_errors = [e.message for e in shape_validator.iter_errors(result)]
        record(not shape_errors, "gate-result matches gates/gate-result.schema.json", "; ".join(shape_errors))
        result_problems = gate_result_problems(result, _GATE_SPECS["verification"], str(result_path), True)
        record(not result_problems, "gate-result is validate.py-clean", "; ".join(result_problems))


def case_end_to_end_run_with_a_failed_ci_run_rolls_up_to_fail() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        port = FakeAdapter(trail_path=trail_path, project="demo", run="run-verification-fail")
        doc = _good_input()
        failed_ci = runner.VerificationInput(**{**doc.__dict__, "ci_concluded": "failure"})

        outcome = runner.run(
            port=port,
            trail_path=trail_path,
            work_item="wi-verification-fail",
            project_root=root,
            stage=_STAGE,
            gate=_GATE,
            doc=failed_ci,
        )
        record(outcome.outcome == "fail", "a failed CI run rolls the whole stage up to fail, not a silent pass", str(outcome.outcome))


def main() -> int:
    for name, func in sorted(globals().items()):
        if name.startswith("case_") and callable(func):
            func()
    print(f"test_verification_runner: {passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
