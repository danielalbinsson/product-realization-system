"""The `verification` stage runner (PRO-14, S1b; forge read PRO-34): `produce_artifacts` +
`evaluate_gate` for `delivery.stage_runner.run_stage`, against `gates/verification.yaml`.

See the package docstring for what `evaluate_gate` here is and is not for the two
`agent_judgement` criteria: a structural proxy, reading the artifacts back from disk.
`ci-green-on-head` is different — it is declared `method: automated`, and as of PRO-34 it is
genuinely automated: it calls `delivery.forge.port.ForgePort.get_pr_head_ci_status` (adapter
territory, reached only through the port — `tools/check_containment.py` forbids this module
from importing `adapters.*` directly) with the stage's `pr_number`, and reads nothing
CI-related back from `test-report.md`.

**PRO-34: this replaces a document-only check that a self-consistent fabrication could pass.**
Before this fix, `evaluate_gate` parsed `test-report.md`'s own "CI on the head commit" section
— a workflow run id, a conclusion, and a commit SHA — and trusted all three, because they all
came from the one document the caller (and only the caller) controlled. A fabrication
(`commit="not-a-real-commit"`, a matching fake run id, `concluded="success"`) satisfied it. A
same-document consistency check landed first (requiring the recorded SHA to match the report's
own `**Commit:**` line) and closed the *self-contradictory* version of the lie, but a caller
whose fabricated fields agreed with each other still passed — the root cause was structural,
not a missing comparison, because nothing outside the document was ever consulted. This fix is
that: `get_pr_head_ci_status` resolves the PR's live head itself from the forge and reports the
required workflow's latest attempt on it, so a report's own prose about CI is no longer part of
the decision at all — see `delivery/forge/port.py` for the "no SHA crosses the port boundary
inbound" invariant that makes this hold, and ADR-0007 for why this is a second port rather than
a fifth `OrchestrationPort` operation.

**PRO-38 (board review of PR #21): resolving the live head is not the same as verifying the
candidate commit.** PRO-34 closed the document-fabrication hole above, but left a second,
narrower one: `get_pr_head_ci_status` resolves and reports on the PR's live head, and nothing
compared that head to `doc.commit` — the candidate commit this verification is supposedly *for*,
which `run` separately stamps onto the trail's `gate.evaluated` event. A candidate that had gone
stale (a rebase or force-push after verification last ran, moving the PR's live head to a
different commit) or was simply asserted wrong still got a `pass` whenever the PR's *current*
head happened to be green, with the trail recording that pass against the stale or wrong
commit — not the one CI actually ran on. `_evaluate_ci_green_on_head` now takes the candidate
commit as a third explicit parameter, the same channel `pr_number` uses, and fails closed when
it does not equal the forge-resolved `head_sha` before it ever looks at status or conclusion.

`VerificationInput`'s `workflow_run_id` / `ci_concluded` / `ci_sha` fields and the "CI on the
head commit" section of the rendered `test-report.md` are kept for human-readable context — an
author's own account of what they saw — but are decorative as far as this criterion is
concerned; nothing in `evaluate_gate` reads them. `pr_number` is the one new piece of plumbing
PRO-34 adds (section 2.6), and `commit` (PRO-38) travels the same way: both reach `run`/
`evaluate_gate` as their own parameters, never through `VerificationInput`'s rendered document,
precisely so that nothing written to disk can stand in for either.

`gates/verification.yaml`'s own `reads: [artifact: pull-request]` for this criterion, flagged
in an earlier version of this docstring as a contract gap against `templates/pull-request.md`
carrying no machine-readable head-SHA field, is moot now in the way that matters: this
criterion no longer reads a head SHA from any artifact at all, machine-readable or not — it
asks the forge, by PR number, for a SHA it resolves itself.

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
from delivery.forge.port import ForgePort, ForgeUnavailable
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


def _blocked(cid: str, note: str) -> CriterionVerdict:
    return CriterionVerdict(id=cid, verdict="blocked", note=note)


def _pass(cid: str, evidence: tuple[str, ...] = (), note: str | None = None) -> CriterionVerdict:
    return CriterionVerdict(id=cid, verdict="pass", evidence=evidence, note=note)


# PRO-34 section 2.9: a workflow run "ran and returned a verdict; the verdict is adverse" —
# `fail`, kept separate from "ran, produced no usable verdict" (`skipped`/`neutral`, below).
# Collapsing either set into the other is the exact defect PRO-34's brief calls out, so the
# membership of each set is the one thing the matching accept/reject test cases exist to pin.
_ADVERSE_CONCLUSIONS = frozenset({"failure", "cancelled", "timed_out", "startup_failure", "action_required"})
_NO_VERDICT_CONCLUSIONS = frozenset({"skipped", "neutral"})


def _evaluate_ci_green_on_head(
    forge: ForgePort, pr_number: int | None, candidate_commit: str | None
) -> CriterionVerdict:
    """PRO-34: ask the forge, by PR number, for the required workflow's latest attempt on the
    PR's live head — never the report's own prose. See the module docstring for the defect
    this replaces and `delivery/forge/port.py` for the "no SHA crosses the port boundary
    inbound" invariant this call relies on.

    `candidate_commit` reaches here the same way `pr_number` does (PRO-38, board review of PR
    #21): as its own explicit parameter, never read from `test-report.md`'s body. It is the
    candidate commit the caller has already threaded through this work item's other stages
    (`doc.commit`, forwarded by `verification.run` — ADR-0008). **Before PRO-38's board review
    this was never compared to anything**: `evaluate_gate` asked the forge about the PR's live
    head and recorded a verdict, and `verification.run` separately stamped `doc.commit` onto
    the trail's `gate.evaluated` event, with nothing checking the two names were the same
    commit. A caller asserting a stale or wrong candidate — a rebase after verification last
    ran, or a fabrication — got a `pass` on the candidate it named, backed only by CI that ran
    on some other commit entirely. `prior-gates-passed-on-commit` at `release` then read that
    recorded `commit` at face value, because nothing upstream of it had ever been wrong before.

    So identity is checked first, ahead of status/conclusion, in the same spirit as the existing
    `pr_number` guard just below: no usable candidate at all (`None`, empty) is `blocked` — the
    same "nothing to ask about" shape as no usable `pr_number` — but a candidate that *is*
    given and does not equal the forge's resolved live head is `fail`, not `blocked`, because it
    is not an absence of information. The forge answered; its answer is just about a different
    commit than the one this call claims to be verifying, which is exactly the shape of a stale
    assertion (a rebase after verification last ran) or a fabricated one, and fails closed
    rather than evaluating CI for a commit nobody actually ran.

    Outcomes once a usable candidate and PR identity are both in hand, the three from PRO-34
    section 2.7: `fail` when the live head does not match the candidate, or when it does and
    the forge reports the required workflow *completed* with an adverse conclusion on it — both
    real, adverse verdicts. Anything short of that — the forge unavailable, no run yet, a run
    still queued or in progress, or a run that completed with no pass/fail verdict of its own
    (`skipped`, `neutral`) — is `blocked`, never `fail` and never `pass`. `pass` only when the
    live head matches the candidate, the required workflow ran, and its latest attempt is a
    `completed`/`success`.
    """
    cid = "ci-green-on-head"

    if not isinstance(pr_number, int) or isinstance(pr_number, bool) or pr_number <= 0:
        return _blocked(
            cid,
            f"repository={forge.repository}: no usable pull request number was given to the "
            f"verification stage (pr_number={pr_number!r}) — nothing to ask the forge about, "
            "so this cannot be evaluated either way",
        )

    try:
        status = forge.get_pr_head_ci_status(pr_number=pr_number)
    except ForgeUnavailable as exc:
        return _blocked(
            cid,
            f"repository={forge.repository} pr_number={pr_number}: the forge could not answer "
            f"({exc}) — nothing was established, so this is not evaluated as a pass or a fail",
        )

    identifiers = (
        f"repository={forge.repository}",
        f"pr_number={pr_number}",
        f"head_sha={status.head_sha}",
        f"candidate_commit={candidate_commit!r}",
        f"workflow={status.workflow}",
        f"run_id={status.run_id}",
        f"run_attempt={status.run_attempt}",
        f"run_url={status.run_url}",
    )
    recorded = " ".join(identifiers)

    if not isinstance(candidate_commit, str) or not candidate_commit.strip():
        return _blocked(
            cid,
            f"{recorded}: no usable candidate commit was given to the verification stage "
            f"(candidate_commit={candidate_commit!r}) — nothing to check the live head "
            "against, so this cannot be evaluated either way",
        )

    if status.head_sha != candidate_commit:
        return _fail(
            cid,
            f"{recorded}: the candidate commit this verification is for does not match the "
            "forge-resolved live head of the pull request — nothing the forge reports about "
            "that head establishes anything about the candidate being verified",
        )

    if status.status != "completed":
        return _blocked(cid, f"{recorded}: latest attempt status={status.status!r}, not yet completed")
    if status.conclusion == "success":
        return CriterionVerdict(id=cid, verdict="pass", note=recorded)
    if status.conclusion in _ADVERSE_CONCLUSIONS:
        return _fail(
            cid,
            f"{recorded} conclusion={status.conclusion!r}: the required workflow's latest "
            "attempt on the live head completed and did not succeed",
        )
    # _NO_VERDICT_CONCLUSIONS, or any conclusion this port has never seen before: ran, but
    # produced nothing this criterion can call a pass or a fail.
    return _blocked(
        cid,
        f"{recorded} conclusion={status.conclusion!r}: the required workflow ran but its "
        "conclusion is not a pass/fail verdict",
    )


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


def evaluate_gate(
    gate: dict[str, Any],
    project_root: Path,
    *,
    forge: ForgePort,
    pr_number: int | None,
    commit: str,
) -> list[CriterionVerdict]:
    """Each criterion's concrete, decidable half. `ci-green-on-head` is the exception to the
    module docstring's "structural proxy" description — see there, and `_evaluate_ci_green_on_
    head`, for why it is a genuine, live check against `forge` rather than a proxy over an
    artifact. `pr_number` is PRO-34's one plumbing field (section 2.6): it reaches here as its
    own parameter, never through `VerificationInput` or anything written to disk, so that a
    runner-supplied document has no path to standing in for it. `commit` (PRO-38, board review
    of PR #21) reaches here the same way: it is the candidate commit this verification is for
    — `doc.commit`, the same value `run` forwards to `stage_runner.run_stage` to stamp the
    trail's `gate.evaluated` event — passed as its own explicit parameter so `_evaluate_ci_
    green_on_head` can hold the forge-resolved live head to the same identity that ends up
    recorded as this stage's provenance, rather than the two silently being allowed to diverge.
    """
    requirements_body = (project_root / REQUIREMENTS_REL).read_text(encoding="utf-8")
    test_report_body = (project_root / TEST_REPORT_REL).read_text(encoding="utf-8")
    security_body = (project_root / SECURITY_REVIEW_REL).read_text(encoding="utf-8")

    verdicts: dict[str, CriterionVerdict] = {}

    # --- ci-green-on-head -----------------------------------------------------------------
    verdicts["ci-green-on-head"] = _evaluate_ci_green_on_head(forge, pr_number, commit)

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
    forge: ForgePort,
    pr_number: int | None,
    gate_results_dir: Path | None = None,
    actor: dict[str, Any] | None = None,
) -> StageOutcome:
    """`forge` and `pr_number` are PRO-34's addition: the orchestration port's work item
    carries `work_item` (an id string) exactly as it always has, and `pr_number` is carried
    alongside it as a sibling parameter — the single integer field PRO-34 section 2.6 adds —
    rather than folded into `doc`, which is the thing that gets rendered to disk. Keeping it
    out of `doc` is what keeps it out of `test-report.md`: `evaluate_gate` reaches `pr_number`
    straight from this call, never by reading anything `produce_artifacts` wrote.

    `doc.commit` is forwarded to `stage_runner.run_stage` (S2 continued, PRO-38) — it already
    existed on `VerificationInput` as the commit this report's CI section is about, and is
    stamped onto the trail's `gate.evaluated` event, which is the one thing `release`'s
    `prior-gates-passed-on-commit` actually reads (`docs/adr/0008-candidate-commit-identity.md`).

    `doc.commit` must be the same candidate commit the caller has already threaded through the
    other four runners for this work item — this module does not check *that* itself; a
    mismatch against one of those other stages is exactly what `prior-gates-passed-on-commit`
    exists to catch downstream, at `release`. But `doc.commit` against *the forge's own
    resolved live head for `pr_number`* is checked here, not left to be caught downstream
    (board review of PR #21, same PRO-38 continuation): `evaluate_gate` is handed `doc.commit`
    as well as `pr_number`, so `_evaluate_ci_green_on_head` can refuse to call a candidate
    `pass` when the commit this call claims to be verifying is not the commit the forge actually
    ran CI on. Without that, a caller could assert any `doc.commit` it liked — stale after a
    rebase, or simply wrong — and get a `pass` backed by CI that never ran on it, with the
    `gate.evaluated` event recording the asserted commit as if it had.
    """
    return stage_runner.run_stage(
        port=port,
        trail_path=trail_path,
        work_item=work_item,
        stage_id="verification",
        gate=gate,
        human_decision=stage.get("human_decision"),
        produce_artifacts=lambda: produce_artifacts(project_root, doc),
        evaluate_gate=lambda _artifacts: evaluate_gate(
            gate, project_root, forge=forge, pr_number=pr_number, commit=doc.commit
        ),
        gate_results_dir=gate_results_dir,
        actor=actor,
        commit=doc.commit,
    )
