#!/usr/bin/env python3
"""The `discovery` stage runner (PRO-27): `delivery/runners/discovery.py` against
`delivery/stage_runner.py` and `gates/evidence-sufficiency.yaml`.

Same discipline as `tools/test_stage_runner.py`: accept and reject cases both, for the
gate evaluator and for the end-to-end run, so a check that has only ever been seen green is
not known to be a check.

Run: python tools/test_discovery_runner.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import yaml  # noqa: E402

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from delivery.runners import discovery as runner  # noqa: E402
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
_STAGE = _CORE_STAGES["discovery"]
_GATE = effective_gate(_STAGE, None, _GATE_SPECS[_STAGE["gate"]["id"]])


def _good_input() -> runner.DiscoveryInput:
    return runner.DiscoveryInput(
        short_name="invoice location",
        condition="Support spends two days locating invoices, forty times a week.",
        who_and_how_much="Support team, ~40 requests a week, 2 days median resolution.",
        claims=(runner.Claim("Support resolves ~40 invoice-location requests/week", ("E1",)),),
        sources=(
            runner.EvidenceSource(
                "E1", "ticket volume over the last quarter", "helpdesk export", "2026-10-01", "direct",
                "any support lead with helpdesk access",
            ),
        ),
        assumptions=(
            runner.Assumption("Request volume is steady month to month", "A spike in tickets next month", "1 day to check"),
        ),
        already_true="Support maintains a shared spreadsheet of recent lookups today.",
        why_now="Nothing forces this quarter, but the spreadsheet is near its row limit.",
        recommendation="Proceed to requirements.",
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
            "well-evidenced brief passes all three criteria",
            str([(v.id, v.verdict, v.note) for v in verdicts]),
        )


def case_solution_dressed_as_condition_fails_problem_is_a_condition() -> None:
    """The violation `gates/evidence-sufficiency.yaml`'s `problem-is-a-condition` exists to
    catch: planted here, confirmed caught, and the companion accept case above proves it does
    not fire on an honest brief."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bad = runner.DiscoveryInput(
            short_name="invoice search",
            condition="We need a search bar for invoices.",
            who_and_how_much="n/a",
            claims=(runner.Claim("Users cannot find invoices", ("E1",)),),
            sources=(runner.EvidenceSource("E1", "x", "x", "2026-10-01", "direct", "x"),),
            assumptions=(runner.Assumption("x", "x", "x"),),
            already_true="x",
            why_now="x",
            recommendation="x",
        )
        runner.produce_artifacts(root, bad)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["problem-is-a-condition"].verdict == "fail",
            "a solution stated as the condition fails problem-is-a-condition",
            verdicts["problem-is-a-condition"].verdict,
        )
        record(
            verdicts["evidence-per-claim"].verdict == "pass" and verdicts["assumptions-declared"].verdict == "pass",
            "the other two criteria are unaffected by that one failure",
        )


def case_claim_with_no_evidence_fails_evidence_per_claim() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = _good_input()
        unevidenced = runner.DiscoveryInput(**{**doc.__dict__, "claims": (runner.Claim("An unevidenced claim", ()),)})
        runner.produce_artifacts(root, unevidenced)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["evidence-per-claim"].verdict == "fail",
            "a claim citing no evidence fails evidence-per-claim",
            verdicts["evidence-per-claim"].verdict,
        )


def case_claim_citing_unknown_evidence_id_fails_evidence_per_claim() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = _good_input()
        unknown_ref = runner.DiscoveryInput(**{**doc.__dict__, "claims": (runner.Claim("A claim", ("E99",)),)})
        runner.produce_artifacts(root, unknown_ref)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["evidence-per-claim"].verdict == "fail",
            "a claim citing an evidence id absent from the log fails evidence-per-claim",
            verdicts["evidence-per-claim"].verdict,
        )


def case_no_assumptions_fails_assumptions_declared() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = _good_input()
        none_declared = runner.DiscoveryInput(**{**doc.__dict__, "assumptions": ()})
        runner.produce_artifacts(root, none_declared)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["assumptions-declared"].verdict == "fail",
            "zero assumptions fails assumptions-declared",
            verdicts["assumptions-declared"].verdict,
        )


def case_assumption_with_no_falsifier_fails_assumptions_declared() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        doc = _good_input()
        no_falsifier = runner.DiscoveryInput(
            **{**doc.__dict__, "assumptions": (runner.Assumption("Something believed", "", "a day"),)}
        )
        runner.produce_artifacts(root, no_falsifier)
        verdicts = {v.id: v for v in runner.evaluate_gate(_GATE, root)}
        record(
            verdicts["assumptions-declared"].verdict == "fail",
            "an assumption with no falsifier fails assumptions-declared",
            verdicts["assumptions-declared"].verdict,
        )


# ---------------------------------------------------------------------------
# End to end: run_stage via FakeAdapter, assert the trail and the gate result.
# ---------------------------------------------------------------------------


def case_end_to_end_run_produces_the_declared_trail() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        trail_path = root / ".delivery/evidence/trail.jsonl"
        gates_dir = root / ".delivery/artifacts/gates"
        port = FakeAdapter(trail_path=trail_path, project="demo", run="run-discovery")

        outcome = runner.run(
            port=port,
            trail_path=trail_path,
            work_item="wi-discovery",
            project_root=root,
            stage=_STAGE,
            gate=_GATE,
            doc=_good_input(),
            commit="abc1234567890abc1234567890abc1234567890",
            gate_results_dir=gates_dir,
        )

        record(outcome.status == "exited", "discovery with no human decision exits in one call", outcome.status)
        record(outcome.outcome == "pass", "a fully-evidenced brief rolls up to pass", str(outcome.outcome))

        events = [
            __import__("json").loads(line)
            for line in trail_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        types = [e["type"] for e in events]
        record(
            types == ["stage.entered", "artifact.produced", "artifact.produced", "gate.evaluated", "stage.exited"],
            "event sequence is entered -> 2x artifact -> gate -> exited",
            str(types),
        )
        kinds = {e["artifact"]["kind"] for e in events if e["type"] == "artifact.produced"}
        record(kinds == {"problem-brief", "evidence-log"}, "both declared artifacts are recorded", str(kinds))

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
        result = __import__("json").loads(result_path.read_bytes().decode("utf-8"))
        shape_validator = load_schema("gates/gate-result.schema.json")
        shape_errors = [e.message for e in shape_validator.iter_errors(result)]
        record(not shape_errors, "gate-result matches gates/gate-result.schema.json", "; ".join(shape_errors))
        result_problems = gate_result_problems(result, _GATE_SPECS["evidence-sufficiency"], str(result_path), True)
        record(not result_problems, "gate-result is validate.py-clean", "; ".join(result_problems))


def main() -> int:
    for name, func in sorted(globals().items()):
        if name.startswith("case_") and callable(func):
            func()
    print(f"test_discovery_runner: {passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
