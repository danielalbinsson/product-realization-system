"""The `outcomes` stage runner (PRO-14, S1b): `produce_artifacts` + `evaluate_gate` for
`delivery.stage_runner.run_stage`, against `gates/outcome-reported.yaml` — the lifecycle's only
non-blocking gate, and the last of the four stages with no required human decision
(`discovery`, `architecture`, `implementation` were PRO-27; `requirements` and `release` carry
one each and are out of scope for this slice).

See the package docstring for the general shape of `evaluate_gate` here: a structural proxy for
the gate's `agent_judgement` criteria. One criterion gets more than a proxy, though:
`ledger-attached` requires the process ledger to be "generated from this project's evidence
trail, never written by hand" (ADR-0003, `templates/outcome-report.md`), and `delivery/ledger.py`
already exists to do exactly that — `build_report` + `render_markdown` run against this stage's
own `trail_path`, not a free-text field a caller could type in. The proxy only has to confirm
the embedded ledger carries that generator's own output markers rather than hand-typed numbers;
it does not have to re-implement "is this really derived" from scratch.

Depends on the **requirements** stage's `success-measures` artifact already being on disk at
`project_root/.delivery/artifacts/success-measures.md` (this stage's declared `inputs`,
`lifecycle/stages.yaml`) — `every-measure-reported` has nothing to check completeness against
otherwise. No runner produces that artifact yet, same gap `verification.py` notes for
`requirements.md`; callers seed it by hand until one exists.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from delivery import evidence as evidence_mod
from delivery import ledger as ledger_mod
from delivery import stage_runner
from delivery.orchestration.port import OrchestrationPort
from delivery.runners import markdown
from delivery.stage_runner import ArtifactSpec, CriterionVerdict, StageOutcome

SUCCESS_MEASURES_REL = Path(".delivery/artifacts/success-measures.md")
OUTCOME_REPORT_REL = Path(".delivery/artifacts/outcome-report.md")
INTAKE_BRIEF_REL = Path(".delivery/artifacts/intake-brief.md")

_VALID_MEASURE_VERDICTS = ("moved as asked", "moved the wrong way", "no change", "not yet observable")
_VALID_CONCLUSIONS = ("investigate", "proceed", "stop")


@dataclass(frozen=True)
class MeasureOutcome:
    id: str
    measure: str
    baseline: str
    now: str
    direction_asked: str
    verdict: str  # one of _VALID_MEASURE_VERDICTS


@dataclass(frozen=True)
class OutcomesInput:
    short_name: str
    released_date: str
    commit: str
    reported_date: str
    measures: tuple[MeasureOutcome, ...]
    measures_caveat: str
    process_findings: str
    data_caveat: str
    # intake.brief fields
    intake_prompt: str
    intake_ask: str
    intake_who: str
    prior_iteration: str
    constraints: str
    conclusion: str  # one of _VALID_CONCLUSIONS
    conclusion_detail: str


def _render_ledger_section(trail_path: Path, *, generated_at: str) -> str:
    """The genuine article, not a proxy: `delivery/ledger.py` computed from `trail_path`
    itself. Its own leading `# Process ledger` title is dropped since this artifact's own
    `## Process ledger` heading already carries that role."""
    report = ledger_mod.build_report(trail_path, generated_at=generated_at)
    body = ledger_mod.render_markdown(report)
    lines = body.splitlines()
    if lines[:1] == ["# Process ledger"]:
        lines = lines[1:]
        if lines[:1] == [""]:
            lines = lines[1:]
    return "\n".join(lines)


def render_outcome_report(doc: OutcomesInput, trail_path: Path, *, generated_at: str) -> str:
    measures_rows = "\n".join(
        markdown.render_row((m.id, m.measure, m.baseline, m.now, m.direction_asked, m.verdict))
        for m in doc.measures
    )
    ledger_section = _render_ledger_section(trail_path, generated_at=generated_at)
    return f"""---
artifact: outcome-report
stage: outcomes
role: product-analyst
gate: outcome-reported
---

# Outcome report: {doc.short_name}

- **Released:** {doc.released_date} · **Commit:** {doc.commit} · **Reported:** {doc.reported_date}

## Measures

| id | Measure | Baseline | Now | Direction asked | Verdict |
|---|---|---|---|---|---|
{measures_rows}

## What the measures do not show

{doc.measures_caveat}

## Process ledger

{ledger_section}

## What the process showed

{doc.process_findings}

## Caveat on this data

{doc.data_caveat}

## Next intake

See {INTAKE_BRIEF_REL}: conclusion **{doc.conclusion}**.
"""


def render_intake_brief(doc: OutcomesInput) -> str:
    return f"""---
artifact: intake.brief
stage: outcomes
role: product-analyst
gate: outcome-reported
---

# Intake: {doc.short_name}

## What prompted this

{doc.intake_prompt}

## What is being asked for

{doc.intake_ask}

## Who is asking, and who is affected

{doc.intake_who}

## Prior iteration

{doc.prior_iteration}

## Constraints known at intake

{doc.constraints}

## Conclusion requested

{doc.conclusion} — {doc.conclusion_detail}
"""


def produce_artifacts(
    project_root: Path, trail_path: Path, doc: OutcomesInput, *, generated_at: str
) -> tuple[ArtifactSpec, ...]:
    """Also requires `project_root/SUCCESS_MEASURES_REL` to already exist (read only by
    `evaluate_gate`) — the stage's declared input, per the module docstring."""
    if not (project_root / SUCCESS_MEASURES_REL).exists():
        raise FileNotFoundError(
            f"outcomes: {SUCCESS_MEASURES_REL} does not exist — the requirements stage's "
            "success-measures output is this stage's declared input (lifecycle/stages.yaml)"
        )
    specs = []
    for rel, kind, body in (
        (OUTCOME_REPORT_REL, "outcome-report", render_outcome_report(doc, trail_path, generated_at=generated_at)),
        (INTAKE_BRIEF_REL, "intake.brief", render_intake_brief(doc)),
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
    success_measures_body = (project_root / SUCCESS_MEASURES_REL).read_text(encoding="utf-8")
    outcome_report_body = (project_root / OUTCOME_REPORT_REL).read_text(encoding="utf-8")
    intake_body = (project_root / INTAKE_BRIEF_REL).read_text(encoding="utf-8")

    verdicts: dict[str, CriterionVerdict] = {}

    # --- every-measure-reported --------------------------------------------------------------
    declared_measures = [row.get("id", "") for row in markdown.table(markdown.section(success_measures_body, "Measures"))]
    reported = {row.get("id", ""): row for row in markdown.table(markdown.section(outcome_report_body, "Measures"))}
    if not declared_measures:
        verdicts["every-measure-reported"] = _fail(
            "every-measure-reported", "success-measures.md declares no measures — nothing to report against"
        )
    else:
        missing = [m for m in declared_measures if m not in reported]
        bad_verdict = [
            m
            for m in declared_measures
            if m in reported and reported[m].get("verdict", "").strip().lower() not in _VALID_MEASURE_VERDICTS
        ]
        if missing or bad_verdict:
            parts = []
            if missing:
                parts.append(f"missing from the outcome report: {missing}")
            if bad_verdict:
                parts.append(f"no recognised verdict: {bad_verdict}")
            verdicts["every-measure-reported"] = _fail("every-measure-reported", "; ".join(parts))
        else:
            verdicts["every-measure-reported"] = _pass(
                "every-measure-reported", evidence=(f"{OUTCOME_REPORT_REL}#measures",)
            )

    # --- ledger-attached ---------------------------------------------------------------------
    ledger_section = markdown.section(outcome_report_body, "Process ledger")
    if "Generated at:" in ledger_section and "Trail:" in ledger_section and "Events measured:" in ledger_section:
        verdicts["ledger-attached"] = _pass("ledger-attached", evidence=(f"{OUTCOME_REPORT_REL}#process-ledger",))
    else:
        verdicts["ledger-attached"] = _fail(
            "ledger-attached", "Process ledger section carries no generated-ledger markers — looks hand-written or absent"
        )

    # --- next-intake-produced ------------------------------------------------------------------
    conclusion_section = markdown.section(intake_body, "Conclusion requested")
    match = re.match(r"\s*(\w+)\s*(?:—|-)\s*(.*)", conclusion_section, re.S)
    if not conclusion_section:
        verdicts["next-intake-produced"] = _fail("next-intake-produced", "intake brief has no conclusion recorded")
    elif not match or match.group(1).strip().lower() not in _VALID_CONCLUSIONS:
        verdicts["next-intake-produced"] = _fail(
            "next-intake-produced",
            f"conclusion is not one of {_VALID_CONCLUSIONS}: {conclusion_section!r}",
        )
    elif not match.group(2).strip():
        verdicts["next-intake-produced"] = _fail(
            "next-intake-produced", f"conclusion {match.group(1)!r} has no reason given"
        )
    else:
        verdicts["next-intake-produced"] = _pass("next-intake-produced", evidence=(f"{INTAKE_BRIEF_REL}#conclusion-requested",))

    return [verdicts[c["id"]] for c in gate["criteria"]]


def run(
    *,
    port: OrchestrationPort,
    trail_path: Path,
    work_item: str,
    project_root: Path,
    stage: dict[str, Any],
    gate: dict[str, Any],
    doc: OutcomesInput,
    generated_at: str,
    gate_results_dir: Path | None = None,
    actor: dict[str, Any] | None = None,
) -> StageOutcome:
    """`doc.commit` (PRO-49, board rejection of PR #22's first round) is forwarded to
    `stage_runner.run_stage` the same way every other runner forwards its candidate commit
    (`docs/adr/0008-candidate-commit-identity.md`), even though no gate criterion here checks
    it — `outcomes` runs after `release`, so it is not one of `PRIOR_BLOCKING_STAGE_GATES`
    `prior-gates-passed-on-commit` scans. Without this, this stage's `gate.evaluated`/
    `stage.exited` events would always carry no commit at all, which `delivery/run.py`'s
    completed-stage reuse check (PRO-49) would then read as "not provably the same candidate"
    on every single run, re-running `outcomes` even when nothing changed."""
    return stage_runner.run_stage(
        port=port,
        trail_path=trail_path,
        work_item=work_item,
        stage_id="outcomes",
        gate=gate,
        human_decision=stage.get("human_decision"),
        produce_artifacts=lambda: produce_artifacts(project_root, trail_path, doc, generated_at=generated_at),
        evaluate_gate=lambda _artifacts: evaluate_gate(gate, project_root),
        gate_results_dir=gate_results_dir,
        actor=actor,
        commit=doc.commit,
    )
