"""The `architecture` stage runner (PRO-27): `produce_artifacts` + `evaluate_gate` for
`delivery.stage_runner.run_stage`, against `gates/decision-record.yaml`.

See the package docstring for what `evaluate_gate` here is and is not: a structural proxy for
the gate's `agent_judgement` criteria, reading the artifacts back from disk.

`run`'s `commit` parameter (S2 continued, PRO-38) is the candidate commit this work item's whole
lifecycle run is for, asserted by the caller and threaded unchanged into every stage — see
`docs/adr/0008-candidate-commit-identity.md`. `architecture` runs before implementation exists,
so it has nothing of its own to derive a commit from; it stamps the caller's assertion anyway so
`release`'s `prior-gates-passed-on-commit` has this stage's `gate.evaluated` event to check.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from delivery import evidence as evidence_mod
from delivery import stage_runner
from delivery.orchestration.port import OrchestrationPort
from delivery.runners import markdown
from delivery.stage_runner import ArtifactSpec, CriterionVerdict, StageOutcome

ADR_REL = Path(".delivery/artifacts/adr.md")
PLAN_REL = Path(".delivery/artifacts/plan.md")

_MIN_REJECTION_REASON_CHARS = 5


@dataclass(frozen=True)
class Alternative:
    name: str
    attractive: str
    rejected_because: str


@dataclass(frozen=True)
class PlanChange:
    n: int
    change: str
    paths: tuple[str, ...]
    satisfies: str
    depends_on: str = "—"


@dataclass(frozen=True)
class Risk:
    risk: str
    first_visible_as: str
    response: str


@dataclass(frozen=True)
class ArchitectureInput:
    short_name: str
    adr_number: str
    decision_title: str
    date: str
    decides: str
    context: str
    decision: str
    consequences: str
    alternatives: tuple[Alternative, ...]
    approach: str
    changes: tuple[PlanChange, ...]
    sequence: str
    risks: tuple[Risk, ...]
    rollback: str
    status: str = "accepted"
    out_of_plan: str = "Nothing deliberately excluded."


def render_adr(doc: ArchitectureInput) -> str:
    if doc.alternatives:
        alternatives_body = "\n".join(
            f"- **{a.name}** — attractive because {a.attractive}. "
            f"Rejected because {a.rejected_because}"
            for a in doc.alternatives
        )
    else:
        alternatives_body = "Only one approach was considered; no alternative was evaluated."
    return f"""---
artifact: adr
stage: architecture
role: architect
gate: decision-record
---

# ADR-{doc.adr_number} — {doc.decision_title}

- **Status:** {doc.status}
- **Date:** {doc.date}
- **Decides:** {doc.decides}

## Context

{doc.context}

## Decision

{doc.decision}

## Consequences

{doc.consequences}

## Alternatives rejected

{alternatives_body}
"""


def render_plan(doc: ArchitectureInput) -> str:
    changes_rows = "\n".join(
        markdown.render_row((str(c.n), c.change, "; ".join(c.paths), c.satisfies, c.depends_on))
        for c in doc.changes
    )
    risks_rows = "\n".join(
        markdown.render_row((r.risk, r.first_visible_as, r.response)) for r in doc.risks
    )
    return f"""---
artifact: plan
stage: architecture
role: architect
gate: decision-record
---

# Plan: {doc.short_name}

## Approach

{doc.approach}

## Changes

| # | Change | Paths it may touch | Satisfies | Depends on |
|---|---|---|---|---|
{changes_rows}

## Sequence

{doc.sequence}

## Risks

| Risk | First visible as | Response |
|---|---|---|
{risks_rows}

## Rollback

{doc.rollback}

## Out of plan

{doc.out_of_plan}
"""


def produce_artifacts(project_root: Path, doc: ArchitectureInput) -> tuple[ArtifactSpec, ...]:
    specs = []
    for rel, kind, body in (
        (ADR_REL, "adr", render_adr(doc)),
        (PLAN_REL, "plan", render_plan(doc)),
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
    adr = (project_root / ADR_REL).read_text(encoding="utf-8")
    plan = (project_root / PLAN_REL).read_text(encoding="utf-8")

    context = markdown.section(adr, "Context")
    decision = markdown.section(adr, "Decision")
    alternatives = markdown.section(adr, "Alternatives rejected")
    changes = markdown.table(markdown.section(plan, "Changes"))

    verdicts: dict[str, CriterionVerdict] = {}

    missing = [name for name, body in (("Context", context), ("Decision", decision)) if not body]
    verdicts["adr-exists"] = (
        _fail("adr-exists", f"ADR has no {' or '.join(missing)} — the approach is undescribed")
        if missing
        else _pass("adr-exists", evidence=(f"{ADR_REL}#decision",))
    )

    bullets = [line for line in alternatives.splitlines() if line.strip().startswith("- ")]
    bad_bullets = [b for b in bullets if "rejected because" not in b.lower()]
    reasons_too_short = [
        b
        for b in bullets
        if "rejected because" in b.lower()
        and len(b.lower().split("rejected because", 1)[1].strip(" .")) < _MIN_REJECTION_REASON_CHARS
    ]
    if not bullets and "only one approach was considered" not in alternatives.lower():
        verdicts["alternatives-rejected-with-reason"] = _fail(
            "alternatives-rejected-with-reason", "no alternatives listed, and none declared as the only option"
        )
    elif bad_bullets or reasons_too_short:
        verdicts["alternatives-rejected-with-reason"] = _fail(
            "alternatives-rejected-with-reason",
            f"alternative(s) with no stated rejection reason: {bad_bullets + reasons_too_short}",
        )
    else:
        verdicts["alternatives-rejected-with-reason"] = _pass(
            "alternatives-rejected-with-reason", evidence=(f"{ADR_REL}#alternatives-rejected",)
        )

    if not changes:
        verdicts["plan-decomposes-to-reviewable-changes"] = _fail(
            "plan-decomposes-to-reviewable-changes", "plan declares no changes"
        )
    else:
        unscoped = [row.get("#", "?") for row in changes if not row.get("paths it may touch", "").strip()]
        verdicts["plan-decomposes-to-reviewable-changes"] = (
            _fail(
                "plan-decomposes-to-reviewable-changes",
                f"change(s) {unscoped} declare no paths — the implementation gate cannot check them",
            )
            if unscoped
            else _pass("plan-decomposes-to-reviewable-changes", evidence=(f"{PLAN_REL}#changes",))
        )

    return [verdicts[c["id"]] for c in gate["criteria"]]


def run(
    *,
    port: OrchestrationPort,
    trail_path: Path,
    work_item: str,
    project_root: Path,
    stage: dict[str, Any],
    gate: dict[str, Any],
    doc: ArchitectureInput,
    commit: str,
    gate_results_dir: Path | None = None,
    actor: dict[str, Any] | None = None,
) -> StageOutcome:
    """`commit` is the module docstring's candidate commit — required, not defaulted."""
    return stage_runner.run_stage(
        port=port,
        trail_path=trail_path,
        work_item=work_item,
        stage_id="architecture",
        gate=gate,
        human_decision=stage.get("human_decision"),
        produce_artifacts=lambda: produce_artifacts(project_root, doc),
        evaluate_gate=lambda _artifacts: evaluate_gate(gate, project_root),
        gate_results_dir=gate_results_dir,
        actor=actor,
        commit=commit,
    )
