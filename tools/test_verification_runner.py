#!/usr/bin/env python3
"""The `verification` stage runner (PRO-14, S1b): `delivery/runners/verification.py` against
`delivery/stage_runner.py` and `gates/verification.yaml`.

Same discipline as `tools/test_implementation_runner.py`: accept and reject cases both, one
pair per criterion. `requirements.md` is produced by the real `requirements` stage runner
(PRO-38, S2) via `_seed_requirements` below, rather than hand-written — the hand-seeded
fixture this file used before that runner existed is retired.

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
from adapters.fake.forge import FakeForge  # noqa: E402
from delivery.runners import requirements as requirements_runner  # noqa: E402
from delivery.runners import verification as runner  # noqa: E402
from delivery.runners.discovery import PROBLEM_BRIEF_REL  # noqa: E402
from delivery.stages import effective_gate  # noqa: E402
from validate import evidence_problems, gate_result_problems, gate_specs_by_id, load_schema  # noqa: E402

_PR_NUMBER = 42
_HEAD_SHA = "abc1234567890abc1234567890abc1234567890"


def _good_forge(*, conclusion: str = "success") -> FakeForge:
    """A `FakeForge` scripted to agree with `_good_input()`'s notion of "this change's commit"
    — PRO-34's `ci-green-on-head` no longer reads that from the document at all, so this is
    what stands in for "the forge says the live head is green" in these tests."""
    forge = FakeForge(repository="fake-owner/fake-repo")
    forge.script(
        _PR_NUMBER,
        head_sha=_HEAD_SHA,
        workflow="ci",
        status="completed",
        conclusion=conclusion,
        run_id="1",
        run_attempt=1,
        run_url="https://example.invalid/actions/runs/1",
    )
    return forge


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
    """A real `requirements.md`, produced by `delivery.runners.requirements.produce_artifacts`
    (PRO-38) rather than hand-written — see the module docstring. `requirements.py`'s own
    declared input (`problem-brief.md`) is seeded minimally first."""
    problem_brief_path = root / PROBLEM_BRIEF_REL
    problem_brief_path.parent.mkdir(parents=True, exist_ok=True)
    if not problem_brief_path.exists():
        problem_brief_path.write_text("# Problem brief: invoice lookup\n", encoding="utf-8")
    requirements = tuple(
        requirements_runner.RequirementRow(
            id=f"R{n}", requirement=f"Requirement {n}", acceptance_condition=f"{ac}: something observable",
            traces_to="C1", priority="must",
        )
        for n, ac in enumerate(acs, 1)
    )
    doc = requirements_runner.RequirementsInput(
        short_name="invoice lookup",
        requirements=requirements,
        out_of_scope="Nothing.",
        constraints="None.",
        open_questions="None.",
        measures=(
            requirements_runner.MeasureRow(
                id="M1", measure="placeholder", source="dashboard", baseline="0", direction="increase",
                target="1", by_when="2026-12-01",
            ),
        ),
        how_each_measure_could_mislead="n/a",
        what_we_are_not_measuring="n/a",
    )
    requirements_runner.produce_artifacts(root, doc)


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
        commit="abc1234567890abc1234567890abc1234567890",
        pull_request_id="#42",
        test_plan="Unit and integration tests against the queue consumer.",
        workflow_run_id="41000000000",
        ci_concluded="success",
        ci_sha="abc1234567890abc1234567890abc1234567890",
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
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, forge=_good_forge(), pr_number=_PR_NUMBER, commit=_HEAD_SHA)}
        record(
            all(v.verdict == "pass" for v in verdicts.values()),
            "a fully covered, CI-green, complete-checklist report passes all three criteria",
            str([(k, v.verdict, v.note) for k, v in verdicts.items()]),
        )


def case_evaluate_gate_fails_ci_green_on_head_when_the_explicit_commit_does_not_match_the_live_head() -> None:
    """PRO-38 (board review of PR #21): `evaluate_gate`'s own `commit` parameter — not a
    document field — is what gets checked against the forge-resolved live head. Everything
    else here is the ordinary good-path fixture; only `commit` is asserted wrong, proving
    `evaluate_gate` genuinely forwards it to `_evaluate_ci_green_on_head` rather than the
    wiring being exercised only through a pre-mismatched document."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        runner.produce_artifacts(root, _good_input())
        wrong_commit = "f" * 40
        verdicts = {
            v.id: v
            for v in runner.evaluate_gate(_GATE, root, forge=_good_forge(), pr_number=_PR_NUMBER, commit=wrong_commit)
        }
        record(
            verdicts["ci-green-on-head"].verdict == "fail",
            "evaluate_gate fails ci-green-on-head when the commit it is called with does not match the live head",
            verdicts["ci-green-on-head"].verdict,
        )
        record(
            f"head_sha={_HEAD_SHA}" in (verdicts["ci-green-on-head"].note or ""),
            "the note records the forge-resolved head the explicit commit was checked against",
            verdicts["ci-green-on-head"].note,
        )


# PRO-34: `ci-green-on-head` no longer reads anything CI-related from the document at all — the
# full accept/reject matrix for it (fabricated fields, green-on-the-wrong-commit, queued,
# adverse conclusions, skipped/neutral, forge unavailable, missing PR identity, candidate/head
# mismatch, success) lives in tools/test_forge_port.py against `_evaluate_ci_green_on_head`
# directly, including the both-directions fail/blocked checks PRO-34 section 2.7 (and PRO-38's
# candidate/head identity check) calls for. What belongs here is proof that `evaluate_gate`
# actually wires `forge`, `pr_number` and `commit` through to that function, rather than
# re-litigating the matrix a second time against a second entry point.


def case_evaluate_gate_fails_ci_green_on_head_when_the_forge_reports_an_adverse_conclusion() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        runner.produce_artifacts(root, _good_input())
        verdicts = {
            v.id: v
            for v in runner.evaluate_gate(
                _GATE, root, forge=_good_forge(conclusion="failure"), pr_number=_PR_NUMBER, commit=_HEAD_SHA
            )
        }
        record(
            verdicts["ci-green-on-head"].verdict == "fail",
            "evaluate_gate fails ci-green-on-head when the forge reports the required workflow failed",
            verdicts["ci-green-on-head"].verdict,
        )
        record(
            verdicts["acceptance-conditions-covered"].verdict == "pass",
            "ci-green-on-head failing does not affect acceptance-conditions-covered",
            verdicts["acceptance-conditions-covered"].verdict,
        )
        record(
            f"pr_number={_PR_NUMBER}" in (verdicts["ci-green-on-head"].note or ""),
            "the recorded pr_number is the one evaluate_gate was actually called with",
            verdicts["ci-green-on-head"].note,
        )


def case_evaluate_gate_blocks_ci_green_on_head_when_the_forge_is_unavailable() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        runner.produce_artifacts(root, _good_input())
        forge = FakeForge()
        forge.script_unavailable(_PR_NUMBER, reason="simulated outage")
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, forge=forge, pr_number=_PR_NUMBER, commit=_HEAD_SHA)}
        record(
            verdicts["ci-green-on-head"].verdict == "blocked",
            "evaluate_gate blocks ci-green-on-head when the forge cannot answer, not fail and not pass",
            verdicts["ci-green-on-head"].verdict,
        )


def case_evaluate_gate_blocks_ci_green_on_head_with_no_pr_number() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        runner.produce_artifacts(root, _good_input())
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, forge=_good_forge(), pr_number=None, commit=_HEAD_SHA)}
        record(
            verdicts["ci-green-on-head"].verdict == "blocked",
            "evaluate_gate blocks ci-green-on-head when no pr_number was given, never pass",
            verdicts["ci-green-on-head"].verdict,
        )


def case_evaluate_gate_ignores_fabricated_ci_narrative_fields_but_checks_the_explicit_commit() -> None:
    """PRO-34's own reproduction of the PR #19 finding, updated for PRO-38 (board review of PR
    #21): `ci_sha`, `workflow_run_id` and `ci_concluded` are the document's own narrative about
    CI and must not influence the verdict at all — they are never read. `commit`, in contrast,
    is no longer merely "in the document": `run` forwards `doc.commit` to `evaluate_gate` as
    its own explicit parameter, the same channel `pr_number` uses (see the module docstring),
    precisely so it is checked rather than ignored. So a fabricated `commit` here does not get
    quietly dropped — it gets held to the forge's resolved live head and fails because the two
    disagree, which is a stronger, more specific result than the old "no run on the live head"
    `blocked` this case used to assert before that check existed."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        doc = _good_input()
        fabricated = runner.VerificationInput(
            **{
                **doc.__dict__,
                "commit": "not-a-real-commit",
                "ci_sha": "not-a-real-commit",
                "workflow_run_id": "nonexistent-workflow",
                "ci_concluded": "success",
            }
        )
        runner.produce_artifacts(root, fabricated)
        forge = FakeForge()
        forge.script(_PR_NUMBER, head_sha=_HEAD_SHA, workflow="ci", status=None, conclusion=None)
        verdicts = {
            v.id: v
            for v in runner.evaluate_gate(_GATE, root, forge=forge, pr_number=_PR_NUMBER, commit=fabricated.commit)
        }
        record(
            verdicts["ci-green-on-head"].verdict == "fail",
            "a fabricated commit that does not match the forge-resolved live head fails ci-green-on-head",
            verdicts["ci-green-on-head"].verdict,
        )
        record(
            "nonexistent-workflow" not in (verdicts["ci-green-on-head"].note or ""),
            "the document's own fabricated workflow_run_id does not even appear in the recorded verdict",
            verdicts["ci-green-on-head"].note,
        )
        record(
            f"head_sha={_HEAD_SHA}" in (verdicts["ci-green-on-head"].note or ""),
            "the note records the forge-resolved head the fabricated commit was checked against",
            verdicts["ci-green-on-head"].note,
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
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, forge=_good_forge(), pr_number=_PR_NUMBER, commit=_HEAD_SHA)}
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
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, forge=_good_forge(), pr_number=_PR_NUMBER, commit=_HEAD_SHA)}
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
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, forge=_good_forge(), pr_number=_PR_NUMBER, commit=_HEAD_SHA)}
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
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, forge=_good_forge(), pr_number=_PR_NUMBER, commit=_HEAD_SHA)}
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
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, forge=_good_forge(), pr_number=_PR_NUMBER, commit=_HEAD_SHA)}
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
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, forge=_good_forge(), pr_number=_PR_NUMBER, commit=_HEAD_SHA)}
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
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, forge=_good_forge(), pr_number=_PR_NUMBER, commit=_HEAD_SHA)}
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
            forge=_good_forge(),
            pr_number=_PR_NUMBER,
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

        outcome = runner.run(
            port=port,
            trail_path=trail_path,
            work_item="wi-verification-fail",
            project_root=root,
            stage=_STAGE,
            gate=_GATE,
            doc=_good_input(),
            forge=_good_forge(conclusion="failure"),
            pr_number=_PR_NUMBER,
        )
        record(outcome.outcome == "fail", "a forge-reported failure rolls the whole stage up to fail, not a silent pass", str(outcome.outcome))


def case_end_to_end_run_blocked_when_the_forge_has_no_pr_number() -> None:
    """Sibling to the fail case above: `blocked` must reach the stage outcome too, and must
    not be indistinguishable from `fail` at the roll-up (ADR-0007: fail and blocked are kept
    separate all the way up, not just inside one criterion's verdict)."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_requirements(root)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        port = FakeAdapter(trail_path=trail_path, project="demo", run="run-verification-blocked")

        outcome = runner.run(
            port=port,
            trail_path=trail_path,
            work_item="wi-verification-blocked",
            project_root=root,
            stage=_STAGE,
            gate=_GATE,
            doc=_good_input(),
            forge=_good_forge(),
            pr_number=None,
        )
        record(outcome.outcome == "blocked", "no PR identity blocks the stage, distinct from fail", str(outcome.outcome))
        record(outcome.outcome != "fail", "blocked is not collapsed into fail at the stage roll-up", str(outcome.outcome))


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
