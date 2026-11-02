"""The `verification` stage runner (PRO-14, S1b): `produce_artifacts` + `evaluate_gate` for
`delivery.stage_runner.run_stage`, against `gates/verification.yaml`.

See the package docstring for what `evaluate_gate` here is and is not: a structural proxy for
the gate's `agent_judgement` criteria, reading the artifacts back from disk. `verification.yaml`
is `kind: automated+checklist` — one of its three criteria, `ci-green-on-head`, is declared
`method: automated` rather than `agent_judgement`, but it gets the same proxy treatment here as
the other two: the genuinely automated version reads workflow runs filtered by head SHA from
the forge, which is adapter territory (`tools/check_containment.py` forbids this module from
reaching it directly), not something `delivery/runners` can do on its own. This module reads
back whatever `produce_artifacts` wrote to `test-report.md`'s own "CI on the head commit"
section instead.

That is itself a finding, not a design choice made quietly: `gates/verification.yaml` declares
`ci-green-on-head` as `reads: [artifact: pull-request]`, but `templates/pull-request.md` carries
no machine-readable head-SHA field for this module to read the criterion's subject from. The
commit this module actually checks against comes from `test-report.md`'s own `**Commit:**`
line — where the template's own authoring comment already expects the finding to be recorded —
not from the pull request. Reported back on PRO-14 as a contract gap between the gate file and
the templates it names, for a human to decide whether to add the field or reread `reads`. Still
unresolved as of this fix; still out of scope for it.

That gap is not the same defect as the one this fix closes. Independent review of PR #19 showed
`evaluate_gate` never compared the CI section's recorded `sha` against anything — a workflow run
for a wholly different, or entirely fabricated, commit still satisfied `ci-green-on-head` as long
as it was recorded `concluded success`. `evaluate_gate` now fails the criterion when that `sha`
does not match the report's own `**Commit:**` line. That is a same-document consistency check,
not a reach into the forge — it stops a caller's CI claim from being self-contradictory, it does
not (and architecturally cannot, from here) prove the claim is true. The forge-reaching version,
and the pull-request head-SHA field above, remain the same open finding they were before.

Depends on the **requirements** stage's `requirements` artifact already being on disk at
`project_root/.delivery/artifacts/requirements.md` (this stage's declared `inputs`,
`lifecycle/stages.yaml`) — `acceptance-conditions-covered` has nothing to count coverage
against otherwise. No runner produces that artifact yet (`requirements` carries a required
human decision and is out of scope for this slice, same as `release`); callers seed it by hand
until one exists, the same shape `tools/test_implementation_runner.py` uses for `plan.md`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from delivery import evidence as evidence_mod
from delivery import stage_runner
from delivery.orchestration.port import OrchestrationPort
from delivery.runners import markdown
from delivery.stage_runner import ArtifactSpec, CriterionVerdict, StageOutcome

REQUIREMENTS_REL = Path(".delivery/artifacts/requirements.md")
TEST_REPORT_REL = Path(".delivery/artifacts/test-report.md")
SECURITY_REVIEW_REL = Path(".delivery/artifacts/security-review.md")

DEFAULT_ACCEPTANCE_CONDITION_COVERAGE = 1.0

# Verbatim from `templates/security-review.md` — the checklist items are declared there, not
# invented here, so a runner and a human filling the template in by hand produce the same ids.
SECURITY_ITEMS: tuple[tuple[str, str], ...] = (
    ("S1", "**Input handling** — data crossing a trust boundary is validated before use."),
    ("S2", "**Output handling** — data rendered or interpolated is encoded for its destination."),
    ("S3", "**Authentication** — the change does not create a path that skips it."),
    ("S4", "**Authorisation** — every new operation checks that this actor may perform it, on this object."),
    ("S5", "**Secrets** — no credential, token or key appears in code, config, logs, fixtures, test data or this document."),
    ("S6", "**Dependencies** — new or upgraded dependencies are named, with their source and why."),
    ("S7", "**Data at rest and in transit** — what is stored and sent, and whether anything newly sensitive is."),
    ("S8", "**Logging** — new log lines carry no personal or secret data; failures are still diagnosable."),
    ("S9", "**Error handling** — failures do not leak internal detail to an untrusted caller, and do not fail open."),
    ("S10", "**Denial of service** — unbounded work, unbounded input, or an unbounded retry introduced by this change."),
    ("S11", "**Permissions and blast radius** — the change does not widen what the running system can reach."),
    ("S12", "**Reversibility** — if this turns out to be wrong, it can be withdrawn without a data loss."),
)

_VALID_SECURITY_VERDICTS = ("pass", "fail", "not-applicable")


@dataclass(frozen=True)
class AcceptanceCoverageRow:
    ac: str
    requirement: str
    test: str
    asserts_it: str  # "Yes" | "No"
    result: str


@dataclass(frozen=True)
class Defect:
    id: str
    what: str
    severity: str
    status: str


@dataclass(frozen=True)
class SecurityVerdict:
    id: str  # one of SECURITY_ITEMS' ids
    verdict: str  # pass | fail | not-applicable
    note: str = ""


@dataclass(frozen=True)
class SecurityFinding:
    id: str
    finding: str
    severity: str
    status: str
    accepted_by: str = "—"


@dataclass(frozen=True)
class VerificationInput:
    change: str
    commit: str
    pull_request_id: str
    test_plan: str
    workflow_run_id: str
    ci_concluded: str  # "success" | "failure"
    ci_sha: str
    coverage: tuple[AcceptanceCoverageRow, ...]
    uncovered_notes: str
    defects: tuple[Defect, ...]
    not_established: str
    reviewer: str
    security_verdicts: tuple[SecurityVerdict, ...]
    findings: tuple[SecurityFinding, ...] = ()
    not_reviewed: str = "Nothing deliberately excluded."


def render_test_report(doc: VerificationInput) -> str:
    coverage_rows = "\n".join(
        markdown.render_row((r.ac, r.requirement, r.test, r.asserts_it, r.result)) for r in doc.coverage
    )
    asserted = sum(1 for r in doc.coverage if r.asserts_it.strip().lower() == "yes")
    defects_rows = "\n".join(markdown.render_row((d.id, d.what, d.severity, d.status)) for d in doc.defects)
    return f"""---
artifact: test-report
stage: verification
role: quality-security-reviewer
gate: verification
---

# Test report: {doc.change}

- **Commit:** {doc.commit}
- **Pull request:** {doc.pull_request_id}

## The plan behind this report

{doc.test_plan}

## CI on the head commit

- Workflow run: {doc.workflow_run_id}, concluded {doc.ci_concluded}, on {doc.ci_sha}
- Matches the head of the pull request: {"yes" if doc.ci_sha == doc.commit else "no"}

## Acceptance condition coverage

| AC | Requirement | Test | Asserts it? | Result |
|---|---|---|---|---|
{coverage_rows}

**Coverage:** {asserted} of {len(doc.coverage)} acceptance conditions — threshold
`acceptance_condition_coverage` is {DEFAULT_ACCEPTANCE_CONDITION_COVERAGE} for this project.

## Uncovered conditions

{doc.uncovered_notes}

## Defects found

| id | What | Severity | Status |
|---|---|---|---|
{defects_rows}

## What this report does not establish

{doc.not_established}
"""


def render_security_review(doc: VerificationInput) -> str:
    verdicts_by_id = {v.id: v for v in doc.security_verdicts}
    checklist_rows = "\n".join(
        markdown.render_row(
            (
                item_id,
                text,
                verdicts_by_id[item_id].verdict if item_id in verdicts_by_id else "",
                verdicts_by_id[item_id].note if item_id in verdicts_by_id else "",
            )
        )
        for item_id, text in SECURITY_ITEMS
    )
    findings_rows = "\n".join(
        markdown.render_row((f.id, f.finding, f.severity, f.status, f.accepted_by)) for f in doc.findings
    )
    return f"""---
artifact: security-review
stage: verification
role: quality-security-reviewer
gate: verification
---

# Security review: {doc.change}

- **Commit:** {doc.commit}
- **Reviewer:** {doc.reviewer}

## Checklist

| # | Item | Verdict | Note |
|---|---|---|---|
{checklist_rows}

## Findings

| id | Finding | Severity | Status | Accepted by, if open |
|---|---|---|---|---|
{findings_rows}

## What was not reviewed

{doc.not_reviewed}
"""


def produce_artifacts(project_root: Path, doc: VerificationInput) -> tuple[ArtifactSpec, ...]:
    """Also requires `project_root/REQUIREMENTS_REL` to already exist — not read here (only
    `evaluate_gate` needs its content), but the stage's declared input nonetheless, per the
    module docstring."""
    if not (project_root / REQUIREMENTS_REL).exists():
        raise FileNotFoundError(
            f"verification: {REQUIREMENTS_REL} does not exist — the requirements stage's "
            "output is this stage's declared input (lifecycle/stages.yaml)"
        )
    specs = []
    for rel, kind, body in (
        (TEST_REPORT_REL, "test-report", render_test_report(doc)),
        (SECURITY_REVIEW_REL, "security-review", render_security_review(doc)),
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


def _table_block(section_text: str) -> str:
    """The first blank-line-delimited paragraph of `section_text` that looks like a table.

    `markdown.table()` requires every non-blank line from the table's first `|` to the end of
    the text it is given to itself start with `|` (the PRO-29 embedded-newline guard) — a
    contract every other caller in this package satisfies by keeping each table in a section
    of its own. `Acceptance condition coverage` does not: the template puts a `**Coverage:**`
    summary line in the same section, after the table. Slicing to just the table's own
    paragraph here (not past the first blank line) keeps `markdown.table()`'s guard intact for
    the table's own content — a row split across lines by an embedded newline still lands
    inside this same paragraph and is still caught — without feeding it prose `table()` was
    never meant to see.
    """
    for block in section_text.split("\n\n"):
        if block.strip().startswith("|"):
            return block
    return ""


def _declared_acceptance_conditions(requirements_body: str) -> list[str]:
    """Every `AC-<n>` token in the Requirements table's `Acceptance condition` column, in the
    order first seen. A requirement row may legitimately cite more than one."""
    table = markdown.table(markdown.section(requirements_body, "Requirements"))
    seen: list[str] = []
    for row in table:
        for ac in re.findall(r"AC-\d+", row.get("acceptance condition", "")):
            if ac not in seen:
                seen.append(ac)
    return seen


def evaluate_gate(gate: dict[str, Any], project_root: Path) -> list[CriterionVerdict]:
    """Each criterion's concrete, decidable half — see the module docstring for what this is
    not (a live check against the forge, or a real reading of free-text judgement)."""
    requirements_body = (project_root / REQUIREMENTS_REL).read_text(encoding="utf-8")
    test_report_body = (project_root / TEST_REPORT_REL).read_text(encoding="utf-8")
    security_body = (project_root / SECURITY_REVIEW_REL).read_text(encoding="utf-8")

    verdicts: dict[str, CriterionVerdict] = {}

    # --- ci-green-on-head -----------------------------------------------------------------
    # A workflow run is only evidence of *this* change if it ran on the commit this report is
    # actually about. The render side already computes that comparison ("Matches the head of
    # the pull request: yes/no") but, until this fix, nothing on the read side checked it —
    # so a workflow run recorded as `concluded success` passed regardless of which commit it
    # was actually for, including a fabricated or unrelated one (PR #19 independent review).
    commit_match = re.search(r"\*\*Commit:\*\*\s*(\S+)", test_report_body)
    ci_section = markdown.section(test_report_body, "CI on the head commit")
    run_match = re.search(r"Workflow run:\s*(\S+),\s*concluded\s*(\w+),\s*on\s*(\S+)", ci_section)
    if not ci_section or not run_match:
        verdicts["ci-green-on-head"] = _fail(
            "ci-green-on-head", "no recorded workflow run for the head commit in the test report"
        )
    else:
        run_id, concluded, sha = run_match.group(1), run_match.group(2), run_match.group(3)
        head_commit = commit_match.group(1) if commit_match else None
        if concluded.lower() != "success":
            verdicts["ci-green-on-head"] = _fail(
                "ci-green-on-head", f"workflow run {run_id} on {sha} concluded {concluded!r}, not success"
            )
        elif not head_commit or sha != head_commit:
            verdicts["ci-green-on-head"] = _fail(
                "ci-green-on-head",
                f"workflow run {run_id} concluded success on {sha}, but the test report's own "
                f"recorded commit is {head_commit!r} — a green run for a different commit is "
                "not CI green on this change's head",
            )
        else:
            verdicts["ci-green-on-head"] = _pass(
                "ci-green-on-head", evidence=(f"{TEST_REPORT_REL}#ci-on-the-head-commit",)
            )

    # --- acceptance-conditions-covered -----------------------------------------------------
    declared_acs = _declared_acceptance_conditions(requirements_body)
    coverage_section = _table_block(markdown.section(test_report_body, "Acceptance condition coverage"))
    coverage_rows = {row.get("ac", ""): row for row in markdown.table(coverage_section)}
    threshold = float((gate.get("thresholds") or {}).get("acceptance_condition_coverage", DEFAULT_ACCEPTANCE_CONDITION_COVERAGE))

    if not declared_acs:
        verdicts["acceptance-conditions-covered"] = _fail(
            "acceptance-conditions-covered", "requirements.md declares no acceptance conditions — nothing to cover"
        )
    else:
        missing = [ac for ac in declared_acs if ac not in coverage_rows]
        not_asserted = [
            ac for ac in declared_acs if ac in coverage_rows and coverage_rows[ac].get("asserts it?", "").strip().lower() != "yes"
        ]
        covered = len(declared_acs) - len(missing) - len(not_asserted)
        coverage_ratio = covered / len(declared_acs)
        if missing or not_asserted or coverage_ratio < threshold:
            parts = []
            if missing:
                parts.append(f"not in the test report: {missing}")
            if not_asserted:
                parts.append(f"in the report but not asserted by a test: {not_asserted}")
            verdicts["acceptance-conditions-covered"] = _fail(
                "acceptance-conditions-covered",
                f"coverage {covered}/{len(declared_acs)} below threshold {threshold}" + (" — " + "; ".join(parts) if parts else ""),
            )
        else:
            verdicts["acceptance-conditions-covered"] = _pass(
                "acceptance-conditions-covered", evidence=(f"{TEST_REPORT_REL}#acceptance-condition-coverage",)
            )

    # --- security-checklist-complete --------------------------------------------------------
    # Completeness means every *required* item has a verdict, not merely that every row present
    # has one: until this fix, a checklist table missing rows entirely — e.g. a hand-authored
    # security-review.md carrying only 1 of the 12 items in SECURITY_ITEMS — passed, because the
    # loop only validated rows that existed and never checked which ids were absent (PR #19
    # independent review).
    checklist = markdown.table(markdown.section(security_body, "Checklist"))
    rows_by_id = {row.get("#", ""): row for row in checklist}
    if not checklist:
        verdicts["security-checklist-complete"] = _fail(
            "security-checklist-complete", "no security checklist found"
        )
    else:
        bad: list[str] = []
        missing = [item_id for item_id, _ in SECURITY_ITEMS if item_id not in rows_by_id]
        if missing:
            bad.append(f"missing from the checklist entirely: {missing}")
        for item_id, _ in SECURITY_ITEMS:
            row = rows_by_id.get(item_id)
            if row is None:
                continue
            verdict = row.get("verdict", "").strip().lower()
            if verdict not in _VALID_SECURITY_VERDICTS:
                bad.append(f"{item_id} has no verdict")
            elif verdict == "not-applicable" and not row.get("note", "").strip():
                bad.append(f"{item_id} is not-applicable with no reason")
        verdicts["security-checklist-complete"] = (
            _fail("security-checklist-complete", "; ".join(bad))
            if bad
            else _pass("security-checklist-complete", evidence=(f"{SECURITY_REVIEW_REL}#checklist",))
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
    doc: VerificationInput,
    gate_results_dir: Path | None = None,
    actor: dict[str, Any] | None = None,
) -> StageOutcome:
    return stage_runner.run_stage(
        port=port,
        trail_path=trail_path,
        work_item=work_item,
        stage_id="verification",
        gate=gate,
        human_decision=stage.get("human_decision"),
        produce_artifacts=lambda: produce_artifacts(project_root, doc),
        evaluate_gate=lambda _artifacts: evaluate_gate(gate, project_root),
        gate_results_dir=gate_results_dir,
        actor=actor,
    )
