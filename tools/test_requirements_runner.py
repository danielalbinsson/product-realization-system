#!/usr/bin/env python3
"""The `requirements` stage runner (PRO-38, S2): `delivery/runners/requirements.py` against
`delivery/stage_runner.py` and `gates/definition-of-ready.yaml` — one of the two stages that
carry a required human decision.

Same discipline as `tools/test_outcomes_runner.py`: accept and reject cases both, one pair per
criterion; an end-to-end run via `FakeAdapter` asserting the trail and the gate result; and,
specific to this stage and `tools/test_release_runner.py`, direct proof of the `request_key`
contract (`policies/human-decisions.yaml`) in both directions.

Run: python tools/test_requirements_runner.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import yaml  # noqa: E402

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from delivery.orchestration.port import DecisionOption  # noqa: E402
from delivery.runners import requirements as runner  # noqa: E402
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
_STAGE = _CORE_STAGES["requirements"]
_GATE = effective_gate(_STAGE, None, _GATE_SPECS[_STAGE["gate"]["id"]])


def _seed_problem_brief(root: Path) -> None:
    from delivery.runners.discovery import PROBLEM_BRIEF_REL

    body = """---
artifact: problem-brief
stage: discovery
role: discovery-analyst
gate: evidence-sufficiency
---

# Problem brief: invoice lookup

## The condition

Support spends two days locating invoices.

## Claims

| # | Claim | Evidence |
|---|---|---|
| C1 | Support resolves ~40 invoice-location requests/week | E1 |
"""
    full_path = root / PROBLEM_BRIEF_REL
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_text(body, encoding="utf-8")


def _good_input(*, requirement_count: int = 2, measure_count: int = 2) -> runner.RequirementsInput:
    requirements = tuple(
        runner.RequirementRow(
            id=f"R{n}",
            requirement=f"Requirement {n}",
            acceptance_condition=f"AC-{n}: a search returns within {n}s",
            traces_to="C1",
            priority="must",
        )
        for n in range(1, requirement_count + 1)
    )
    measures = tuple(
        runner.MeasureRow(
            id=f"M{n}",
            measure=f"Measure {n}",
            source="dashboard",
            baseline="2 days",
            direction="decrease",
            target="1 hour",
            by_when="2026-12-01",
        )
        for n in range(1, measure_count + 1)
    )
    return runner.RequirementsInput(
        short_name="invoice lookup",
        requirements=requirements,
        out_of_scope="UI redesign is not in scope; tracked separately.",
        constraints="Must not change the invoice API's external contract.",
        open_questions="None.",
        measures=measures,
        how_each_measure_could_mislead="Lookup time could drop because fewer people ask at all.",
        what_we_are_not_measuring="Qualitative satisfaction.",
    )


# ---------------------------------------------------------------------------
# Unit: render + evaluate_gate, one accept/reject pair per criterion.
# ---------------------------------------------------------------------------


def case_complete_requirements_and_measures_pass_every_criterion() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_problem_brief(root)
        runner.produce_artifacts(root, _good_input())
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            all(v.verdict == "pass" for v in verdicts.values()),
            "complete requirements and success measures pass all three criteria",
            str([(k, v.verdict, v.note) for k, v in verdicts.items()]),
        )


def case_requirement_with_no_acceptance_condition_fails() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_problem_brief(root)
        doc = _good_input()
        bad = tuple(
            replace(r, acceptance_condition="unspecified") if r.id == "R2" else r for r in doc.requirements
        )
        runner.produce_artifacts(root, runner.RequirementsInput(**{**doc.__dict__, "requirements": bad}))
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["acceptance-condition-per-requirement"].verdict == "fail",
            "a requirement with no AC-n acceptance condition fails acceptance-condition-per-requirement",
            verdicts["acceptance-condition-per-requirement"].verdict,
        )
        record(
            "R2" in verdicts["acceptance-condition-per-requirement"].note,
            "the failure names the offending requirement",
            verdicts["acceptance-condition-per-requirement"].note,
        )


def case_no_requirements_declared_fails() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_problem_brief(root)
        doc = _good_input(requirement_count=0)
        runner.produce_artifacts(root, doc)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["acceptance-condition-per-requirement"].verdict == "fail",
            "no requirements declared fails rather than vacuously passing",
            verdicts["acceptance-condition-per-requirement"].verdict,
        )


def case_measure_missing_a_baseline_fails() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_problem_brief(root)
        doc = _good_input()
        bad = tuple(replace(m, baseline="") if m.id == "M1" else m for m in doc.measures)
        runner.produce_artifacts(root, runner.RequirementsInput(**{**doc.__dict__, "measures": bad}))
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["measure-has-source-baseline-direction"].verdict == "fail",
            "a measure with no baseline fails measure-has-source-baseline-direction",
            verdicts["measure-has-source-baseline-direction"].verdict,
        )


def case_measure_with_an_unrecognised_direction_fails() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_problem_brief(root)
        doc = _good_input()
        bad = tuple(replace(m, direction="sideways") if m.id == "M1" else m for m in doc.measures)
        runner.produce_artifacts(root, runner.RequirementsInput(**{**doc.__dict__, "measures": bad}))
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["measure-has-source-baseline-direction"].verdict == "fail",
            "a measure whose direction is not increase/decrease/maintain fails",
            verdicts["measure-has-source-baseline-direction"].verdict,
        )


def case_no_measures_declared_fails() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_problem_brief(root)
        doc = _good_input(measure_count=0)
        runner.produce_artifacts(root, doc)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["measure-has-source-baseline-direction"].verdict == "fail",
            "no measures declared fails rather than vacuously passing",
            verdicts["measure-has-source-baseline-direction"].verdict,
        )


def case_blank_out_of_scope_fails() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _seed_problem_brief(root)
        doc = _good_input()
        runner.produce_artifacts(root, runner.RequirementsInput(**{**doc.__dict__, "out_of_scope": "   "}))
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["out-of-scope-stated"].verdict == "fail",
            "a blank Out of scope section fails out-of-scope-stated",
            verdicts["out-of-scope-stated"].verdict,
        )


def case_missing_problem_brief_input_raises_file_not_found() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        try:
            runner.produce_artifacts(root, _good_input())
        except FileNotFoundError:
            record(True, "producing requirements artifacts without problem-brief.md on disk raises, not silently proceeds")
        else:
            record(False, "requirements must not run without its declared problem-brief.md input")


# ---------------------------------------------------------------------------
# request_key contract (policies/human-decisions.yaml, deliverable 2): both directions, proven
# directly against the port the same way tools/test_decision_request_key.py proves the general
# contract — same content converges on one card, changed content gets a new one.
# ---------------------------------------------------------------------------


def case_unchanged_content_computes_the_same_request_key() -> None:
    doc = _good_input()
    record(
        runner.request_key(doc) == runner.request_key(doc),
        "the same RequirementsInput computes the same request_key twice",
    )


def case_changed_requirement_computes_a_different_request_key() -> None:
    doc = _good_input()
    changed = replace(
        doc, requirements=tuple(replace(r, acceptance_condition="AC-99: edited") if r.id == "R1" else r for r in doc.requirements)
    )
    record(
        runner.request_key(doc) != runner.request_key(changed),
        "editing a requirement's acceptance condition changes the request_key",
    )


def case_changed_measure_computes_a_different_request_key() -> None:
    doc = _good_input()
    changed = replace(doc, measures=tuple(replace(m, baseline="3 days") if m.id == "M1" else m for m in doc.measures))
    record(
        runner.request_key(doc) != runner.request_key(changed),
        "editing a success measure's baseline changes the request_key",
    )


def case_unchanged_content_is_one_card_no_re_ask() -> None:
    """Direction 1 of the contract: re-running an unchanged stage is the same attempt."""
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        doc = _good_input()
        key = runner.request_key(doc)
        options = [
            DecisionOption(id="approve", label="Approve"),
            DecisionOption(id="approve-with-changes", label="Approve with changes"),
            DecisionOption(id="reject", label="Reject"),
        ]
        port = FakeAdapter(trail_path=trail, decide=lambda _p, _o: None)
        port.record_evidence({"type": "stage.entered", "stage": "requirements"})

        ids = [
            port.open_human_decision(request_key=key, prompt="Approve?", options=options, stage="requirements")
            .id
            for _ in range(3)
        ]
        record(len(set(ids)) == 1, "three opens with the unchanged key converge on one handle", str(set(ids)))
        requested = [
            json.loads(line)
            for line in trail.read_text(encoding="utf-8").splitlines()
            if line.strip() and json.loads(line).get("type") == "human.decision_requested"
        ]
        record(len(requested) == 1, "no re-ask: exactly one human.decision_requested for the unchanged key")


def case_changed_content_is_a_new_attempt_asked_again() -> None:
    """Direction 2 of the contract: changed artifacts get a new decision, unanswered."""
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        doc = _good_input()
        changed = replace(
            doc,
            requirements=tuple(replace(r, acceptance_condition="AC-99: edited") if r.id == "R1" else r for r in doc.requirements),
        )
        options = [
            DecisionOption(id="approve", label="Approve"),
            DecisionOption(id="approve-with-changes", label="Approve with changes"),
            DecisionOption(id="reject", label="Reject"),
        ]
        port = FakeAdapter(trail_path=trail, decide=lambda _p, _o: None)
        port.record_evidence({"type": "stage.entered", "stage": "requirements"})

        first = port.open_human_decision(
            request_key=runner.request_key(doc), prompt="Approve?", options=options, stage="requirements"
        )
        port.answer(first.id, "reject", reason="baseline is guessed")

        second = port.open_human_decision(
            request_key=runner.request_key(changed), prompt="Approve?", options=options, stage="requirements"
        )
        record(second.id != first.id, "a changed doc opens a decision of its own, not the rejected one")
        answer = port.resume_human_decision(second)
        record(answer is None, "the new attempt is unanswered — the old rejection does not resolve it")


# ---------------------------------------------------------------------------
# End to end: pauses, resumes unanswered, resumes answered and exits. Chained onto a real
# discovery run and feeding a real architecture run — deliverable 4: requirements' output is
# produced by a runner here, not hand-seeded.
# ---------------------------------------------------------------------------


def case_end_to_end_pauses_then_resumes_to_approved_and_chains_into_architecture() -> None:
    from delivery.runners import architecture as architecture_runner
    from delivery.runners import discovery as discovery_runner

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        gates_dir = root / ".delivery/artifacts/gates"
        port = FakeAdapter(trail_path=trail_path, decide=lambda _p, _o: None)

        discovery_doc = discovery_runner.DiscoveryInput(
            short_name="invoice lookup",
            condition="Support spends two days locating invoices.",
            who_and_how_much="Support team, ~40 requests/week.",
            claims=(discovery_runner.Claim(text="Support resolves ~40 invoice-location requests/week", evidence_ids=("E1",)),),
            sources=(
                discovery_runner.EvidenceSource(
                    id="E1", shows="request volume", source="helpdesk export", date="2026-10-01",
                    strength="strong", reachable_by="link",
                ),
            ),
            assumptions=(discovery_runner.Assumption(text="Volume is steady", falsifier="a sustained spike", cost_to_check="1 day"),),
            already_true="A shared spreadsheet exists.",
            why_now="The spreadsheet is near its row limit.",
            recommendation="Proceed to requirements.",
        )
        chain_commit = "abc1234567890abc1234567890abc1234567890"
        discovery_outcome = discovery_runner.run(
            port=port, trail_path=trail_path, work_item="wi", project_root=root,
            stage=_CORE_STAGES["discovery"],
            gate=effective_gate(_CORE_STAGES["discovery"], None, _GATE_SPECS["evidence-sufficiency"]),
            doc=discovery_doc, commit=chain_commit, gate_results_dir=gates_dir,
        )
        record(discovery_outcome.status == "exited" and discovery_outcome.outcome == "pass", "discovery exits clean, seeding a real problem-brief.md")

        req_doc = _good_input()
        outcome1 = runner.run(
            port=port, trail_path=trail_path, work_item="wi", project_root=root,
            stage=_STAGE, gate=_GATE, doc=req_doc, commit=chain_commit, gate_results_dir=gates_dir,
        )
        record(outcome1.status == "paused", "fresh requirements call pauses, does not block", outcome1.status)
        record(outcome1.decision_handle.request_key == runner.request_key(req_doc), "the paused handle carries the computed request_key")

        outcome_unanswered = runner.run(
            port=port, trail_path=trail_path, work_item="wi", project_root=root,
            stage=_STAGE, gate=_GATE, doc=req_doc, commit=chain_commit, gate_results_dir=gates_dir,
        )
        record(outcome_unanswered.status == "paused", "resuming before an answer pauses again, does not re-run the work")

        port.answer(outcome1.decision_handle.id, "approve", reason="measures look right")
        outcome2 = runner.run(
            port=port, trail_path=trail_path, work_item="wi", project_root=root,
            stage=_STAGE, gate=_GATE, doc=req_doc, commit=chain_commit, gate_results_dir=gates_dir,
        )
        record(outcome2.status == "exited" and outcome2.outcome == "pass", "resuming with an answer exits the stage", str(outcome2.outcome))

        validator = load_schema("evidence/schema/event.schema.json")
        lines = trail_path.read_text(encoding="utf-8").splitlines()
        problems = evidence_problems(lines, str(trail_path), validator)
        record(not problems, "the paused-then-resumed trail is validate.py-clean", "; ".join(problems))

        events = [json.loads(line) for line in lines if line.strip()]
        gate_event = next(e for e in events if e["type"] == "gate.evaluated" and e["stage"] == "requirements")
        result_path = Path(gate_event["artifact"]["path"])
        result = json.loads(result_path.read_bytes().decode("utf-8"))
        shape_validator = load_schema("gates/gate-result.schema.json")
        shape_errors = [e.message for e in shape_validator.iter_errors(result)]
        record(not shape_errors, "gate-result matches gates/gate-result.schema.json", "; ".join(shape_errors))
        result_problems = gate_result_problems(result, _GATE_SPECS["definition-of-ready"], str(result_path), True)
        record(not result_problems, "gate-result is validate.py-clean", "; ".join(result_problems))

        # Deliverable 4: architecture now runs against requirements.md a real runner produced,
        # not a hand-written fixture.
        from delivery.runners.requirements import REQUIREMENTS_REL

        record((root / REQUIREMENTS_REL).is_file(), "requirements.md exists on disk, produced by the requirements runner")

        arch_doc = architecture_runner.ArchitectureInput(
            short_name="invoice lookup", adr_number="0001", decision_title="Add a queue consumer",
            date="2026-11-05", decides="How invoice lookups are served under burst load.",
            context="Support cannot locate invoices quickly.", decision="Add an async queue consumer and a search index.",
            consequences="Lookups are fast; eventual consistency is introduced.",
            alternatives=(architecture_runner.Alternative(name="Scale the DB", attractive="no new moving parts", rejected_because="cost at this volume"),),
            approach="Consume the queue and index results.",
            changes=(architecture_runner.PlanChange(n=1, change="Add consumer", paths=("src/queue/**",), satisfies="R1"),),
            sequence="Ship the consumer, then the index.",
            risks=(architecture_runner.Risk(risk="backlog growth", first_visible_as="queue depth alert", response="scale consumers"),),
            rollback="Disable the consumer; fall back to the spreadsheet.",
        )
        arch_outcome = architecture_runner.run(
            port=port, trail_path=trail_path, work_item="wi", project_root=root,
            stage=_CORE_STAGES["architecture"],
            gate=effective_gate(_CORE_STAGES["architecture"], None, _GATE_SPECS["decision-record"]),
            commit=chain_commit,
            doc=arch_doc, gate_results_dir=gates_dir,
        )
        record(
            arch_outcome.status == "exited" and arch_outcome.outcome == "pass",
            "architecture runs cleanly on top of a requirements stage that actually ran, chained on one trail",
            str(arch_outcome.outcome),
        )

        final_lines = trail_path.read_text(encoding="utf-8").splitlines()
        final_problems = evidence_problems(final_lines, str(trail_path), validator)
        record(not final_problems, "the full discovery->requirements->architecture chain is validate.py-clean", "; ".join(final_problems))

        # PRO-38 S2 continued: all three stages were asserted against one candidate commit —
        # confirm it actually landed on each stage's own gate.evaluated event, not just on the
        # last one, since `release`'s prior-gates-passed-on-commit reads every prior stage.
        final_events = [json.loads(line) for line in final_lines if line.strip()]
        commits_by_stage = {
            e["stage"]: e.get("commit")
            for e in final_events
            if e["type"] == "gate.evaluated" and e["stage"] in ("discovery", "requirements", "architecture")
        }
        record(
            commits_by_stage == {"discovery": chain_commit, "requirements": chain_commit, "architecture": chain_commit},
            "discovery, requirements and architecture all stamp the same candidate commit",
            str(commits_by_stage),
        )


CASES = [
    case_complete_requirements_and_measures_pass_every_criterion,
    case_requirement_with_no_acceptance_condition_fails,
    case_no_requirements_declared_fails,
    case_measure_missing_a_baseline_fails,
    case_measure_with_an_unrecognised_direction_fails,
    case_no_measures_declared_fails,
    case_blank_out_of_scope_fails,
    case_missing_problem_brief_input_raises_file_not_found,
    case_unchanged_content_computes_the_same_request_key,
    case_changed_requirement_computes_a_different_request_key,
    case_changed_measure_computes_a_different_request_key,
    case_unchanged_content_is_one_card_no_re_ask,
    case_changed_content_is_a_new_attempt_asked_again,
    case_end_to_end_pauses_then_resumes_to_approved_and_chains_into_architecture,
]


def main() -> int:
    for case in CASES:
        try:
            case()
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{case.__name__}: raised {exc!r}")
    print(f"test_requirements_runner: {passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
