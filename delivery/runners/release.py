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

## `prior-gates-passed-on-commit`: read from the trail, not from a document

PRO-34 found that trusting a caller-supplied document for something a system outside the
caller's control could establish independently is how a self-consistent fabrication passes.
The same shape of risk sits in this criterion: `gates/release-readiness.yaml` declares it reads
`pull-request`, and `templates/release-note.md` carries a "Gate results on this commit" section
a release manager fills in by hand — either one, trusted on its own word, could claim a gate
passed that never ran. So this criterion does not read either; it reads back the actual
`gate.evaluated` events this project's own evidence trail already carries for every prior
blocking stage (`PRIOR_BLOCKING_STAGE_GATES` below) and requires the latest one for each to be
`pass`. `render_release_note` still renders the human-readable table from that same scan — so
the document a sponsor reads and the gate that decided are reading one computation, not two
that could drift apart — but the artifact is not what `evaluate_gate` reads to decide.

What this does not establish: a `gate.evaluated` event carries no `commit` field today (no
runner in this package populates `gate-result.schema.json`'s optional `commit` — doing so would
be a change to the five runners already merged, out of this slice's scope), so "the gate result
refers to a different commit than the one being released" is not independently checkable from
the trail alone yet. This criterion is, like every other one `evaluate_gate` computes here, a
structural proxy over what can be checked today — genuinely reading the trail rather than a
caller's prose, but not yet the full criterion `gates/release-readiness.yaml` states.
"""

from __future__ import annotations

import json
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

# Every prior stage whose gate blocks in the core (`lifecycle/stages.yaml`). `release` is the
# stage being evaluated and `outcomes` runs after it, so neither belongs in "prior". Fixed
# rather than read from a resolved project config: ADR-0001 fixes the seven stages and which
# ones exist is not a project's to change, even though whether a given gate blocks can be
# (this criterion does not currently read a project's override of that — see the module
# docstring's "What this does not establish").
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


def _scan_prior_gate_outcomes(trail_path: Path) -> dict[tuple[str, str], str]:
    """The latest `gate.evaluated` outcome per `(stage, gate)`, read from `trail_path` itself —
    not from anything a caller supplies. See the module docstring."""
    outcomes: dict[tuple[str, str], str] = {}
    if not trail_path.exists():
        return outcomes
    for line in trail_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("type") != "gate.evaluated":
            continue
        stage, gate_id, outcome = event.get("stage"), event.get("gate"), event.get("outcome")
        if isinstance(stage, str) and isinstance(gate_id, str):
            outcomes[(stage, gate_id)] = outcome
    return outcomes


def _open_findings(security_body: str) -> list[dict[str, str]]:
    findings = markdown.table(markdown.section(security_body, "Findings"))
    return [row for row in findings if row.get("status", "").strip().lower() not in _RESOLVED_STATUSES]


def render_release_note(doc: ReleaseInput, trail_path: Path, security_review_body: str) -> str:
    scanned = _scan_prior_gate_outcomes(trail_path)
    gate_rows = "\n".join(
        markdown.render_row((stage, gate_id, scanned.get((stage, gate_id)) or "—", doc.commit))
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


def produce_artifacts(project_root: Path, trail_path: Path, doc: ReleaseInput) -> tuple[ArtifactSpec, ...]:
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
    body = render_release_note(doc, trail_path, security_review_body)
    path = project_root / RELEASE_NOTE_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return (ArtifactSpec(kind="release-note", path=str(RELEASE_NOTE_REL), digest=evidence_mod.digest_of_file(path)),)


def _fail(cid: str, note: str) -> CriterionVerdict:
    return CriterionVerdict(id=cid, verdict="fail", note=note)


def _pass(cid: str, evidence: tuple[str, ...] = ()) -> CriterionVerdict:
    return CriterionVerdict(id=cid, verdict="pass", evidence=evidence)


def evaluate_gate(gate: dict[str, Any], project_root: Path, trail_path: Path) -> list[CriterionVerdict]:
    release_note_body = (project_root / RELEASE_NOTE_REL).read_text(encoding="utf-8")
    security_body = (project_root / SECURITY_REVIEW_REL).read_text(encoding="utf-8")
    thresholds = gate.get("thresholds") or {}

    verdicts: dict[str, CriterionVerdict] = {}

    # --- prior-gates-passed-on-commit --------------------------------------------------------
    scanned = _scan_prior_gate_outcomes(trail_path)
    problems = []
    for stage, gate_id in PRIOR_BLOCKING_STAGE_GATES:
        outcome = scanned.get((stage, gate_id))
        if outcome is None:
            problems.append(f"{stage}/{gate_id}: no gate.evaluated event recorded on the trail")
        elif outcome != "pass":
            problems.append(f"{stage}/{gate_id}: outcome={outcome!r}")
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
        produce_artifacts=lambda: produce_artifacts(project_root, trail_path, doc),
        evaluate_gate=lambda _artifacts: evaluate_gate(gate, project_root, trail_path),
        decision=decision,
        gate_results_dir=gate_results_dir,
        actor=actor,
    )
