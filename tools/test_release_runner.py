#!/usr/bin/env python3
"""The `release` stage runner (PRO-38, S2): `delivery/runners/release.py` against
`delivery/stage_runner.py` and `gates/release-readiness.yaml` — the lifecycle's other stage
carrying a required human decision, and the one ADR-0005 makes non-negotiable.

Same discipline as `tools/test_requirements_runner.py`: accept/reject pairs per criterion, an
end-to-end pause-then-resume run, and direct proof of the `request_key` contract — here
specifically ADR-0005's guarantee that a reworked release (a different commit) can never
resolve to an earlier commit's approval, and that reworking the release note's *prose* without
changing the commit stays the same attempt.

Run: python tools/test_release_runner.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import uuid
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import yaml  # noqa: E402

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from delivery import evidence as evidence_mod  # noqa: E402
from delivery.orchestration.port import DecisionOption  # noqa: E402
from delivery.runners import release as runner  # noqa: E402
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
_STAGE = _CORE_STAGES["release"]
_GATE = effective_gate(_STAGE, None, _GATE_SPECS[_STAGE["gate"]["id"]])


def _seed_release_inputs(root: Path, *, open_findings: bool = False) -> None:
    (root / runner.PULL_REQUEST_REL).parent.mkdir(parents=True, exist_ok=True)
    (root / runner.PULL_REQUEST_REL).write_text("pull request body", encoding="utf-8")
    (root / runner.TEST_REPORT_REL).write_text("test report body", encoding="utf-8")
    findings_row = (
        "| F1 | Verbose error on bad input | low | open | sponsor |"
        if open_findings
        else "| F1 | Verbose error on bad input | low | resolved | — |"
    )
    security_body = f"""---
artifact: security-review
stage: verification
role: quality-security-reviewer
gate: verification
---

# Security review: invoice lookup

## Findings

| id | Finding | Severity | Status | Accepted by, if open |
|---|---|---|---|---|
{findings_row}
"""
    (root / runner.SECURITY_REVIEW_REL).write_text(security_body, encoding="utf-8")


def _seed_prior_gates(trail_path: Path, *, all_pass: bool = True) -> None:
    """Writes a `gate.evaluated` per `PRIOR_BLOCKING_STAGE_GATES`, with matching
    `stage.entered`/`stage.exited` pairs so the seeded trail is validate.py-clean on its own —
    `prior-gates-passed-on-commit` reads these back from the trail, not a document."""
    evidence_mod.ensure_trail(trail_path)
    for stage, gate_id in runner.PRIOR_BLOCKING_STAGE_GATES:
        outcome = "pass" if all_pass else ("fail" if stage == "verification" else "pass")
        for event in (
            {"type": "stage.entered", "stage": stage},
            {"type": "gate.evaluated", "stage": stage, "gate": gate_id, "outcome": outcome},
            {"type": "stage.exited", "stage": stage, "outcome": outcome},
        ):
            evidence_mod.append(
                trail_path,
                {
                    "schema_version": 1,
                    "event_id": str(uuid.uuid4()),
                    "at": "2026-11-05T00:00:00Z",
                    "project": "demo",
                    "run": "seed",
                    **event,
                },
            )


def _good_input() -> runner.ReleaseInput:
    return runner.ReleaseInput(
        version_or_date="2026-11-05",
        short_name="invoice lookup",
        commit="abc1234567890abc1234567890abc1234567890",
        pull_request_id="#42",
        user_visible_change="Invoice search now returns in under a second.",
        rollback="Revert the merge commit; this path has not been exercised yet.",
        deployment="Deploys automatically on merge to main.",
        what_to_watch="p95 lookup latency for 48 hours after release.",
    )


# ---------------------------------------------------------------------------
# Unit: render + evaluate_gate, one accept/reject pair per criterion.
# ---------------------------------------------------------------------------


def case_clean_release_passes_every_criterion() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_release_inputs(root)
        _seed_prior_gates(trail_path)
        runner.produce_artifacts(root, trail_path, _good_input())
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, trail_path)}
        record(
            all(v.verdict == "pass" for v in verdicts.values()),
            "a clean release with all prior gates passed, a rollback path and no open findings passes all four criteria",
            str([(k, v.verdict, v.note) for k, v in verdicts.items()]),
        )


def case_a_prior_blocking_gate_that_failed_fails_prior_gates_passed_on_commit() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_release_inputs(root)
        _seed_prior_gates(trail_path, all_pass=False)
        runner.produce_artifacts(root, trail_path, _good_input())
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, trail_path)}
        record(
            verdicts["prior-gates-passed-on-commit"].verdict == "fail",
            "a prior blocking gate that failed on the trail fails prior-gates-passed-on-commit",
            verdicts["prior-gates-passed-on-commit"].verdict,
        )
        record("verification" in verdicts["prior-gates-passed-on-commit"].note, "the failure names the offending stage")


def case_a_prior_blocking_gate_never_evaluated_fails_prior_gates_passed_on_commit() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_release_inputs(root)
        evidence_mod.ensure_trail(trail_path)  # no gate.evaluated events recorded at all
        runner.produce_artifacts(root, trail_path, _good_input())
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, trail_path)}
        record(
            verdicts["prior-gates-passed-on-commit"].verdict == "fail",
            "no gate.evaluated events on the trail at all fails rather than vacuously passing",
            verdicts["prior-gates-passed-on-commit"].verdict,
        )


def case_no_rollback_path_fails_when_required() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_release_inputs(root)
        _seed_prior_gates(trail_path)
        doc = replace(_good_input(), rollback="   ")
        runner.produce_artifacts(root, trail_path, doc)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, trail_path)}
        record(
            verdicts["rollback-path-named"].verdict == "fail",
            "a blank rollback section fails rollback-path-named when require_rollback_plan is true (the default)",
            verdicts["rollback-path-named"].verdict,
        )


def case_no_rollback_path_passes_when_not_required_by_config() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_release_inputs(root)
        _seed_prior_gates(trail_path)
        doc = replace(_good_input(), rollback="   ")
        runner.produce_artifacts(root, trail_path, doc)
        tuned_gate = {**_GATE, "thresholds": {**_GATE.get("thresholds", {}), "require_rollback_plan": False}}
        verdicts = {v.id: v for v in runner.evaluate_gate(tuned_gate, root, trail_path)}
        record(
            verdicts["rollback-path-named"].verdict == "pass",
            "a blank rollback section passes when a project has tuned require_rollback_plan to false",
            verdicts["rollback-path-named"].verdict,
        )


def case_open_finding_with_no_accepted_by_fails() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_release_inputs(root, open_findings=True)
        security_body = (root / runner.SECURITY_REVIEW_REL).read_text(encoding="utf-8").replace(
            "| F1 | Verbose error on bad input | low | open | sponsor |",
            "| F1 | Verbose error on bad input | low | open | — |",
        )
        (root / runner.SECURITY_REVIEW_REL).write_text(security_body, encoding="utf-8")
        _seed_prior_gates(trail_path)
        runner.produce_artifacts(root, trail_path, _good_input())
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, trail_path)}
        record(
            verdicts["open-security-findings-within-limit"].verdict == "fail",
            "an open finding with no accepted-risk note fails open-security-findings-within-limit",
            verdicts["open-security-findings-within-limit"].verdict,
        )


def case_open_finding_with_an_accepted_by_passes_within_the_default_limit() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_release_inputs(root, open_findings=True)
        _seed_prior_gates(trail_path)
        runner.produce_artifacts(root, trail_path, _good_input())
        tuned_gate = {**_GATE, "thresholds": {**_GATE.get("thresholds", {}), "max_open_security_findings": 1}}
        verdicts = {v.id: v for v in runner.evaluate_gate(tuned_gate, root, trail_path)}
        record(
            verdicts["open-security-findings-within-limit"].verdict == "pass",
            "one open finding with an accepted-risk note passes when the project raises the limit to 1",
            verdicts["open-security-findings-within-limit"].verdict,
        )


def case_open_finding_exceeds_the_default_zero_limit() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_release_inputs(root, open_findings=True)
        _seed_prior_gates(trail_path)
        runner.produce_artifacts(root, trail_path, _good_input())
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, trail_path)}
        record(
            verdicts["open-security-findings-within-limit"].verdict == "fail",
            "one open finding (even with an accepted-risk note) exceeds the default limit of zero",
            verdicts["open-security-findings-within-limit"].verdict,
        )


def case_no_user_visible_change_stated_fails() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        _seed_release_inputs(root)
        _seed_prior_gates(trail_path)
        doc = replace(_good_input(), user_visible_change="   ")
        runner.produce_artifacts(root, trail_path, doc)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root, trail_path)}
        record(
            verdicts["release-note-states-user-visible-change"].verdict == "fail",
            "a blank 'What changed for users' section fails release-note-states-user-visible-change",
            verdicts["release-note-states-user-visible-change"].verdict,
        )


def case_missing_inputs_raise_file_not_found() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        try:
            runner.produce_artifacts(root, trail_path, _good_input())
        except FileNotFoundError:
            record(True, "producing a release note without pull-request/test-report/security-review on disk raises")
        else:
            record(False, "release must not run without its declared inputs")


# ---------------------------------------------------------------------------
# request_key contract (policies/human-decisions.yaml, deliverable 2): ADR-0005's one
# unconditional guarantee — a reworked release at a different sha must never resolve to an
# earlier sha's approval; the same sha stays the same attempt even if the release note's prose
# changes.
# ---------------------------------------------------------------------------


def case_request_key_is_named_after_the_commit_alone() -> None:
    doc = _good_input()
    record(runner.request_key(doc) == f"approve-release:{doc.commit}", "request_key is exactly approve-release:<commit>")


def case_reworded_release_note_at_the_same_commit_is_the_same_attempt() -> None:
    doc = _good_input()
    reworded = replace(doc, deployment="A completely rewritten deployment paragraph.", what_to_watch="Different dashboard entirely.")
    record(
        runner.request_key(doc) == runner.request_key(reworded),
        "editing release-note prose without changing the commit keeps the same request_key",
    )


def case_a_different_commit_is_a_new_attempt() -> None:
    doc = _good_input()
    reworked = replace(doc, commit="1111111111111111111111111111111111111111")
    record(
        runner.request_key(doc) != runner.request_key(reworked),
        "a different commit computes a different request_key",
    )


def case_unchanged_commit_is_one_card_no_re_ask() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        doc = _good_input()
        key = runner.request_key(doc)
        options = [DecisionOption(id="approve", label="Approve"), DecisionOption(id="reject", label="Reject")]
        port = FakeAdapter(trail_path=trail, decide=lambda _p, _o: None)
        port.record_evidence({"type": "stage.entered", "stage": "release"})

        ids = [
            port.open_human_decision(request_key=key, prompt="Approve the release?", options=options, stage="release").id
            for _ in range(3)
        ]
        record(len(set(ids)) == 1, "three opens with the unchanged commit's key converge on one handle", str(set(ids)))
        requested = [
            json.loads(line)
            for line in trail.read_text(encoding="utf-8").splitlines()
            if line.strip() and json.loads(line).get("type") == "human.decision_requested"
        ]
        record(len(requested) == 1, "no re-ask: exactly one human.decision_requested for the unchanged commit")


def case_a_reworked_release_at_a_different_sha_never_resolves_to_the_earlier_approval() -> None:
    """ADR-0005's one unconditional guarantee, proven directly against the port — the exact
    failure PRO-18 found and fixed generically, reproduced here for this stage's own key."""
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        doc = _good_input()
        options = [DecisionOption(id="approve", label="Approve"), DecisionOption(id="reject", label="Reject")]
        port = FakeAdapter(trail_path=trail, decide=lambda _p, _o: None)
        port.record_evidence({"type": "stage.entered", "stage": "release"})

        first = port.open_human_decision(
            request_key=runner.request_key(doc), prompt="Approve the release?", options=options, stage="release"
        )
        port.answer(first.id, "approve", reason="looks good")

        reworked = replace(doc, commit="2222222222222222222222222222222222222222")
        second = port.open_human_decision(
            request_key=runner.request_key(reworked), prompt="Approve the release?", options=options, stage="release"
        )
        record(second.id != first.id, "the reworked release at a new sha gets a decision of its own")
        answer = port.resume_human_decision(second)
        record(answer is None, "the reworked release's decision is unanswered — the earlier commit's approval does not satisfy it")


# ---------------------------------------------------------------------------
# End to end: pauses, resumes unanswered, resumes answered and exits.
# ---------------------------------------------------------------------------


def case_end_to_end_pauses_then_resumes_to_approved() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        gates_dir = root / ".delivery/artifacts/gates"
        _seed_release_inputs(root)
        _seed_prior_gates(trail_path)
        port = FakeAdapter(trail_path=trail_path, decide=lambda _p, _o: None)
        doc = _good_input()

        outcome1 = runner.run(
            port=port, trail_path=trail_path, work_item="wi-release", project_root=root,
            stage=_STAGE, gate=_GATE, doc=doc, gate_results_dir=gates_dir,
        )
        record(outcome1.status == "paused", "fresh release call pauses, does not block", outcome1.status)
        record(outcome1.decision_handle.request_key == f"approve-release:{doc.commit}", "the paused handle names the commit")

        outcome_unanswered = runner.run(
            port=port, trail_path=trail_path, work_item="wi-release", project_root=root,
            stage=_STAGE, gate=_GATE, doc=doc, gate_results_dir=gates_dir,
        )
        record(outcome_unanswered.status == "paused", "resuming before an answer pauses again")

        port.answer(outcome1.decision_handle.id, "approve", reason="sponsor signed off")
        outcome2 = runner.run(
            port=port, trail_path=trail_path, work_item="wi-release", project_root=root,
            stage=_STAGE, gate=_GATE, doc=doc, gate_results_dir=gates_dir,
        )
        record(outcome2.status == "exited" and outcome2.outcome == "pass", "resuming with an approval exits the stage", str(outcome2.outcome))

        validator = load_schema("evidence/schema/event.schema.json")
        lines = trail_path.read_text(encoding="utf-8").splitlines()
        problems = evidence_problems(lines, str(trail_path), validator)
        record(not problems, "the paused-then-resumed release trail is validate.py-clean", "; ".join(problems))

        events = [json.loads(line) for line in lines if line.strip()]
        gate_event = next(e for e in events if e["type"] == "gate.evaluated" and e["stage"] == "release")
        result_path = Path(gate_event["artifact"]["path"])
        result = json.loads(result_path.read_bytes().decode("utf-8"))
        shape_validator = load_schema("gates/gate-result.schema.json")
        shape_errors = [e.message for e in shape_validator.iter_errors(result)]
        record(not shape_errors, "gate-result matches gates/gate-result.schema.json", "; ".join(shape_errors))
        result_problems = gate_result_problems(result, _GATE_SPECS["release-readiness"], str(result_path), True)
        record(not result_problems, "gate-result is validate.py-clean", "; ".join(result_problems))


def case_end_to_end_rejected_records_rework_and_fails() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        gates_dir = root / ".delivery/artifacts/gates"
        _seed_release_inputs(root)
        _seed_prior_gates(trail_path)
        port = FakeAdapter(trail_path=trail_path, decide=lambda _p, _o: None)
        doc = _good_input()

        outcome1 = runner.run(
            port=port, trail_path=trail_path, work_item="wi-release-rej", project_root=root,
            stage=_STAGE, gate=_GATE, doc=doc, gate_results_dir=gates_dir,
        )
        port.answer(outcome1.decision_handle.id, "reject", reason="rollback plan is untested")

        outcome2 = runner.run(
            port=port, trail_path=trail_path, work_item="wi-release-rej", project_root=root,
            stage=_STAGE, gate=_GATE, doc=doc, gate_results_dir=gates_dir,
        )
        record(outcome2.status == "exited" and outcome2.outcome == "fail", "a rejected release exits with outcome=fail", str(outcome2.outcome))

        events = [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        rework = [e for e in events if e["type"] == "rework.started"]
        record(len(rework) == 1, "exactly one rework.started is recorded for the rejection")
        record(
            bool(rework) and rework[0].get("reason", "").startswith("decision:approve-release"),
            "rework.started's reason is classified under approve-release's own code (ADR-0006)",
            rework[0].get("reason") if rework else "<none>",
        )

        validator = load_schema("evidence/schema/event.schema.json")
        lines = trail_path.read_text(encoding="utf-8").splitlines()
        record(not evidence_problems(lines, str(trail_path), validator), "the rejected-release trail is validate.py-clean")


CASES = [
    case_clean_release_passes_every_criterion,
    case_a_prior_blocking_gate_that_failed_fails_prior_gates_passed_on_commit,
    case_a_prior_blocking_gate_never_evaluated_fails_prior_gates_passed_on_commit,
    case_no_rollback_path_fails_when_required,
    case_no_rollback_path_passes_when_not_required_by_config,
    case_open_finding_with_no_accepted_by_fails,
    case_open_finding_with_an_accepted_by_passes_within_the_default_limit,
    case_open_finding_exceeds_the_default_zero_limit,
    case_no_user_visible_change_stated_fails,
    case_missing_inputs_raise_file_not_found,
    case_request_key_is_named_after_the_commit_alone,
    case_reworded_release_note_at_the_same_commit_is_the_same_attempt,
    case_a_different_commit_is_a_new_attempt,
    case_unchanged_commit_is_one_card_no_re_ask,
    case_a_reworked_release_at_a_different_sha_never_resolves_to_the_earlier_approval,
    case_end_to_end_pauses_then_resumes_to_approved,
    case_end_to_end_rejected_records_rework_and_fails,
]


def main() -> int:
    for case in CASES:
        try:
            case()
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{case.__name__}: raised {exc!r}")
    print(f"test_release_runner: {passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
