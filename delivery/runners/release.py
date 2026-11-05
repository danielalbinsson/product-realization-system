"""The `release` stage runner (PRO-38, S2): `produce_artifacts` + `evaluate_gate` for
`delivery.stage_runner.run_stage`, against `gates/release-readiness.yaml` — the second and
last of the two remaining runners, and the one carrying the system's one unconditional
guarantee (ADR-0005): `release`'s gate cannot be made advisory and its `approve-release`
decision cannot be made optional, by this module or by any project's `.delivery/config.yaml`.
`delivery.stages.effective_gate` enforces the clamp on the gate this module is handed;
`tools/validate.py` and `tools/test_negative.py` enforce it on the config and the core's own
lifecycle declaration. Nothing here weakens either.

See `delivery/runners/requirements.py` for the lifecycle's other required human decision, and
`delivery/stage_runner.py` for the pause/resume machinery itself — this module supplies a
`request_key` and the work to gate, not a second state machine.

## request_key: ADR-0005's one unconditional guarantee

`policies/human-decisions.yaml`'s shape for `approve-release` is the commit being released,
nothing else — not a digest of the release note's prose, not a rework counter. A reworked
release is, definitionally, a different commit (the work changed, so the sha changed), so
naming the key after the commit alone is exactly what makes a *new* release ask again while a
release note reworded without changing the commit — a typo fixed, a section reworded — stays
the *same* attempt and does not put a second card in front of the sponsor for nothing.
`tools/test_release_runner.py` proves both directions directly against the port, the same way
`tools/test_decision_request_key.py` proves the general contract, and is itself a regression
test for the exact failure PRO-18 found: a reworked release resolving to an earlier sha's
approval.

`delivery.stage_runner.run_stage` closes the other half of that same guarantee (board review of
PR #20, 2026-11-05): a *resuming* call whose `request_key` does not match the pending decision
on the trail is refused (`StageBlockedOnCandidateMismatch`) rather than silently resumed against
whatever is pending. Without that, a candidate could change while an earlier candidate's
decision was still open, and resuming would answer the new call with the old attempt's
resolution — an earlier commit's approval consumed by a changed one, without a single bad
`request_key` ever being minted. See that exception's docstring in `delivery/stage_runner.py`.

## `prior-gates-passed-on-commit`: read from the trail, not from a document

PRO-34 found that trusting a caller-supplied document for something a system outside the
caller's control could establish independently is how a self-consistent fabrication passes.
The same shape of risk sits in this criterion: `gates/release-readiness.yaml` declares it reads
`pull-request`, and `templates/release-note.md` carries a "Gate results on this commit" section
a release manager fills in by hand — either one, trusted on its own word, could claim a gate
passed that never ran. So this criterion does not read either; it reads back the actual
`gate.evaluated` events this project's own evidence trail already carries for every prior
blocking stage (`PRIOR_BLOCKING_STAGE_GATES` below), scoped to the release's own `work_item` —
`trail_path` is one file per project, shared by every work item that project ever runs, so a
passing result recorded for a *different* work item at the same commit (a squash-merge, a merge
queue landing two work items on one sha) must not satisfy this one's provenance; see
`_scan_prior_gate_outcomes`. `render_release_note` still renders the human-readable table from
that same scan, each row showing the commit that stage *actually* recorded rather than
`doc.commit` (which would make a mismatched row look identical to a matching one) — so the
document a sponsor reads and the gate that decided are reading one computation, not two that
could drift apart — but the artifact is not what `evaluate_gate` reads to decide.

As of the board's 2026-11-05 review of PR #20, a prior gate's latest `gate.evaluated` event must
be `pass` **and** carry a `commit` matching `doc.commit` — the exact text `gates/
release-readiness.yaml` states for this criterion ("A gate result on the trail refers to a
different commit than the one being released, or a blocking gate has no `gate.evaluated` event
at all"). Three ways a prior stage can fail this now, not one:

1. no `gate.evaluated` event at all for that `(stage, gate)`, scoped to this work item — never
   ran, or ran under a different work item;
2. outcome is not `pass` — ran, did not clear;
3. outcome is `pass` but `commit` is absent, or present and not equal to `doc.commit` — ran,
   cleared, but not provably on the code being released (gates passing on an earlier commit of
   the same branch, which `gates/release-readiness.yaml`'s own `fails_when` calls "the common
   version of this failure and the easiest to miss" — or a `gate.evaluated` whose commit was
   never recorded at all, same risk, undetectable until now).

(3) was new as of the board's 2026-11-05 review, and had a real, immediate consequence: at that
point `discovery`, `requirements`, `architecture`, `implementation` and `verification` stamped no
`commit` on their `gate.evaluated` events at all, so a real seven-stage project run reported case
(3) for every one of them — correctly, not as a false positive, per this module's fail-closed
intent, but leaving the gate permanently red on its own evidence until fixed.

**S2 continued (PRO-38, board direction 2026-11-05): fixed.** All five of those runners now take
a required `commit` and forward it to `stage_runner.run_stage`, carrying it onto their own
`gate.evaluated` events the same way this module's `run()` always has. See `docs/adr/
0008-candidate-commit-identity.md` for what "the candidate commit" means for stages that run
before any code exists, and for the two tensions that prose raises (pre-implementation stages
have no SHA of their own; `verification` stamps the commit it read CI on, which may not be the
exact commit that ships if the merge is not a fast-forward) — resolved there by treating the
candidate commit as one value the orchestrator asserts and threads unchanged through every stage
of one work item's run, not something any stage derives. `demo-pro14-s2/` is a real seven-stage
run against one such candidate commit, with `prior-gates-passed-on-commit` passing because every
prior stage actually ran on it, not because the criterion was loosened.

That fail-closed trade is still exactly as deliberate as it was before this fix: a prior gate's
tie to the commit being released going unproven is treated as not having been proven, the same
way an unreadable trail line is treated as not having been read (`CorruptEvidenceTrail`) rather
than as "probably fine." The release stage's human decision (`approve-release`) still opens and
can still be answered either way regardless of this criterion's verdict — ADR-0005 does not let
a gate's outcome substitute for the human's — so this closes a silent-pass gap without touching
the one guarantee that was never at risk from it.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from delivery import evidence as evidence_mod
from delivery import stage_runner
from delivery.orchestration.port import DecisionOption
from delivery.orchestration.port import OrchestrationPort
from delivery.runners import markdown
from delivery.runners.implementation import PULL_REQUEST_REL
from delivery.runners.verification import SECURITY_REVIEW_REL, TEST_REPORT_REL
from delivery.stage_runner import ArtifactSpec, CriterionVerdict, DecisionRequest, StageOutcome

RELEASE_NOTE_REL = Path(".delivery/artifacts/release-note.md")

DEFAULT_REQUIRE_ROLLBACK_PLAN = True
DEFAULT_MAX_OPEN_SECURITY_FINDINGS = 0

_RESOLVED_STATUSES = frozenset({"resolved", "closed", "fixed"})
_BLANK_ACCEPTED_BY = frozenset({"", "—", "-", "none"})

# Same pattern `gates/gate-result.schema.json` already declares for its own `commit` property.
# `run()` checks `doc.commit` against it before anything is recorded (same reasoning
# `stage_runner.run_stage` checks `decision.request_key`/`prompt`/`options` before its first
# write): a `doc.commit` this loose would write a stage.entered this module cannot cleanly
# finish, since `_write_gate_result` would hand `gates/gate-result.schema.json` a `commit` it is
# bound to reject (mixed case, a 64-hex SHA-256 object id, or anything non-hex) — caught here,
# before the write, costs the caller a clear ValueError instead of a validate.py failure an
# operator has to trace back to this stage after the fact.
_COMMIT_RE = re.compile(r"^[0-9a-f]{7,40}$")

# Every prior stage whose gate blocks in the core (`lifecycle/stages.yaml`). `release` is the
# stage being evaluated and `outcomes` runs after it, so neither belongs in "prior". Fixed
# rather than read from a resolved project config: ADR-0001 fixes the seven stages and which
# ones exist is not a project's to change, even though whether a given gate blocks can be
# (this criterion does not currently read a project's override of that — see the module
# docstring's note on case (3) above).
PRIOR_BLOCKING_STAGE_GATES: tuple[tuple[str, str], ...] = (
    ("discovery", "evidence-sufficiency"),
    ("requirements", "definition-of-ready"),
    ("architecture", "decision-record"),
    ("implementation", "change-scope"),
    ("verification", "verification"),
)


@dataclass(frozen=True)
class ReleaseInput:
    version_or_date: str
    short_name: str
    commit: str
    pull_request_id: str
    user_visible_change: str
    rollback: str
    deployment: str
    what_to_watch: str


@dataclass(frozen=True)
class _PriorGateRecord:
    outcome: str | None
    commit: str | None


def _scan_prior_gate_outcomes(trail_path: Path, work_item: str) -> dict[tuple[str, str], _PriorGateRecord]:
    """The latest `gate.evaluated` outcome and `commit` per `(stage, gate)`, read from
    `trail_path` itself — not from anything a caller supplies. See the module docstring.

    Scoped to `work_item`: `trail_path` is one file per *project*, shared across every work
    item that project ever runs (`tools/validate.py`'s `TRAIL_REL`), not one file per release.
    Two work items that happen to land on the same commit — a squash-merge, a merge queue — are
    still two independent runs of `implementation`/`verification`/etc, exactly the same
    reasoning `classify_stage`'s own `work_item` scoping already states (`delivery/
    stage_runner.py`). Without this, a passing `gate.evaluated` recorded for a *different* work
    item at the same commit would satisfy this stage's provenance check for a release whose own
    prior stages never actually ran — the exact kind of spoofable pass this criterion exists to
    rule out, just moved one field over.
    """
    records: dict[tuple[str, str], _PriorGateRecord] = {}
    if not trail_path.exists():
        return records
    for line in trail_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("type") != "gate.evaluated" or event.get("work_item") != work_item:
            continue
        stage, gate_id = event.get("stage"), event.get("gate")
        if isinstance(stage, str) and isinstance(gate_id, str):
            records[(stage, gate_id)] = _PriorGateRecord(outcome=event.get("outcome"), commit=event.get("commit"))
    return records


def _open_findings(security_body: str) -> list[dict[str, str]]:
    findings = markdown.table(markdown.section(security_body, "Findings"))
    return [row for row in findings if row.get("status", "").strip().lower() not in _RESOLVED_STATUSES]


def render_release_note(doc: ReleaseInput, trail_path: Path, security_review_body: str, work_item: str) -> str:
    scanned = _scan_prior_gate_outcomes(trail_path, work_item)
    gate_rows = "\n".join(
        markdown.render_row(
            (
                stage,
                gate_id,
                (record.outcome or "—") if (record := scanned.get((stage, gate_id))) else "—",
                # The stage's own recorded commit, not doc.commit: showing the release's commit
                # here would make a mismatched prior stage look identical to a matching one —
                # exactly the row `prior-gates-passed-on-commit` is failing on. A sponsor must
                # see what the prior gate actually ran on to recognise "the common version of
                # this failure" `gates/release-readiness.yaml` names (gates passing on an
                # earlier commit of the same branch), not the release's own commit reflected
                # back at them regardless of what the trail says.
                (record.commit if record else None) or "—",
            )
        )
        for stage, gate_id in PRIOR_BLOCKING_STAGE_GATES
    )
    open_findings = _open_findings(security_review_body)
    findings_rows = (
        "\n".join(
            markdown.render_row(
                (row.get("id", ""), row.get("finding", ""), row.get("severity", ""), row.get("accepted by, if open", ""))
            )
            for row in open_findings
        )
        if open_findings
        else "None."
    )
    return f"""---
artifact: release-note
stage: release
role: release-manager
gate: release-readiness
decision: approve-release
---

# Release: {doc.version_or_date} — {doc.short_name}

- **Commit:** {doc.commit}
- **Pull request:** {doc.pull_request_id}

## What changed for users

{doc.user_visible_change}

## Gate results on this commit

| Stage | Gate | Outcome | Evaluated on |
|---|---|---|---|
{gate_rows}

## Rollback

{doc.rollback}

## Open security findings

{findings_rows}

## Deployment

{doc.deployment}

## What to watch after release

{doc.what_to_watch}
"""


def produce_artifacts(project_root: Path, trail_path: Path, doc: ReleaseInput, work_item: str) -> tuple[ArtifactSpec, ...]:
    """Also requires `pull-request`, `test-report` and `security-review` to already be on disk
    — this stage's declared inputs (`lifecycle/stages.yaml`)."""
    missing = [
        str(rel) for rel in (PULL_REQUEST_REL, TEST_REPORT_REL, SECURITY_REVIEW_REL) if not (project_root / rel).exists()
    ]
    if missing:
        raise FileNotFoundError(
            f"release: {missing} do not exist — pull-request, test-report and security-review "
            "are this stage's declared inputs (lifecycle/stages.yaml)"
        )
    security_review_body = (project_root / SECURITY_REVIEW_REL).read_text(encoding="utf-8")
    body = render_release_note(doc, trail_path, security_review_body, work_item)
    path = project_root / RELEASE_NOTE_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return (ArtifactSpec(kind="release-note", path=str(RELEASE_NOTE_REL), digest=evidence_mod.digest_of_file(path)),)


def _fail(cid: str, note: str) -> CriterionVerdict:
    return CriterionVerdict(id=cid, verdict="fail", note=note)


def _pass(cid: str, evidence: tuple[str, ...] = ()) -> CriterionVerdict:
    return CriterionVerdict(id=cid, verdict="pass", evidence=evidence)


def evaluate_gate(
    gate: dict[str, Any], project_root: Path, trail_path: Path, *, commit: str, work_item: str
) -> list[CriterionVerdict]:
    """`commit` is the commit this release candidate is for — the caller's `doc.commit`, passed
    in directly rather than read back off `release-note.md`: the release note's own "Commit:"
    line is rendered from the same `doc.commit` a moment earlier by `produce_artifacts`, so
    re-reading it here would be comparing a value against a copy of itself, not an independent
    check. Required, not defaulted — see `prior-gates-passed-on-commit` below, which has nothing
    to compare a prior gate's recorded commit against without it.

    `work_item` scopes which prior `gate.evaluated` events count — see
    `_scan_prior_gate_outcomes`."""
    release_note_body = (project_root / RELEASE_NOTE_REL).read_text(encoding="utf-8")
    security_body = (project_root / SECURITY_REVIEW_REL).read_text(encoding="utf-8")
    thresholds = gate.get("thresholds") or {}

    verdicts: dict[str, CriterionVerdict] = {}

    # --- prior-gates-passed-on-commit --------------------------------------------------------
    # See the module docstring: pass, present, AND equal to `commit` — not just pass.
    scanned = _scan_prior_gate_outcomes(trail_path, work_item)
    problems = []
    for stage, gate_id in PRIOR_BLOCKING_STAGE_GATES:
        record_ = scanned.get((stage, gate_id))
        if record_ is None:
            problems.append(f"{stage}/{gate_id}: no gate.evaluated event recorded on the trail for this work item")
        elif record_.outcome is None:
            problems.append(f"{stage}/{gate_id}: its gate.evaluated event is recorded but carries no outcome")
        elif record_.outcome != "pass":
            problems.append(f"{stage}/{gate_id}: outcome={record_.outcome!r}")
        elif record_.commit is None:
            problems.append(
                f"{stage}/{gate_id}: outcome=pass but its gate.evaluated event carries no "
                f"commit — cannot establish it ran on {commit!r}, the commit being released"
            )
        elif record_.commit != commit:
            problems.append(
                f"{stage}/{gate_id}: outcome=pass but recorded commit {record_.commit!r} does "
                f"not match the commit being released ({commit!r})"
            )
    verdicts["prior-gates-passed-on-commit"] = (
        _fail("prior-gates-passed-on-commit", "; ".join(problems))
        if problems
        else _pass("prior-gates-passed-on-commit", evidence=(f"{RELEASE_NOTE_REL}#gate-results-on-this-commit",))
    )

    # --- rollback-path-named -----------------------------------------------------------------
    require_rollback = bool(thresholds.get("require_rollback_plan", DEFAULT_REQUIRE_ROLLBACK_PLAN))
    rollback_section = markdown.section(release_note_body, "Rollback")
    if require_rollback and not rollback_section.strip():
        verdicts["rollback-path-named"] = _fail(
            "rollback-path-named", "require_rollback_plan is true and the release note names no rollback path"
        )
    else:
        verdicts["rollback-path-named"] = _pass("rollback-path-named", evidence=(f"{RELEASE_NOTE_REL}#rollback",))

    # --- open-security-findings-within-limit -------------------------------------------------
    max_open = int(thresholds.get("max_open_security_findings", DEFAULT_MAX_OPEN_SECURITY_FINDINGS))
    open_findings = _open_findings(security_body)
    unaccepted = [
        row.get("id", "?")
        for row in open_findings
        if row.get("accepted by, if open", "").strip().lower() in _BLANK_ACCEPTED_BY
    ]
    if len(open_findings) > max_open or unaccepted:
        parts = []
        if len(open_findings) > max_open:
            parts.append(f"{len(open_findings)} open finding(s) exceeds the limit of {max_open}")
        if unaccepted:
            parts.append(f"open finding(s) with no accepted-risk note: {unaccepted}")
        verdicts["open-security-findings-within-limit"] = _fail(
            "open-security-findings-within-limit", "; ".join(parts)
        )
    else:
        verdicts["open-security-findings-within-limit"] = _pass(
            "open-security-findings-within-limit", evidence=(f"{SECURITY_REVIEW_REL}#findings",)
        )

    # --- release-note-states-user-visible-change ---------------------------------------------
    change_section = markdown.section(release_note_body, "What changed for users")
    verdicts["release-note-states-user-visible-change"] = (
        _fail("release-note-states-user-visible-change", "the release note states no user-visible change")
        if not change_section.strip()
        else _pass("release-note-states-user-visible-change", evidence=(f"{RELEASE_NOTE_REL}#what-changed-for-users",))
    )

    return [verdicts[c["id"]] for c in gate["criteria"]]


def request_key(doc: ReleaseInput) -> str:
    """ADR-0005's one unconditional guarantee: named after the commit alone. See the module
    docstring — this must never fold in anything that varies without the commit changing."""
    return f"approve-release:{doc.commit}"


def run(
    *,
    port: OrchestrationPort,
    trail_path: Path,
    work_item: str,
    project_root: Path,
    stage: dict[str, Any],
    gate: dict[str, Any],
    doc: ReleaseInput,
    gate_results_dir: Path | None = None,
    actor: dict[str, Any] | None = None,
) -> StageOutcome:
    if not _COMMIT_RE.match(doc.commit):
        raise ValueError(
            f"release: doc.commit {doc.commit!r} is not a lowercase hex commit sha of 7-40 "
            "characters (gates/gate-result.schema.json's own shape for this field) — refused "
            "before anything is recorded, not after a gate-result file fails schema validation"
        )
    decision = DecisionRequest(
        request_key=request_key(doc),
        prompt=f"Approve release {doc.version_or_date} ({doc.short_name}) at commit {doc.commit}?",
        options=(
            DecisionOption(id="approve", label="Approve"),
            DecisionOption(id="reject", label="Reject"),
        ),
    )
    return stage_runner.run_stage(
        port=port,
        trail_path=trail_path,
        work_item=work_item,
        stage_id="release",
        gate=gate,
        human_decision=stage.get("human_decision"),
        produce_artifacts=lambda: produce_artifacts(project_root, trail_path, doc, work_item),
        evaluate_gate=lambda _artifacts: evaluate_gate(gate, project_root, trail_path, commit=doc.commit, work_item=work_item),
        decision=decision,
        gate_results_dir=gate_results_dir,
        actor=actor,
        commit=doc.commit,
    )
