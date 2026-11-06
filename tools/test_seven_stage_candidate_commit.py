#!/usr/bin/env python3
"""S2 continued (PRO-38, board direction 2026-11-05): a complete, real seven-stage lifecycle
run against **one candidate commit**, through the actual runners — not `_seed_prior_gates`'s
hand-written trail events, which is how `tools/test_release_runner.py` has proven
`prior-gates-passed-on-commit` until now.

Deliverable 4 of the continuation asks for both directions proven the way `request_key` was:

- `case_seven_stage_chain_on_one_candidate_commit_passes_prior_gates_passed_on_commit` —
  `discovery`, `requirements`, `architecture`, `implementation` and `verification` each run for
  real, each asserting the same candidate commit (`docs/adr/0008-candidate-commit-identity.md`),
  each producing the artifact the next stage actually reads. `release` then reads all five
  `gate.evaluated` events back off one trail and reports `prior-gates-passed-on-commit` as
  `pass` because every one of them genuinely ran on that commit — not because the criterion was
  loosened to get there.
- `case_seven_stage_chain_with_one_stage_on_a_different_commit_fails_prior_gates_passed_on_commit`
  — the same chain, except `verification` is asserted against a different commit (modelling a
  late rebase after verification already ran). `prior-gates-passed-on-commit` fails and names
  `verification` as the offending stage, read back from a trail five *other* real runner calls
  also wrote to — proving the failing direction is not an artefact of the seed helper being
  asked to produce a mismatch on request.

Board review of PR #21 found a second, narrower gap in the same area: every stage above asserts
its candidate commit as a bare value nothing cross-checks against anything live, but
`verification` *can* be cross-checked — it already asks the forge about the PR's head for
`ci-green-on-head`. Two more cases close that gap end to end, the same way the two above cover
`request_key`'s both directions:

- `case_verification_fails_when_the_forge_resolved_head_does_not_match_the_candidate_commit` —
  every stage, including `verification`, asserts candidate "B", but the forge is scripted to
  report the PR's live head as a different commit "A" (a rebase or force-push after
  `verification` was last asked to run). Reproduces the board's exact finding against PR #21:
  before the fix, `verification` recorded pass/B regardless, and `release` exited pass on
  evidence that never actually established B as green.
- `case_verification_passes_when_the_forge_resolved_head_matches_the_candidate_commit` — the
  sibling accept case: when the forge's live head genuinely is the candidate, the chain still
  passes end to end.

`tools/test_release_runner.py` keeps its own unit-level accept/reject pairs for
`prior-gates-passed-on-commit` (missing commit, wrong work item, etc.) against a hand-seeded
trail, and `tools/test_forge_port.py` keeps the unit-level matrix for `ci-green-on-head` itself
(including the candidate/head mismatch, PRO-38) — this file does not duplicate those; it proves
the directions end to end, against real runner calls, instead.

Run: python tools/test_seven_stage_candidate_commit.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import yaml  # noqa: E402

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from adapters.fake.forge import FakeForge  # noqa: E402
from delivery.runners import architecture as architecture_runner  # noqa: E402
from delivery.runners import discovery as discovery_runner  # noqa: E402
from delivery.runners import implementation as implementation_runner  # noqa: E402
from delivery.runners import release as release_runner  # noqa: E402
from delivery.runners import requirements as requirements_runner  # noqa: E402
from delivery.runners import verification as verification_runner  # noqa: E402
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

_CANDIDATE_COMMIT = "ca0d1234567890ca0d1234567890ca0d12345678"
_WORK_ITEM = "wi-seven-stage"
_PR_NUMBER = 42


def _gate_for(stage_id: str) -> dict:
    return effective_gate(_CORE_STAGES[stage_id], None, _GATE_SPECS[_CORE_STAGES[stage_id]["gate"]["id"]])


def _run_chain(
    root: Path,
    *,
    port: FakeAdapter,
    trail_path: Path,
    gates_dir: Path,
    forge: FakeForge,
    commit_for: Callable[[str], str],
    work_item: str = _WORK_ITEM,
    verification_forge_head: str | None = None,
    expect_verification_outcome: str = "pass",
) -> dict[str, object]:
    """Run all seven stages for real, in order, each against `commit_for(stage_id)`. Both
    decision-bearing stages pause then are resumed with `approve` before the chain continues —
    the ordinary path, not the paused snapshot (see `tools/test_release_runner.py` for that
    shape already proven). Returns the final `release` outcome and the trail path for the
    caller to inspect.

    `verification_forge_head`, if given, is what the forge is scripted to report as the PR's
    live head for the `verification` stage — independently of `commit_for("verification")`,
    the candidate commit `verification` asserts it is for. Defaults to matching
    `commit_for("verification")` (the ordinary, honest case). The two are deliberately set
    apart in `case_verification_fails_when_the_forge_resolved_head_does_not_match_the_
    candidate_commit` below, to reproduce the board's exact finding against PR #21: a real
    seven-stage run where every stage asserts candidate commit B while the forge reports the
    PR's live head as A.
    """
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
    discovery_outcome = discovery_runner.run(
        port=port, trail_path=trail_path, work_item=work_item, project_root=root,
        stage=_CORE_STAGES["discovery"], gate=_gate_for("discovery"),
        doc=discovery_doc, commit=commit_for("discovery"), gate_results_dir=gates_dir,
    )
    if discovery_outcome.status != "exited" or discovery_outcome.outcome != "pass":
        raise AssertionError(f"discovery did not exit clean: {discovery_outcome}")

    req_doc = requirements_runner.RequirementsInput(
        short_name="invoice lookup",
        requirements=(
            requirements_runner.RequirementRow(id="R1", requirement="Requirement 1", acceptance_condition="AC-1: a search returns within 1s", traces_to="C1", priority="must"),
            requirements_runner.RequirementRow(id="R2", requirement="Requirement 2", acceptance_condition="AC-2: a search returns within 2s", traces_to="C1", priority="must"),
        ),
        out_of_scope="Bulk export is not covered.",
        constraints="Must work within existing infra.",
        open_questions="None.",
        measures=(
            requirements_runner.MeasureRow(id="M1", measure="p95 lookup latency", source="dashboard", baseline="2 days", direction="decrease", target="1 hour", by_when="2026-12-01"),
        ),
        how_each_measure_could_mislead="A cached result could look fast without the index existing.",
        what_we_are_not_measuring="Support headcount.",
    )
    req_outcome_fresh = requirements_runner.run(
        port=port, trail_path=trail_path, work_item=work_item, project_root=root,
        stage=_CORE_STAGES["requirements"], gate=_gate_for("requirements"),
        doc=req_doc, commit=commit_for("requirements"), gate_results_dir=gates_dir,
    )
    if req_outcome_fresh.status != "paused":
        raise AssertionError(f"requirements did not pause on its fresh call: {req_outcome_fresh}")
    port.answer(req_outcome_fresh.decision_handle.id, "approve", reason="measures look right")
    req_outcome = requirements_runner.run(
        port=port, trail_path=trail_path, work_item=work_item, project_root=root,
        stage=_CORE_STAGES["requirements"], gate=_gate_for("requirements"),
        doc=req_doc, commit=commit_for("requirements"), gate_results_dir=gates_dir,
    )
    if req_outcome.status != "exited" or req_outcome.outcome != "pass":
        raise AssertionError(f"requirements did not exit clean on resume: {req_outcome}")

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
        port=port, trail_path=trail_path, work_item=work_item, project_root=root,
        stage=_CORE_STAGES["architecture"], gate=_gate_for("architecture"),
        doc=arch_doc, commit=commit_for("architecture"), gate_results_dir=gates_dir,
    )
    if arch_outcome.status != "exited" or arch_outcome.outcome != "pass":
        raise AssertionError(f"architecture did not exit clean: {arch_outcome}")

    impl_doc = implementation_runner.ImplementationInput(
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
    impl_outcome = implementation_runner.run(
        port=port, trail_path=trail_path, work_item=work_item, project_root=root,
        stage=_CORE_STAGES["implementation"], gate=_gate_for("implementation"),
        doc=impl_doc, commit=commit_for("implementation"), gate_results_dir=gates_dir,
    )
    if impl_outcome.status != "exited" or impl_outcome.outcome != "pass":
        raise AssertionError(f"implementation did not exit clean: {impl_outcome}")

    verification_commit = commit_for("verification")
    resolved_forge_head = verification_commit if verification_forge_head is None else verification_forge_head
    forge.script(
        _PR_NUMBER, head_sha=resolved_forge_head, workflow="ci", status="completed",
        conclusion="success", run_id="1", run_attempt=1, run_url="https://example.invalid/actions/runs/1",
    )
    verif_doc = verification_runner.VerificationInput(
        change="invoice lookup", commit=verification_commit, pull_request_id="#42",
        test_plan="Unit and integration tests against the queue consumer.",
        workflow_run_id="1", ci_concluded="success", ci_sha=verification_commit,
        coverage=(
            verification_runner.AcceptanceCoverageRow(ac="AC-1", requirement="R1", test="test_r1", asserts_it="Yes", result="pass"),
            verification_runner.AcceptanceCoverageRow(ac="AC-2", requirement="R2", test="test_r2", asserts_it="Yes", result="pass"),
        ),
        uncovered_notes="None.",
        defects=(),
        not_established="Load and concurrency were not exercised.",
        reviewer="Quality, Security & Release Reviewer",
        security_verdicts=tuple(
            verification_runner.SecurityVerdict(id=item_id, verdict="pass", note="reviewed") for item_id, _ in verification_runner.SECURITY_ITEMS
        ),
    )
    verif_outcome = verification_runner.run(
        port=port, trail_path=trail_path, work_item=work_item, project_root=root,
        stage=_CORE_STAGES["verification"], gate=_gate_for("verification"),
        doc=verif_doc, forge=forge, pr_number=_PR_NUMBER, gate_results_dir=gates_dir,
    )
    if verif_outcome.status != "exited" or verif_outcome.outcome != expect_verification_outcome:
        raise AssertionError(
            f"verification did not exit with outcome={expect_verification_outcome!r}: {verif_outcome}"
        )

    release_commit = commit_for("release")
    release_doc = release_runner.ReleaseInput(
        version_or_date="2026-11-05", short_name="invoice lookup", commit=release_commit,
        pull_request_id="#42", user_visible_change="Invoice search now returns in under a second.",
        rollback="Revert the merge commit; this path has not been exercised yet.",
        deployment="Deploys automatically on merge to main.",
        what_to_watch="p95 lookup latency for 48 hours after release.",
    )
    release_outcome_fresh = release_runner.run(
        port=port, trail_path=trail_path, work_item=work_item, project_root=root,
        stage=_CORE_STAGES["release"], gate=_gate_for("release"), doc=release_doc, gate_results_dir=gates_dir,
    )
    if release_outcome_fresh.status != "paused":
        raise AssertionError(f"release did not pause on its fresh call: {release_outcome_fresh}")
    port.answer(release_outcome_fresh.decision_handle.id, "approve", reason="sponsor signed off")
    release_outcome = release_runner.run(
        port=port, trail_path=trail_path, work_item=work_item, project_root=root,
        stage=_CORE_STAGES["release"], gate=_gate_for("release"), doc=release_doc, gate_results_dir=gates_dir,
    )
    return {"release_outcome": release_outcome}


def _release_gate_result(trail_path: Path, work_item: str) -> dict:
    events = [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    gate_event = next(
        e for e in events if e["type"] == "gate.evaluated" and e["stage"] == "release" and e["work_item"] == work_item
    )
    result_path = Path(gate_event["artifact"]["path"])
    return json.loads(result_path.read_bytes().decode("utf-8"))


def case_seven_stage_chain_on_one_candidate_commit_passes_prior_gates_passed_on_commit() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        gates_dir = root / ".delivery/artifacts/gates"
        port = FakeAdapter(trail_path=trail_path, decide=lambda _p, _o: None)
        forge = FakeForge(repository="fake-owner/fake-repo")

        result = _run_chain(
            root, port=port, trail_path=trail_path, gates_dir=gates_dir, forge=forge,
            commit_for=lambda _stage: _CANDIDATE_COMMIT,
        )
        outcome = result["release_outcome"]
        record(outcome.status == "exited" and outcome.outcome == "pass", "release exits pass on a real seven-stage chain", str(outcome))

        gate_result = _release_gate_result(trail_path, _WORK_ITEM)
        criteria = {c["id"]: c for c in gate_result["criteria"]}
        record(
            criteria["prior-gates-passed-on-commit"]["verdict"] == "pass",
            "prior-gates-passed-on-commit passes a real seven-stage run on one candidate commit",
            criteria["prior-gates-passed-on-commit"],
        )
        record(gate_result["outcome"] == "pass", "the release gate as a whole passes", gate_result["outcome"])

        validator = load_schema("evidence/schema/event.schema.json")
        lines = trail_path.read_text(encoding="utf-8").splitlines()
        record(not evidence_problems(lines, str(trail_path), validator), "the full seven-stage trail is validate.py-clean")

        shape_validator = load_schema("gates/gate-result.schema.json")
        shape_errors = [e.message for e in shape_validator.iter_errors(gate_result)]
        record(not shape_errors, "the release gate-result matches gates/gate-result.schema.json", "; ".join(shape_errors))
        result_problems = gate_result_problems(gate_result, _GATE_SPECS["release-readiness"], "release gate result", True)
        record(not result_problems, "the release gate-result is validate.py-clean", "; ".join(result_problems))

        events = [json.loads(line) for line in lines if line.strip()]
        commits_by_stage = {
            e["stage"]: e.get("commit")
            for e in events
            if e["type"] == "gate.evaluated" and e["stage"] != "release"
        }
        record(
            all(c == _CANDIDATE_COMMIT for c in commits_by_stage.values()) and len(commits_by_stage) == 5,
            "all five prior stages stamped the same candidate commit on their gate.evaluated events",
            str(commits_by_stage),
        )


def case_seven_stage_chain_with_one_stage_on_a_different_commit_fails_prior_gates_passed_on_commit() -> None:
    """Models a late rebase: `discovery` through `implementation` ran on the original candidate,
    but `verification` (and therefore what `release` is asked to ship) is on a different commit.
    `prior-gates-passed-on-commit` must fail and name `verification` — read back from a trail
    four *other* real runner calls also wrote to, not a seed built to produce this mismatch."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        gates_dir = root / ".delivery/artifacts/gates"
        port = FakeAdapter(trail_path=trail_path, decide=lambda _p, _o: None)
        forge = FakeForge(repository="fake-owner/fake-repo")

        rebased_commit = "ebabed1234567890ebabed1234567890ebabed12"

        def commit_for(stage: str) -> str:
            return rebased_commit if stage == "verification" else _CANDIDATE_COMMIT

        result = _run_chain(
            root, port=port, trail_path=trail_path, gates_dir=gates_dir, forge=forge,
            commit_for=commit_for, work_item="wi-seven-stage-mismatch",
        )
        outcome = result["release_outcome"]
        record(outcome.status == "exited", "release still exits (the human decision is independent of the gate verdict)", str(outcome))

        gate_result = _release_gate_result(trail_path, "wi-seven-stage-mismatch")
        criteria = {c["id"]: c for c in gate_result["criteria"]}
        record(
            criteria["prior-gates-passed-on-commit"]["verdict"] == "fail",
            "prior-gates-passed-on-commit fails when one real stage ran on a different commit",
            criteria["prior-gates-passed-on-commit"],
        )
        note = criteria["prior-gates-passed-on-commit"].get("note", "")
        record("verification" in note, "the failure names verification as the offending stage", note)
        record(
            "discovery" not in note and "architecture" not in note and "implementation" not in note,
            "the failure does not also blame stages that actually matched",
            note,
        )


def case_verification_fails_when_the_forge_resolved_head_does_not_match_the_candidate_commit() -> None:
    """Board review of PR #21, reproduced end to end: every stage — including `verification` —
    asserts the same candidate commit "B", but the forge reports the PR's live head as a
    different commit "A" (modelling a rebase or force-push after `verification` was last asked
    to run). Before this fix, `verification` recorded pass/B regardless of what the forge
    actually resolved, and `release`'s `prior-gates-passed-on-commit` read that recorded pass/B
    at face value and exited pass too — the exact defect the board found and rejected PR #21
    for. After the fix, `ci-green-on-head` fails closed on the mismatch, `verification` exits
    `fail` (not `pass`), and `prior-gates-passed-on-commit` correctly reports `verification` as
    not having established the commit actually being released."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        gates_dir = root / ".delivery/artifacts/gates"
        port = FakeAdapter(trail_path=trail_path, decide=lambda _p, _o: None)
        forge = FakeForge(repository="fake-owner/fake-repo")

        forge_head = "a" * 40  # the forge's real, live head: "A"

        result = _run_chain(
            root, port=port, trail_path=trail_path, gates_dir=gates_dir, forge=forge,
            commit_for=lambda _stage: _CANDIDATE_COMMIT,  # every stage, including verification, asserts "B"
            work_item="wi-seven-stage-forge-mismatch",
            verification_forge_head=forge_head,
            expect_verification_outcome="fail",
        )
        outcome = result["release_outcome"]
        record(
            outcome.status == "exited",
            "release still exits (the human decision is independent of the gate verdict)",
            str(outcome),
        )

        gate_result = _release_gate_result(trail_path, "wi-seven-stage-forge-mismatch")
        criteria = {c["id"]: c for c in gate_result["criteria"]}
        record(
            criteria["prior-gates-passed-on-commit"]["verdict"] == "fail",
            "prior-gates-passed-on-commit fails when verification's own CI check never established the candidate as green",
            criteria["prior-gates-passed-on-commit"],
        )
        note = criteria["prior-gates-passed-on-commit"].get("note", "")
        record("verification" in note, "the failure names verification as the offending stage", note)

        events = [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        verif_gate_event = next(
            e
            for e in events
            if e["type"] == "gate.evaluated"
            and e["stage"] == "verification"
            and e["work_item"] == "wi-seven-stage-forge-mismatch"
        )
        record(
            verif_gate_event["outcome"] == "fail",
            "verification's own gate.evaluated event records fail, not pass, when the forge-resolved head does not match the candidate",
            verif_gate_event,
        )


def case_verification_passes_when_the_forge_resolved_head_matches_the_candidate_commit() -> None:
    """Sibling accept case to the mismatch above, proven explicitly against the forge-identity
    check rather than only incidentally via the ordinary good-path chain: matching identities
    must still pass, not just mismatched ones fail."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        gates_dir = root / ".delivery/artifacts/gates"
        port = FakeAdapter(trail_path=trail_path, decide=lambda _p, _o: None)
        forge = FakeForge(repository="fake-owner/fake-repo")

        result = _run_chain(
            root, port=port, trail_path=trail_path, gates_dir=gates_dir, forge=forge,
            commit_for=lambda _stage: _CANDIDATE_COMMIT,
            work_item="wi-seven-stage-forge-match",
            verification_forge_head=_CANDIDATE_COMMIT,  # the forge's live head genuinely is the candidate
            expect_verification_outcome="pass",
        )
        outcome = result["release_outcome"]
        record(
            outcome.status == "exited" and outcome.outcome == "pass",
            "release exits pass when the forge-resolved head matches the candidate",
            str(outcome),
        )

        gate_result = _release_gate_result(trail_path, "wi-seven-stage-forge-match")
        criteria = {c["id"]: c for c in gate_result["criteria"]}
        record(
            criteria["prior-gates-passed-on-commit"]["verdict"] == "pass",
            "prior-gates-passed-on-commit passes when verification's forge-checked identity genuinely matches the candidate",
            criteria["prior-gates-passed-on-commit"],
        )


CASES = [
    case_seven_stage_chain_on_one_candidate_commit_passes_prior_gates_passed_on_commit,
    case_seven_stage_chain_with_one_stage_on_a_different_commit_fails_prior_gates_passed_on_commit,
    case_verification_fails_when_the_forge_resolved_head_does_not_match_the_candidate_commit,
    case_verification_passes_when_the_forge_resolved_head_matches_the_candidate_commit,
]


def main() -> int:
    for case in CASES:
        try:
            case()
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{case.__name__}: raised {exc!r}")
    print(f"test_seven_stage_candidate_commit: {passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
