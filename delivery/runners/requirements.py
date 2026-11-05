"""The `requirements` stage runner (PRO-38, S2): `produce_artifacts` + `evaluate_gate` for
`delivery.stage_runner.run_stage`, against `gates/definition-of-ready.yaml` — one of the two
remaining runners, and the one every other runner but `discovery` was waiting on:
`delivery/runners/__init__.py` used to say its output was "hand-seeded by their test suites
until a runner for it exists", because `architecture`, `verification` and `outcomes` all
declare `requirements` or `success-measures` as an input (`lifecycle/stages.yaml`).

Carries a required human decision (`approve-measures`, `policies/human-decisions.yaml`) — see
`delivery/runners/release.py` for the lifecycle's other one. Neither reimplements pause/resume;
`delivery/stage_runner.py` already owns that, and this module only supplies it a `request_key`
and the work to gate.

## request_key

`policies/human-decisions.yaml`'s own shape for `approve-measures`: a digest of the
`requirements` and `success-measures` artifacts. `run_stage` requires the `DecisionRequest` up
front — before it ever calls `produce_artifacts`, since the fresh-state validation happens
before any write — so this module renders both bodies directly from `doc` to compute the
digest, the same pure functions `produce_artifacts` calls to write them; nothing is read back
from disk to build the key.

Same `doc` -> identical rendered bodies -> identical digest -> identical request_key ->
`open_human_decision`'s own retry fast path (`delivery/orchestration/port.py`) resolves to the
one decision already recorded, so asking again with nothing changed does not put a second card
in front of the human. A changed requirement or measure changes the digest, which is a decision

`run`'s `commit` parameter (S2 continued, PRO-38) is unrelated to `request_key`: it is the
candidate commit this work item's whole lifecycle run is for — the caller's assertion, carried
unchanged across all seven stages (`docs/adr/0008-candidate-commit-identity.md`) — not a second
identity for this stage's own decision. `requirements` runs before any code exists, same as
`discovery`, so it has nothing of its own to derive a commit from; it stamps the caller's
assertion anyway so `release`'s `prior-gates-passed-on-commit` has this stage's `gate.evaluated`
event to check.
of its own and must be answered again even though the prompt's wording never changes
(`tools/test_requirements_runner.py` proves both directions directly against the port, the same
way `tools/test_decision_request_key.py` proves the general contract).

Depends on the **discovery** stage's `problem-brief` artifact already being on disk at
`project_root/.delivery/artifacts/problem-brief.md` (this stage's declared `inputs`,
`lifecycle/stages.yaml`). Nothing here reads its content back — no criterion traces a
requirement to a specific claim — but a project running this stage without discovery having
run gets a clear `FileNotFoundError` rather than silently proceeding with nothing upstream of
it, the same discipline `delivery/runners/implementation.py` applies to `plan.md`.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from delivery import evidence as evidence_mod
from delivery import stage_runner
from delivery.orchestration.port import DecisionOption
from delivery.orchestration.port import OrchestrationPort
from delivery.runners import markdown
from delivery.runners.discovery import PROBLEM_BRIEF_REL
from delivery.stage_runner import ArtifactSpec, CriterionVerdict, DecisionRequest, StageOutcome

REQUIREMENTS_REL = Path(".delivery/artifacts/requirements.md")
SUCCESS_MEASURES_REL = Path(".delivery/artifacts/success-measures.md")

_VALID_DIRECTIONS = ("increase", "decrease", "maintain")
_ACCEPTANCE_CONDITION_RE = re.compile(r"AC-\d+:\s*\S")


@dataclass(frozen=True)
class RequirementRow:
    id: str
    requirement: str
    acceptance_condition: str  # e.g. "AC-1: a search over 10k invoices returns within 1s"
    traces_to: str
    priority: str


@dataclass(frozen=True)
class MeasureRow:
    id: str
    measure: str
    source: str
    baseline: str
    direction: str  # increase | decrease | maintain
    target: str
    by_when: str


@dataclass(frozen=True)
class RequirementsInput:
    short_name: str
    requirements: tuple[RequirementRow, ...]
    out_of_scope: str
    constraints: str
    open_questions: str
    measures: tuple[MeasureRow, ...]
    how_each_measure_could_mislead: str
    what_we_are_not_measuring: str
    process_measurement: str = (
        "Not configured here. Lead time, rework, defect escape, intervention count and cost "
        "come from the evidence trail and ship in the core (ADR-0003)."
    )


def render_requirements(doc: RequirementsInput) -> str:
    rows = "\n".join(
        markdown.render_row((r.id, r.requirement, r.acceptance_condition, r.traces_to, r.priority))
        for r in doc.requirements
    )
    return f"""---
artifact: requirements
stage: requirements
role: product-analyst
gate: definition-of-ready
---

# Requirements: {doc.short_name}

## Requirements

| id | Requirement | Acceptance condition | Traces to | Priority |
|---|---|---|---|---|
{rows}

## Out of scope

{doc.out_of_scope}

## Constraints

{doc.constraints}

## Open questions

{doc.open_questions}
"""


def render_success_measures(doc: RequirementsInput) -> str:
    rows = "\n".join(
        markdown.render_row((m.id, m.measure, m.source, m.baseline, m.direction, m.target, m.by_when))
        for m in doc.measures
    )
    return f"""---
artifact: success-measures
stage: requirements
role: product-analyst
gate: definition-of-ready
decision: approve-measures
---

# Success measures: {doc.short_name}

## Measures

| id | Measure | Source | Baseline | Direction | Target | By when |
|---|---|---|---|---|---|---|
{rows}

## How each measure could mislead

{doc.how_each_measure_could_mislead}

## What we are not measuring

{doc.what_we_are_not_measuring}

## Process measurement

{doc.process_measurement}
"""


def produce_artifacts(project_root: Path, doc: RequirementsInput) -> tuple[ArtifactSpec, ...]:
    """Also requires `project_root/PROBLEM_BRIEF_REL` to already exist — the discovery stage's
    output is this stage's declared input (`lifecycle/stages.yaml`), per the module docstring."""
    if not (project_root / PROBLEM_BRIEF_REL).exists():
        raise FileNotFoundError(
            f"requirements: {PROBLEM_BRIEF_REL} does not exist — the discovery stage's "
            "problem-brief output is this stage's declared input (lifecycle/stages.yaml)"
        )
    specs = []
    for rel, kind, body in (
        (REQUIREMENTS_REL, "requirements", render_requirements(doc)),
        (SUCCESS_MEASURES_REL, "success-measures", render_success_measures(doc)),
    ):
        path = project_root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        specs.append(ArtifactSpec(kind=kind, path=str(rel), digest=evidence_mod.digest_of_file(path)))
    return tuple(specs)


def _fail(cid: str, note: str) -> CriterionVerdict:
    return CriterionVerdict(id=cid, verdict="fail", note=note)


def _pass(cid: str, evidence: tuple[str, ...] = ()) -> CriterionVerdict:
    return CriterionVerdict(id=cid, verdict="pass", evidence=evidence)


def evaluate_gate(gate: dict[str, Any], project_root: Path) -> list[CriterionVerdict]:
    requirements_body = (project_root / REQUIREMENTS_REL).read_text(encoding="utf-8")
    success_measures_body = (project_root / SUCCESS_MEASURES_REL).read_text(encoding="utf-8")

    verdicts: dict[str, CriterionVerdict] = {}

    # --- acceptance-condition-per-requirement -----------------------------------------------
    req_rows = markdown.table(markdown.section(requirements_body, "Requirements"))
    if not req_rows:
        verdicts["acceptance-condition-per-requirement"] = _fail(
            "acceptance-condition-per-requirement", "requirements.md declares no requirements"
        )
    else:
        bad = [
            row.get("id", "?")
            for row in req_rows
            if not _ACCEPTANCE_CONDITION_RE.search(row.get("acceptance condition", ""))
        ]
        verdicts["acceptance-condition-per-requirement"] = (
            _fail(
                "acceptance-condition-per-requirement",
                f"requirement(s) with no observable acceptance condition: {bad}",
            )
            if bad
            else _pass("acceptance-condition-per-requirement", evidence=(f"{REQUIREMENTS_REL}#requirements",))
        )

    # --- measure-has-source-baseline-direction ----------------------------------------------
    measure_rows = markdown.table(markdown.section(success_measures_body, "Measures"))
    if not measure_rows:
        verdicts["measure-has-source-baseline-direction"] = _fail(
            "measure-has-source-baseline-direction", "success-measures.md declares no measures"
        )
    else:
        bad = []
        for row in measure_rows:
            mid = row.get("id", "?")
            if not row.get("source", "").strip():
                bad.append(f"{mid}: no source")
            elif not row.get("baseline", "").strip():
                bad.append(f"{mid}: no baseline")
            elif row.get("direction", "").strip().lower() not in _VALID_DIRECTIONS:
                bad.append(f"{mid}: direction is not one of {_VALID_DIRECTIONS}")
        verdicts["measure-has-source-baseline-direction"] = (
            _fail("measure-has-source-baseline-direction", "; ".join(bad))
            if bad
            else _pass("measure-has-source-baseline-direction", evidence=(f"{SUCCESS_MEASURES_REL}#measures",))
        )

    # --- out-of-scope-stated -----------------------------------------------------------------
    out_of_scope = markdown.section(requirements_body, "Out of scope")
    verdicts["out-of-scope-stated"] = (
        _fail("out-of-scope-stated", "requirements.md's Out of scope section is empty")
        if not out_of_scope.strip()
        else _pass("out-of-scope-stated", evidence=(f"{REQUIREMENTS_REL}#out-of-scope",))
    )

    return [verdicts[c["id"]] for c in gate["criteria"]]


def request_key(doc: RequirementsInput) -> str:
    """`policies/human-decisions.yaml`'s own shape for `approve-measures`, computed from the
    same rendered content `produce_artifacts` writes to disk — see the module docstring."""
    digest = hashlib.sha256(
        (render_requirements(doc) + "\x00" + render_success_measures(doc)).encode("utf-8")
    ).hexdigest()
    return f"approve-measures:{digest}"


def run(
    *,
    port: OrchestrationPort,
    trail_path: Path,
    work_item: str,
    project_root: Path,
    stage: dict[str, Any],
    gate: dict[str, Any],
    doc: RequirementsInput,
    commit: str,
    gate_results_dir: Path | None = None,
    actor: dict[str, Any] | None = None,
) -> StageOutcome:
    """`commit` is the module docstring's candidate commit — required, not defaulted, and not
    to be confused with `request_key`'s digest-of-artifacts shape (see the module docstring)."""
    decision = DecisionRequest(
        request_key=request_key(doc),
        prompt=f"Approve the requirements and success measures for {doc.short_name!r}?",
        options=(
            DecisionOption(id="approve", label="Approve"),
            DecisionOption(id="approve-with-changes", label="Approve with changes"),
            DecisionOption(id="reject", label="Reject"),
        ),
    )
    return stage_runner.run_stage(
        port=port,
        trail_path=trail_path,
        work_item=work_item,
        stage_id="requirements",
        gate=gate,
        human_decision=stage.get("human_decision"),
        produce_artifacts=lambda: produce_artifacts(project_root, doc),
        evaluate_gate=lambda _artifacts: evaluate_gate(gate, project_root),
        decision=decision,
        gate_results_dir=gate_results_dir,
        actor=actor,
        commit=commit,
    )
