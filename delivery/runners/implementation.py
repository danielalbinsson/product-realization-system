"""The `implementation` stage runner (PRO-27): `produce_artifacts` + `evaluate_gate` for
`delivery.stage_runner.run_stage`, against `gates/change-scope.yaml` — the lifecycle's only
fully `automated` gate (gates/change-scope.yaml), so unlike `discovery` and `architecture`
nothing here stands in for a judgement call; both criteria are genuinely decidable from the
diff and the plan, which is what this module actually computes.

Depends on the **architecture** stage's `plan` artifact already being on disk at
`project_root/.delivery/artifacts/plan.md` — this stage's declared `inputs` (`lifecycle/
stages.yaml`). A project running this stage on its own, without architecture, gets a clear
`FileNotFoundError` rather than a gate that silently has nothing to check the diff against.

`run`'s `commit` parameter (S2 continued, PRO-38) is the candidate commit this work item's whole
lifecycle run is for — the caller's assertion, carried unchanged across all seven stages
(`docs/adr/0008-candidate-commit-identity.md`), not derived from `doc.changed_paths` or anything
else this module reads. `implementation` is the stage where that commit first has real code
behind it, but it still does not inspect a repository to learn its own SHA — the orchestrator
driving the lifecycle names it, the same way `release`'s `doc.commit` always has been a caller
assertion rather than something a stage looks up.
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from delivery import evidence as evidence_mod
from delivery import stage_runner
from delivery.orchestration.port import OrchestrationPort
from delivery.runners import markdown
from delivery.runners.architecture import PLAN_REL
from delivery.stage_runner import ArtifactSpec, CriterionVerdict, StageOutcome

PULL_REQUEST_REL = Path(".delivery/artifacts/pull-request.md")

REQUIRED_SECTIONS = (
    "What this change does",
    "Plan reference",
    "Paths touched, against the plan",
    "How this was verified",
    "What a reviewer should look at first",
    "Not in this change",
)

DEFAULT_MAX_PATHS_OUTSIDE_PLAN = 0


@dataclass(frozen=True)
class ImplementationInput:
    title: str
    plan_change_number: int
    what_it_does: str
    satisfies: tuple[str, ...]
    adr_ref: str
    changed_paths: tuple[str, ...]
    verified_with: str
    reviewer_focus: str
    not_in_change: str
    # One `Plan change: #n` line per entry. A single-element default is the honest case
    # (`policies/guardrails.yaml`: one pull request per planned change); a caller passing more
    # than one is exactly the `conventions-satisfied` violation this stage's gate exists to
    # catch, used by this package's negative tests rather than by a real run.
    plan_change_refs: tuple[int, ...] = field(default_factory=tuple)

    def refs(self) -> tuple[int, ...]:
        return self.plan_change_refs or (self.plan_change_number,)


def _plan_change_row(project_root: Path, n: int) -> dict[str, str]:
    plan = (project_root / PLAN_REL).read_text(encoding="utf-8")
    for row in markdown.table(markdown.section(plan, "Changes")):
        if row.get("#") == str(n):
            return row
    raise ValueError(f"implementation: plan change #{n} not found in {PLAN_REL}")


def _declared_paths(row: dict[str, str]) -> tuple[str, ...]:
    raw = row.get("paths it may touch", "")
    return tuple(p.strip() for p in raw.split(";") if p.strip())


def _outside_plan(changed_paths: tuple[str, ...], declared: tuple[str, ...]) -> list[str]:
    return [p for p in changed_paths if not any(fnmatch.fnmatch(p, pat) for pat in declared)]


def render_pull_request(doc: ImplementationInput, declared: tuple[str, ...], outside: list[str]) -> str:
    paths_rows = "\n".join(
        markdown.render_row(
            (p, "No" if p in outside else "Yes", "outside the plan" if p in outside else "—")
        )
        for p in doc.changed_paths
    )
    plan_refs = "\n".join(f"- Plan change: #{n}" for n in doc.refs())
    return f"""---
artifact: pull-request
stage: implementation
role: implementer
gate: change-scope
---

# {doc.title}

## What this change does

{doc.what_it_does}

## Plan reference

{plan_refs}
- Satisfies: {', '.join(doc.satisfies)}
- ADR: {doc.adr_ref}

## Paths touched, against the plan

| Path | In plan? | Why, if not |
|---|---|---|
{paths_rows}

## How this was verified

{doc.verified_with}

## What a reviewer should look at first

{doc.reviewer_focus}

## Not in this change

{doc.not_in_change}
"""


def produce_artifacts(project_root: Path, doc: ImplementationInput) -> tuple[ArtifactSpec, ...]:
    row = _plan_change_row(project_root, doc.plan_change_number)
    declared = _declared_paths(row)
    outside = _outside_plan(doc.changed_paths, declared)
    body = render_pull_request(doc, declared, outside)
    path = project_root / PULL_REQUEST_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return (ArtifactSpec(kind="pull-request", path=str(PULL_REQUEST_REL), digest=evidence_mod.digest_of_file(path)),)


def _fail(cid: str, note: str) -> CriterionVerdict:
    return CriterionVerdict(id=cid, verdict="fail", note=note)


def _pass(cid: str, evidence: tuple[str, ...] = ()) -> CriterionVerdict:
    return CriterionVerdict(id=cid, verdict="pass", evidence=evidence)


def evaluate_gate(gate: dict[str, Any], project_root: Path) -> list[CriterionVerdict]:
    """Both criteria recomputed from the files on disk — the PR body's own "Paths touched"
    table is not trusted on its own word; `fnmatch` against the plan is re-run here against
    the same inputs `produce_artifacts` used, same discipline as `stage_runner`'s own
    `_last_gate_outcome` reading the trail back rather than trusting a caller's claim."""
    body = (project_root / PULL_REQUEST_REL).read_text(encoding="utf-8")
    paths_table = markdown.table(markdown.section(body, "Paths touched, against the plan"))
    changed_paths = tuple(row["path"] for row in paths_table)

    plan_change_ns = [
        int(line.split("#", 1)[1].strip())
        for line in markdown.section(body, "Plan reference").splitlines()
        if line.strip().lower().startswith("- plan change:")
    ]

    max_outside = int((gate.get("thresholds") or {}).get("max_paths_outside_plan", DEFAULT_MAX_PATHS_OUTSIDE_PLAN))

    verdicts: dict[str, CriterionVerdict] = {}

    if not plan_change_ns:
        verdicts["paths-within-plan"] = _fail(
            "paths-within-plan", "pull request names no plan change to check paths against"
        )
    else:
        try:
            declared: set[str] = set()
            for n in plan_change_ns:
                declared.update(_declared_paths(_plan_change_row(project_root, n)))
        except ValueError as exc:
            # The input this criterion needs — a plan change the diff can be checked
            # against — does not exist. That is the system unable to tell, not the work
            # being unready (gate-evaluation skill: "blocked" vs. "fail" are different
            # findings), so it is recorded as blocked rather than guessed at as a fail.
            verdicts["paths-within-plan"] = CriterionVerdict(id="paths-within-plan", verdict="blocked", note=str(exc))
        else:
            outside = _outside_plan(changed_paths, tuple(declared))
            verdicts["paths-within-plan"] = (
                _fail(
                    "paths-within-plan",
                    f"{len(outside)} changed path(s) outside the plan (max {max_outside}): {outside}",
                )
                if len(outside) > max_outside
                else _pass("paths-within-plan", evidence=(f"{PULL_REQUEST_REL}#paths-touched-against-the-plan",))
            )

    missing_sections = [s for s in REQUIRED_SECTIONS if not markdown.section(body, s)]
    if missing_sections:
        verdicts["conventions-satisfied"] = _fail(
            "conventions-satisfied", f"missing or empty section(s): {missing_sections}"
        )
    elif len(plan_change_ns) != 1:
        verdicts["conventions-satisfied"] = _fail(
            "conventions-satisfied",
            f"bundles {len(plan_change_ns)} planned changes ({plan_change_ns}) — one pull request per change",
        )
    else:
        verdicts["conventions-satisfied"] = _pass("conventions-satisfied", evidence=(str(PULL_REQUEST_REL),))

    return [verdicts[c["id"]] for c in gate["criteria"]]


def run(
    *,
    port: OrchestrationPort,
    trail_path: Path,
    work_item: str,
    project_root: Path,
    stage: dict[str, Any],
    gate: dict[str, Any],
    doc: ImplementationInput,
    commit: str,
    gate_results_dir: Path | None = None,
    actor: dict[str, Any] | None = None,
) -> StageOutcome:
    """`commit` is the module docstring's candidate commit — required, not defaulted."""
    return stage_runner.run_stage(
        port=port,
        trail_path=trail_path,
        work_item=work_item,
        stage_id="implementation",
        gate=gate,
        human_decision=stage.get("human_decision"),
        produce_artifacts=lambda: produce_artifacts(project_root, doc),
        evaluate_gate=lambda _artifacts: evaluate_gate(gate, project_root),
        gate_results_dir=gate_results_dir,
        actor=actor,
        commit=commit,
    )
