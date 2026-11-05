"""The `discovery` stage runner (PRO-27): `produce_artifacts` + `evaluate_gate` for
`delivery.stage_runner.run_stage`, against `gates/evidence-sufficiency.yaml`.

See the package docstring for what `evaluate_gate` here is and is not: a structural proxy for
the gate's `agent_judgement` criteria, reading the artifacts back from disk rather than from
the `DiscoveryInput` that produced them.

`run`'s `commit` parameter (S2 continued, PRO-38) is the candidate commit this work item's whole
lifecycle run is for, asserted by the caller and threaded unchanged into every stage — see
`docs/adr/0008-candidate-commit-identity.md`. `discovery` runs before any code exists, so it has
nothing of its own to derive a commit from; it stamps the caller's assertion anyway, the same way
`release`'s `request_key` has always been the caller's assertion rather than something a stage
derives, so that `release`'s `prior-gates-passed-on-commit` has something to check this stage's
`gate.evaluated` event against.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from delivery import evidence as evidence_mod
from delivery import stage_runner
from delivery.orchestration.port import OrchestrationPort
from delivery.runners import markdown
from delivery.stage_runner import ArtifactSpec, CriterionVerdict, StageOutcome

PROBLEM_BRIEF_REL = Path(".delivery/artifacts/problem-brief.md")
EVIDENCE_LOG_REL = Path(".delivery/artifacts/evidence-log.md")

# Phrases that mark a condition as a solution wearing one — the failure
# `evidence-sufficiency/problem-is-a-condition` exists to catch (gates/evidence-sufficiency.yaml).
SOLUTION_PHRASES = (
    "we need",
    "we should build",
    "build a",
    "build an",
    "implement a",
    "implement an",
    "add a",
    "add an",
    "a search bar",
    "a dashboard",
    "a new feature",
    "an app",
    "a platform",
    "a button",
)


@dataclass(frozen=True)
class Claim:
    text: str
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class EvidenceSource:
    id: str
    shows: str
    source: str
    date: str
    strength: str
    reachable_by: str


@dataclass(frozen=True)
class Assumption:
    text: str
    falsifier: str
    cost_to_check: str


@dataclass(frozen=True)
class DiscoveryInput:
    short_name: str
    condition: str
    who_and_how_much: str
    claims: tuple[Claim, ...]
    sources: tuple[EvidenceSource, ...]
    assumptions: tuple[Assumption, ...]
    already_true: str
    why_now: str
    recommendation: str
    gaps: str = "None identified."
    contradictions: str = "None found."


def render_problem_brief(doc: DiscoveryInput) -> str:
    claims_rows = "\n".join(
        markdown.render_row((f"C{n}", c.text, ", ".join(c.evidence_ids)))
        for n, c in enumerate(doc.claims, 1)
    )
    assumptions_rows = "\n".join(
        markdown.render_row((f"A{n}", a.text, a.falsifier, a.cost_to_check))
        for n, a in enumerate(doc.assumptions, 1)
    )
    return f"""---
artifact: problem-brief
stage: discovery
role: discovery-analyst
gate: evidence-sufficiency
---

# Problem brief: {doc.short_name}

## The condition

{doc.condition}

## Who this affects, and how much

{doc.who_and_how_much}

## Claims

| # | Claim | Evidence |
|---|---|---|
{claims_rows}

## Assumptions

| # | Assumption | What would falsify it | Cost to check |
|---|---|---|---|
{assumptions_rows}

## What is already true

{doc.already_true}

## Why now

{doc.why_now}

## Recommendation

{doc.recommendation}
"""


def render_evidence_log(doc: DiscoveryInput) -> str:
    source_rows = "\n".join(
        markdown.render_row((s.id, s.shows, s.source, s.date, s.strength, s.reachable_by))
        for s in doc.sources
    )
    return f"""---
artifact: evidence-log
stage: discovery
role: discovery-analyst
gate: evidence-sufficiency
---

# Evidence log: {doc.short_name}

## Sources

| id | What it shows | Source | Date | Strength | Reachable by |
|---|---|---|---|---|---|
{source_rows}

## Gaps

{doc.gaps}

## Contradictions

{doc.contradictions}
"""


def produce_artifacts(project_root: Path, doc: DiscoveryInput) -> tuple[ArtifactSpec, ...]:
    """Write `problem-brief.md` and `evidence-log.md` under `project_root/.delivery/artifacts`,
    and return their `ArtifactSpec`s (digest included, per the merged requirements runner's
    shape)."""
    specs = []
    for rel, kind, body in (
        (PROBLEM_BRIEF_REL, "problem-brief", render_problem_brief(doc)),
        (EVIDENCE_LOG_REL, "evidence-log", render_evidence_log(doc)),
    ):
        path = project_root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        specs.append(ArtifactSpec(kind=kind, path=str(rel), digest=evidence_mod.digest_of_file(path)))
    return tuple(specs)


def _fail(cid: str, note: str) -> CriterionVerdict:
    return CriterionVerdict(id=cid, verdict="fail", note=note)


def _pass(cid: str, evidence: Sequence[str] = ()) -> CriterionVerdict:
    return CriterionVerdict(id=cid, verdict="pass", evidence=tuple(evidence))


def evaluate_gate(gate: dict[str, Any], project_root: Path) -> list[CriterionVerdict]:
    """One verdict per criterion in `gate["criteria"]`, read back from the artifacts on disk."""
    brief = (project_root / PROBLEM_BRIEF_REL).read_text(encoding="utf-8")
    log = (project_root / EVIDENCE_LOG_REL).read_text(encoding="utf-8")

    condition = markdown.section(brief, "The condition").lower()
    claims = markdown.table(markdown.section(brief, "Claims"))
    assumptions = markdown.table(markdown.section(brief, "Assumptions"))
    sources = markdown.table(markdown.section(log, "Sources"))
    known_ids = {row.get("id", "") for row in sources}

    verdicts: dict[str, CriterionVerdict] = {}

    hit = next((p for p in SOLUTION_PHRASES if p in condition), None)
    verdicts["problem-is-a-condition"] = (
        _fail(
            "problem-is-a-condition",
            f"'The condition' names a thing to build, not an observed condition (matched {hit!r})",
        )
        if hit
        else _pass("problem-is-a-condition", evidence=[f"{PROBLEM_BRIEF_REL}#the-condition"])
    )

    if not claims:
        verdicts["evidence-per-claim"] = _fail("evidence-per-claim", "no claims recorded in the problem brief")
    else:
        bad: list[str] = []
        for row in claims:
            cid = row.get("#", "?")
            ids = [e.strip() for e in row.get("evidence", "").split(",") if e.strip()]
            if not ids:
                bad.append(f"{cid} cites no evidence")
                continue
            unknown = [e for e in ids if e not in known_ids]
            if unknown:
                bad.append(f"{cid} cites {unknown} — not in the evidence log")
        verdicts["evidence-per-claim"] = (
            _fail("evidence-per-claim", "; ".join(bad))
            if bad
            else _pass("evidence-per-claim", evidence=[f"{EVIDENCE_LOG_REL}#sources"])
        )

    if not assumptions:
        verdicts["assumptions-declared"] = _fail(
            "assumptions-declared", "no assumptions declared — a brief with none has usually hidden them"
        )
    else:
        unfalsifiable = [row.get("#", "?") for row in assumptions if not row.get("what would falsify it")]
        verdicts["assumptions-declared"] = (
            _fail("assumptions-declared", f"assumption(s) {unfalsifiable} have no falsifier")
            if unfalsifiable
            else _pass("assumptions-declared", evidence=[f"{PROBLEM_BRIEF_REL}#assumptions"])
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
    doc: DiscoveryInput,
    commit: str,
    gate_results_dir: Path | None = None,
    actor: dict[str, Any] | None = None,
) -> StageOutcome:
    """Run the `discovery` stage against `project_root`. `stage` is `lifecycle/stages.yaml`'s
    `discovery` entry; `gate` is its **effective** gate (`delivery.stages.effective_gate`,
    criteria inlined) — same contract `stage_runner.run_stage` takes directly.

    `commit` is the module docstring's candidate commit — required, not defaulted, so a caller
    cannot silently skip provenance for this stage the way an optional parameter would invite."""
    return stage_runner.run_stage(
        port=port,
        trail_path=trail_path,
        work_item=work_item,
        stage_id="discovery",
        gate=gate,
        human_decision=stage.get("human_decision"),
        produce_artifacts=lambda: produce_artifacts(project_root, doc),
        evaluate_gate=lambda _artifacts: evaluate_gate(gate, project_root),
        gate_results_dir=gate_results_dir,
        actor=actor,
        commit=commit,
    )
