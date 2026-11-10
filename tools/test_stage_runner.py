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

import hashlib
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


def _assert_gate_result_valid(path: Path, gate_id: str, blocking: bool, label: str, *, digest: str | None = None) -> None:
    body = path.read_bytes()
    if digest is not None:
        record(
            hashlib.sha256(body).hexdigest() == digest,
            f"{label}: gate.evaluated's recorded digest matches the result file's actual bytes",
        )
    result = json.loads(body.decode("utf-8"))
    spec = _GATE_SPECS[gate_id]
    validator = load_schema("gates/gate-result.schema.json")
    shape_errors = [e.message for e in validator.iter_errors(result)]
    record(not shape_errors, f"{label}: gate-result matches schema", "; ".join(shape_errors))
    problems = gate_result_problems(result, spec, str(path), blocking)
    record(not problems, f"{label}: gate-result is validate.py-clean", "; ".join(problems))


def _gate_result_artifact(trail_path: Path, stage_id: str, gate_id: str, *, nth: int = -1) -> dict:
    """The `artifact` `{kind, path, digest}` off the nth `gate.evaluated` event recorded for
    `(stage_id, gate_id)` — the one way a caller is meant to find a gate result, now that the
    filename is content-addressed rather than fixed. Reading the trail rather than guessing a
    filename is itself part of what this suite is proving: a result is recoverable only through
    the event that names it."""
    matches = [
        e
        for e in _trail_events(trail_path)
        if e.get("type") == "gate.evaluated" and e.get("stage") == stage_id and e.get("gate") == gate_id
    ]
    artifact = matches[nth].get("artifact")
    assert artifact is not None, f"gate.evaluated for ({stage_id}, {gate_id}) carries no artifact reference"
    return artifact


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
        artifact = _gate_result_artifact(trail_path, "discovery", "evidence-sufficiency")
        _assert_gate_result_valid(
            Path(artifact["path"]), "evidence-sufficiency", True, "no-decision/pass", digest=artifact["digest"]
        )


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
        artifact = _gate_result_artifact(trail_path, "discovery", "evidence-sufficiency")
        _assert_gate_result_valid(
            Path(artifact["path"]), "evidence-sufficiency", True, "blocking-gate/skip", digest=artifact["digest"]
        )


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
        artifact = _gate_result_artifact(trail_path, "outcomes", "outcome-reported")
        _assert_gate_result_valid(
            Path(artifact["path"]), "outcome-reported", False, "advisory-gate/skip", digest=artifact["digest"]
        )


# ---------------------------------------------------------------------------
# Accept: a gate evaluated twice for the same stage (the real trigger is rework: a rejected
# decision exits the stage, and a later fresh run evaluates the same gate again) must leave
# both evaluations durable and recoverable, not have the second overwrite the first.
# ---------------------------------------------------------------------------


def case_two_successive_gate_evaluations_both_remain_recoverable() -> None:
    """The board's PR #16 review reproduced this: `_write_gate_result` wrote every evaluation
    of a given stage+gate to the same fixed `{stage}-{gate}.json`, so a second evaluation
    silently destroyed the first — and the first `gate.evaluated` event had nothing on it
    pointing anywhere else, so there was no way to tell from the trail alone. Fixed by naming
    the file after the digest of what it holds and putting that path+digest on the
    `gate.evaluated` event itself (`gates/gate-result.schema.json`'s own words: "referenced by
    digest from the gate.evaluated event"). This proves it the way it actually happens — two
    fresh runs of the same stage, not a direct call into `_write_gate_result`."""
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        port = FakeAdapter(trail_path=trail_path)
        gate = _gate_for("discovery")
        ids = _criterion_ids(gate)

        outcome1 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-rerun",
            stage_id="discovery",
            gate=gate,
            human_decision=_CORE_STAGES["discovery"]["human_decision"],
            produce_artifacts=lambda: [runner.ArtifactSpec(kind="problem-brief", path="x/problem-brief.md")],
            evaluate_gate=lambda artifacts: _all_pass(ids),
            gate_results_dir=tmp / "gates",
        )
        record(outcome1.outcome == "pass", "first evaluation: all-pass rolls up to pass", str(outcome1.outcome))

        def half_skipped(_artifacts):
            verdicts = _all_pass(ids)
            verdicts[0] = runner.CriterionVerdict(id=ids[0], verdict="skipped", note="rerun did not check this")
            return verdicts

        # classify_stage sees a closed stage.entered/stage.exited pair after outcome1 and reads
        # this as fresh again — the same re-entry a rework loop produces in production, not a
        # shape this test invented.
        outcome2 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-rerun",
            stage_id="discovery",
            gate=gate,
            human_decision=_CORE_STAGES["discovery"]["human_decision"],
            produce_artifacts=lambda: [runner.ArtifactSpec(kind="problem-brief", path="x/problem-brief.md")],
            evaluate_gate=half_skipped,
            gate_results_dir=tmp / "gates",
        )
        record(outcome2.outcome == "blocked", "second evaluation: a skip rolls up to blocked, not pass", str(outcome2.outcome))

        gate_events = [
            e
            for e in _trail_events(trail_path)
            if e.get("type") == "gate.evaluated" and e.get("stage") == "discovery" and e.get("gate") == gate["id"]
        ]
        record(len(gate_events) == 2, "two fresh runs record two gate.evaluated events", str(len(gate_events)))

        ref1 = gate_events[0].get("artifact") if len(gate_events) == 2 else None
        ref2 = gate_events[1].get("artifact") if len(gate_events) == 2 else None
        record(bool(ref1 and ref2), "both gate.evaluated events carry an artifact reference", f"{ref1!r}, {ref2!r}")
        record(
            bool(ref1) and bool(ref2) and ref1.get("path") != ref2.get("path"),
            "the two evaluations are recorded as two distinct files, not one overwriting the other",
            f"{ref1} vs {ref2}",
        )
        record(
            bool(ref1) and bool(ref2) and ref1.get("digest") != ref2.get("digest"),
            "the two evaluations carry two distinct digests",
        )

        if ref1 and ref2:
            for ref, expected_outcome, label in ((ref1, "pass", "first"), (ref2, "blocked", "second")):
                path = Path(ref["path"])
                record(path.is_file(), f"{label} evaluation's file still exists on disk", str(path))
                body = path.read_bytes()
                actual_digest = hashlib.sha256(body).hexdigest()
                record(
                    actual_digest == ref["digest"],
                    f"{label} evaluation's recorded digest matches the file's current bytes",
                    f"recorded={ref['digest']} actual={actual_digest}",
                )
                result = json.loads(body)
                record(
                    result.get("outcome") == expected_outcome,
                    f"{label} evaluation's own verdict is recoverable from its file, not clobbered by the other",
                    f"expected {expected_outcome!r}, file has {result.get('outcome')!r}",
                )
            _assert_gate_result_valid(Path(ref1["path"]), gate["id"], gate["blocking"], "two-evaluations/first", digest=ref1["digest"])
            _assert_gate_result_valid(Path(ref2["path"]), gate["id"], gate["blocking"], "two-evaluations/second", digest=ref2["digest"])
        _assert_trail_valid(trail_path, "two-evaluations")


def case_fixed_filename_would_have_destroyed_the_first_evaluation() -> None:
    """Mutation proof, not an assertion by comment: this writes the exact two payloads
    `case_two_successive_gate_evaluations_both_remain_recoverable` produces through the fixed
    `{stage}-{gate}.json` name `_write_gate_result` used before this fix, to show concretely
    what that name did — the production code no longer contains this scheme to revert and
    re-run, so this reconstructs it rather than calling a function that no longer exists."""
    with tempfile.TemporaryDirectory() as tmp_s:
        gates_dir = Path(tmp_s) / "gates"
        gates_dir.mkdir()
        old_style_path = gates_dir / "discovery-evidence-sufficiency.json"

        first = {
            "schema_version": 1, "gate": "evidence-sufficiency", "stage": "discovery",
            "at": "2026-01-01T00:00:00Z", "blocking": True, "outcome": "pass",
            "criteria": [{"id": "c1", "verdict": "pass"}],
        }
        second = {
            **first, "outcome": "blocked",
            "criteria": [{"id": "c1", "verdict": "skipped", "note": "rerun did not check this"}],
        }

        old_style_path.write_text(json.dumps(first), encoding="utf-8")
        first_digest = hashlib.sha256(old_style_path.read_bytes()).hexdigest()
        old_style_path.write_text(json.dumps(second), encoding="utf-8")  # the second evaluation, same fixed name

        recovered = json.loads(old_style_path.read_text(encoding="utf-8"))
        record(
            recovered.get("outcome") != first.get("outcome"),
            "fixed-name scheme: the first evaluation's outcome is gone, overwritten by the second",
            f"file now reads outcome={recovered.get('outcome')!r}",
        )
        record(
            hashlib.sha256(old_style_path.read_bytes()).hexdigest() != first_digest,
            "fixed-name scheme: a digest recorded against the first evaluation no longer resolves to any real file",
        )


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
        artifact = _gate_result_artifact(trail_path, "requirements", "definition-of-ready")
        _assert_gate_result_valid(
            Path(artifact["path"]), "definition-of-ready", True, "requirements/approved", digest=artifact["digest"]
        )


def case_resuming_with_a_different_request_key_is_refused_not_silently_resolved() -> None:
    """Board review of PR #20 (2026-11-05): the generic mechanism behind both decision-bearing
    stages. `classify_stage` finds a pending decision by (stage, work_item) alone, with no
    notion of *which attempt* — correct as long as only one attempt is ever in flight, wrong the
    moment a resuming call is for a different candidate than the one still pending. Proven here
    directly against `run_stage`, independent of either runner, so the guard is known to be a
    property of the generic machinery and not an accident of how `release.py`/`requirements.py`
    happen to call it."""
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        port = FakeAdapter(trail_path=trail_path, decide=lambda _p, _o: None)
        gate = _gate_for("requirements")
        ids = _criterion_ids(gate)

        outcome1 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-mismatch",
            stage_id="requirements",
            gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=_produce_requirements_artifacts,
            evaluate_gate=lambda artifacts: _all_pass(ids),
            decision=_requirements_decision("approve-measures:digest-v1"),
            gate_results_dir=tmp / "gates",
        )
        record(outcome1.status == "paused", "fresh call with digest-v1 pauses", outcome1.status)

        # The artifacts changed underneath the pending decision (a new digest), and a caller
        # resumes naming the *new* attempt's key while the old one is still unanswered.
        raised = False
        try:
            runner.run_stage(
                port=port,
                trail_path=trail_path,
                work_item="wi-mismatch",
                stage_id="requirements",
                gate=gate,
                human_decision=_CORE_STAGES["requirements"]["human_decision"],
                produce_artifacts=lambda: (_ for _ in ()).throw(AssertionError("must not re-run while resolving a mismatch")),
                evaluate_gate=lambda artifacts: _all_pass(ids),
                decision=_requirements_decision("approve-measures:digest-v2"),
                gate_results_dir=tmp / "gates",
            )
        except runner.StageBlockedOnCandidateMismatch as exc:
            raised = True
            record(
                "digest-v1" in str(exc) and "digest-v2" in str(exc),
                "the error names both the pending key and the one just asked for",
                str(exc),
            )
        record(raised, "a resume naming a different request_key is refused rather than resolved against the pending one")

        events_after_mismatch = [e["type"] for e in _trail_events(trail_path)]
        record(
            events_after_mismatch == ["stage.entered", "artifact.produced", "artifact.produced", "gate.evaluated", "human.decision_requested"],
            "the refused mismatch records nothing new",
            str(events_after_mismatch),
        )

        # The pending (digest-v1) decision is still answerable normally: the guard rejects the
        # wrong candidate, not every resume.
        port.answer(outcome1.decision_handle.id, "approve", reason="measures look right")
        outcome2 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-mismatch",
            stage_id="requirements",
            gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=lambda: (_ for _ in ()).throw(AssertionError("must not re-run on an answered resume")),
            evaluate_gate=lambda artifacts: _all_pass(ids),
            decision=_requirements_decision("approve-measures:digest-v1"),
            gate_results_dir=tmp / "gates",
        )
        record(outcome2.status == "exited" and outcome2.outcome == "pass", "resuming with the matching key still exits normally", str(outcome2.outcome))
        _assert_trail_valid(trail_path, "requirements/mismatch-then-matched")


def case_resuming_with_a_different_commit_is_refused_even_when_request_key_matches() -> None:
    """PRO-49 (board rejection of PR #22's first round, reproduction 2): `requirements`'s
    `approve-measures` request_key is a digest of its *rendered artifacts*, not of the commit
    (`delivery/runners/requirements.py`'s own docstring) — so a resuming call for a genuinely
    different candidate commit, with identical content, supplies the exact same request_key the
    case above relies on to detect a changed candidate, and that check never fires. Proven here
    with the request_key held constant across both calls and only `commit` changed, so this is
    known to be a property of the new, independent commit check — not an accident of the
    request_key check happening to also cover it. Also proves the check fires *before*
    `port.resume_human_decision` is called: if it did not, `produce_artifacts` below would be
    unreachable (the resume path never calls it) but `human.decision_answered` would still land
    on the trail, which the event-count assertion below would catch."""
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        port = FakeAdapter(trail_path=trail_path, decide=lambda _p, _o: None)
        gate = _gate_for("requirements")
        ids = _criterion_ids(gate)
        commit_a = "aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111"
        commit_b = "bbbb2222bbbb2222bbbb2222bbbb2222bbbb2222"

        outcome1 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-commit-mismatch",
            stage_id="requirements",
            gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=_produce_requirements_artifacts,
            evaluate_gate=lambda artifacts: _all_pass(ids),
            decision=_requirements_decision("approve-measures:digest-same"),
            gate_results_dir=tmp / "gates",
            commit=commit_a,
        )
        record(outcome1.status == "paused", "fresh call at commit A pauses", outcome1.status)

        raised = False
        try:
            runner.run_stage(
                port=port,
                trail_path=trail_path,
                work_item="wi-commit-mismatch",
                stage_id="requirements",
                gate=gate,
                human_decision=_CORE_STAGES["requirements"]["human_decision"],
                produce_artifacts=lambda: (_ for _ in ()).throw(AssertionError("must not re-run while resolving a commit mismatch")),
                evaluate_gate=lambda artifacts: _all_pass(ids),
                # Same request_key as the fresh call — content has not changed — only the
                # candidate commit has. The request_key check alone would wave this through.
                decision=_requirements_decision("approve-measures:digest-same"),
                gate_results_dir=tmp / "gates",
                commit=commit_b,
            )
        except runner.StageBlockedOnCandidateMismatch as exc:
            raised = True
            record(
                commit_a in str(exc) and commit_b in str(exc),
                "the error names both the commit the decision was opened against and the one just supplied",
                str(exc),
            )
        record(raised, "a resume naming a different commit is refused even though request_key matches")

        events_after_mismatch = [e["type"] for e in _trail_events(trail_path)]
        record(
            events_after_mismatch == ["stage.entered", "artifact.produced", "artifact.produced", "gate.evaluated", "human.decision_requested"],
            "the refused commit mismatch records nothing new — no human.decision_answered, nothing",
            str(events_after_mismatch),
        )

        # The pending decision is still answerable normally at the commit it was actually
        # opened for: the guard rejects the wrong candidate, not every resume.
        port.answer(outcome1.decision_handle.id, "approve", reason="measures look right")
        outcome2 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-commit-mismatch",
            stage_id="requirements",
            gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=lambda: (_ for _ in ()).throw(AssertionError("must not re-run on an answered resume")),
            evaluate_gate=lambda artifacts: _all_pass(ids),
            decision=_requirements_decision("approve-measures:digest-same"),
            gate_results_dir=tmp / "gates",
            commit=commit_a,
        )
        record(
            outcome2.status == "exited" and outcome2.outcome == "pass",
            "resuming at the matching commit still exits normally",
            str(outcome2.outcome),
        )
        exited = [e for e in _trail_events(trail_path) if e["type"] == "stage.exited"][-1]
        record(exited.get("commit") == commit_a, "the recorded stage.exited carries the commit it actually ran at", exited)
        _assert_trail_valid(trail_path, "requirements/commit-mismatch-then-matched")


def case_resuming_with_a_short_commit_prefix_of_the_recorded_commit_is_accepted_not_refused() -> None:
    """PRO-55, round 5 on PR #22, finding D. Before this fix, the commit check this module adds
    (`run_stage`'s `if recorded_commit != commit`) compared candidate commits with plain `==`,
    but `_COMMIT_RE` (`delivery/run.py`) accepts anything from 7 to 40 hex characters — so a
    resume naming a short, honest prefix of the exact commit a decision was opened against
    (`--commit 19ba720` against a recorded full 40-character SHA for the same candidate) was
    wrongly refused as a mismatch. `commits_match` fixes that by comparing prefixes, not bytes.

    Two things must both hold, so a `commits_match` that always returns `True` could not pass
    this case by doing nothing: a genuine prefix of the recorded commit resumes normally, and a
    same-length commit that is merely similar but is *not* a prefix is still refused."""
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        port = FakeAdapter(trail_path=trail_path, decide=lambda _p, _o: None)
        gate = _gate_for("requirements")
        ids = _criterion_ids(gate)
        commit_full = "19ba720aaaa1111aaaa1111aaaa1111aaaa1111"
        commit_prefix = commit_full[:7]
        assert commit_prefix != commit_full

        outcome1 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-commit-prefix",
            stage_id="requirements",
            gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=_produce_requirements_artifacts,
            evaluate_gate=lambda artifacts: _all_pass(ids),
            decision=_requirements_decision("approve-measures:prefix-match"),
            gate_results_dir=tmp / "gates",
            commit=commit_full,
        )
        record(outcome1.status == "paused", "fresh call at the full commit pauses", outcome1.status)

        # Reject: a same-length commit that merely shares no relation to the recorded one must
        # still be refused — proves this is a prefix match, not "any length is fine".
        unrelated_same_length = "bbbbbbb"
        raised = False
        try:
            runner.run_stage(
                port=port,
                trail_path=trail_path,
                work_item="wi-commit-prefix",
                stage_id="requirements",
                gate=gate,
                human_decision=_CORE_STAGES["requirements"]["human_decision"],
                produce_artifacts=lambda: (_ for _ in ()).throw(AssertionError("must not re-run while resolving a commit mismatch")),
                evaluate_gate=lambda artifacts: _all_pass(ids),
                decision=_requirements_decision("approve-measures:prefix-match"),
                gate_results_dir=tmp / "gates",
                commit=unrelated_same_length,
            )
        except runner.StageBlockedOnCandidateMismatch:
            raised = True
        record(raised, "an unrelated commit of the same length as a valid prefix is still refused")

        # Accept: a genuine prefix of the recorded commit, lowercase, resumes normally.
        port.answer(outcome1.decision_handle.id, "approve", reason="measures look right")
        outcome2 = runner.run_stage(
            port=port,
            trail_path=trail_path,
            work_item="wi-commit-prefix",
            stage_id="requirements",
            gate=gate,
            human_decision=_CORE_STAGES["requirements"]["human_decision"],
            produce_artifacts=lambda: (_ for _ in ()).throw(AssertionError("must not re-run on an answered resume")),
            evaluate_gate=lambda artifacts: _all_pass(ids),
            decision=_requirements_decision("approve-measures:prefix-match"),
            gate_results_dir=tmp / "gates",
            commit=commit_prefix,
        )
        record(
            outcome2.status == "exited" and outcome2.outcome == "pass",
            "resuming with a short prefix of the recorded commit is accepted, not refused",
            str(outcome2.status),
        )
        exited = [e for e in _trail_events(trail_path) if e["type"] == "stage.exited"][-1]
        record(exited.get("commit") == commit_prefix, "the recorded stage.exited carries the commit this resuming call actually supplied", exited)
        _assert_trail_valid(trail_path, "requirements/commit-prefix-match")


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


def case_corrupt_trail_propagates_uncaught_from_run_stage() -> None:
    """QSR follow-up (PRO-23, on PR #16): confirmed correct by a standalone repro, but nothing
    committed proved it through `run_stage`'s own call path — only the port's decision-scan
    suites cover `CorruptEvidenceTrail` propagation, and those exercise `pending_decisions`,
    not `classify_stage`. Plants the exact violation `_read_trail_events` exists to catch
    (a trail line that is not valid JSON) and proves `run_stage` lets it propagate rather than
    swallowing it into a wrong classification — so a future `try/except` wrapped around
    `classify_stage`'s call chain cannot silently reintroduce swallowing without a test here
    noticing."""
    with tempfile.TemporaryDirectory() as tmp_s:
        tmp = Path(tmp_s)
        trail_path = _new_trail(tmp)
        trail_path.write_text("{this is not valid json\n", encoding="utf-8")
        port = FakeAdapter(trail_path=trail_path)
        gate = _gate_for("discovery")

        raised = False
        try:
            runner.run_stage(
                port=port,
                trail_path=trail_path,
                work_item="wi-corrupt",
                stage_id="discovery",
                gate=gate,
                human_decision=_CORE_STAGES["discovery"]["human_decision"],
                produce_artifacts=lambda: (_ for _ in ()).throw(
                    AssertionError("must not run the stage's work against an unreadable trail")
                ),
                evaluate_gate=lambda artifacts: _all_pass(_criterion_ids(gate)),
                gate_results_dir=tmp / "gates",
            )
        except runner.CorruptEvidenceTrail as exc:
            raised = True
            record("line 1" in str(exc), "corrupt trail: exception names the offending line", str(exc))
        record(raised, "run_stage lets CorruptEvidenceTrail propagate rather than catching it into a status")

        # Mutation proof this is load-bearing, not merely true by inspection today: if
        # classify_stage's read were wrapped to swallow a bad line instead of raising, the
        # case above would stop seeing CorruptEvidenceTrail. Demonstrated directly rather than
        # asserted, by calling the lower-level read function the same way run_stage does and
        # confirming it is in fact the thing raising.
        try:
            runner._read_trail_events(trail_path)
            record(False, "corrupt trail: _read_trail_events itself raises on the bad line")
        except runner.CorruptEvidenceTrail:
            record(True, "corrupt trail: _read_trail_events itself raises on the bad line")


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
    case_two_successive_gate_evaluations_both_remain_recoverable,
    case_fixed_filename_would_have_destroyed_the_first_evaluation,
    case_requirements_stage_pauses_then_resumes_to_approved,
    case_resuming_with_a_different_request_key_is_refused_not_silently_resolved,
    case_resuming_with_a_different_commit_is_refused_even_when_request_key_matches,
    case_resuming_with_a_short_commit_prefix_of_the_recorded_commit_is_accepted_not_refused,
    case_requirements_stage_rejected_records_rework_and_fails,
    case_paused_on_other_is_refused_not_resumed,
    case_corrupt_trail_propagates_uncaught_from_run_stage,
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
