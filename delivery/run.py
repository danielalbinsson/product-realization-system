"""`delivery run` (PRO-43): drive all seven merged stage runners, in declared order, against
one work item — the one command the board asked for because, until now, every seven-stage
demonstration was a hand-written, uncommitted Python script (`demo-pro14-s2/README.md`'s own
"Reproducing this" section says so) and no single run had ever completed all seven.

This module is the orchestration **loop**, not a new stage implementation: every stage still
runs through `delivery.runners.<stage>.run`, which still runs through
`delivery.stage_runner.run_stage`, which still owns entry/exit/pause/resume (PR #16, PR #21).
What this module adds is the thing that never existed — something that calls all seven, in
order, against one trail, and knows how to pick back up where a previous call left off.

**Adapter-agnostic by construction (ADR-0002).** This module never names a concrete adapter:
`port_factory` and `forge` are supplied by the caller, exactly the shape `stage_runner.run_stage`
and every runner already take. `delivery/cli.py` is the one place that picks `FakeAdapter` /
`FakeForge` as this slice's default (`tools/check_containment.py`'s `ALLOWED_FILES` says why).

**Resuming is re-reading the trail, not remembered state.** For each stage, this loop first
asks the trail (via `stage_runner.classify_stage` and a scan for an existing `stage.exited`)
whether that stage, for this `work_item`, is: already closed (skip it — calling its runner again
would rework it, which this loop never does on its own); open with a pending human decision
(call its runner again, the ordinary resume path); or never started (call it fresh). A stage
that is open with *no* pending decision (`paused_on_other`) is exactly what `run_stage` itself
refuses to guess past, and this loop does not either — `StageBlockedOnUnknownState` propagates.

**"Already closed" is bound to the candidate commit, not just the work item (PRO-49, board
rejection of PR #22's first round).** A stage closed in the trail for `work_item` at commit A is
*not* already done for the same `work_item` at a different commit B — `_closed_stage` reads the
commit `stage_runner.run_stage` stamped on that `stage.exited` event and this loop refuses the
whole run, before calling anything, the moment a closed stage's recorded commit disagrees with
`resolved_commit` (`StageBlockedOnCandidateMismatch`). A `stage.exited` with no recorded
commit — a trail written before this check existed — is treated the same as a disagreement, not
as a free pass: a trail that cannot prove it matches the candidate does not get to stand in for
it. The same binding is enforced a second, independent way inside `stage_runner.run_stage`
itself, for the *open* (paused) stage this loop is about to resume rather than skip — see that
module's `StageBlockedOnCandidateMismatch` docstring for why a changed commit is not always
visible through a changed `request_key` alone.

**One retry after a pause, nothing more.** `run_stage`'s fresh branch returns `"paused"`
unconditionally once a decision is opened, even when `port_factory`'s adapter resolved an
answer for it immediately (PR #16's two-phase split: open and resume are always two calls,
never collapsed into one). So after a stage reports `"paused"`, this loop calls it a second
time, right away, in the same process: if an answer was already there, that second call is an
ordinary resume and the loop carries on to the next stage — this is how one `delivery run`
invocation can complete all seven stages in one shot (acceptance criterion 2). If no answer was
there, the second call reports `"paused"` again, harmlessly (no new trail events — see
`stage_runner.run_stage`'s `paused_on_human` branch), and the loop stops and reports exactly
that: which stage, which decision, which options.

**A gate that is not a clean pass stops the run.** `fail`, `blocked`, and a rejected decision's
`fail` all stop the loop before the next stage is ever called, and `run_lifecycle` reports a
non-`None` `stop_reason` so `delivery/cli.py` can exit non-zero (acceptance criterion 4). Only
`pass` and the advisory-gate `skipped` let the loop continue.
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import yaml

CORE_ROOT = Path(__file__).resolve().parent.parent
if str(CORE_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(CORE_ROOT / "tools"))
from validate import gate_specs_by_id  # noqa: E402

from delivery import stages as stage_resolve  # noqa: E402
from delivery.forge.port import ForgePort  # noqa: E402
from delivery.orchestration.port import CorruptEvidenceTrail, OrchestrationPort  # noqa: E402
from delivery.runners import architecture as architecture_runner  # noqa: E402
from delivery.runners import discovery as discovery_runner  # noqa: E402
from delivery.runners import implementation as implementation_runner  # noqa: E402
from delivery.runners import outcomes as outcomes_runner  # noqa: E402
from delivery.runners import release as release_runner  # noqa: E402
from delivery.runners import requirements as requirements_runner  # noqa: E402
from delivery.runners import verification as verification_runner  # noqa: E402
from delivery.stage_runner import (  # noqa: E402
    MIN_COMMIT_PREFIX_LEN,
    StageBlockedOnCandidateMismatch,
    StageOutcome,
    commits_match,
)

__all__ = [
    "GATES_REL",
    "STAGE_ORDER",
    "TERMINAL_OK",
    "TRAIL_REL",
    "RunReport",
    "StageReport",
    "default_commit",
    "resolve_commit",
    "run_lifecycle",
]

TRAIL_REL = Path(".delivery/evidence/trail.jsonl")
GATES_REL = Path(".delivery/artifacts/gates")

STAGE_ORDER: tuple[str, ...] = (
    "discovery",
    "requirements",
    "architecture",
    "implementation",
    "verification",
    "release",
    "outcomes",
)

#: `stage.exited` outcomes that let the loop move on to the next stage. Everything else
#: (`fail`, `blocked`) stops the run — `delivery/gates.py`'s roll-up table is the authority on
#: which outcomes those are; this is not a second copy of that table, only the two values a
#: caller is allowed to treat as "keep going".
TERMINAL_OK = frozenset({"pass", "skipped"})

_COMMIT_RE = re.compile(rf"^[0-9a-f]{{{MIN_COMMIT_PREFIX_LEN},40}}$")


@dataclass(frozen=True)
class StageReport:
    """What happened to one stage during one `run_lifecycle` call."""

    stage: str
    status: str  # "exited" | "paused" | "already_done" | "disabled"
    outcome: str | None = None  # "pass" | "fail" | "blocked" | "skipped" | None
    prompt: str | None = None
    options: tuple[str, ...] = ()


@dataclass(frozen=True)
class RunReport:
    """What one `run_lifecycle` call did, across however many stages it reached."""

    work_item: str
    commit: str
    stages: tuple[StageReport, ...]
    stop_reason: str | None  # None (all seven completed), "paused", or "gate"


def default_commit(work_item: str) -> str:
    """A deterministic, schema-valid candidate commit derived from `work_item` alone, so a
    caller that never supplies `--commit` still gets the *same* value on every resuming call —
    the one property a default has to have here, since `release.run` and the digest-of-artifacts
    `request_key`s both bind to whatever commit this loop asserts."""
    import hashlib

    return hashlib.sha1(work_item.encode("utf-8")).hexdigest()


def resolve_commit(work_item: str, commit: str | None) -> str:
    """`commit`, or `default_commit(work_item)` if `commit` is `None` — validated either way
    against `gates/gate-result.schema.json`'s own shape (lowercase hex, 7-40 characters).

    A public function, not inlined into `run_lifecycle`, so a caller that must know the
    candidate commit *before* `run_lifecycle` runs — `delivery/cli.py` pre-seeding the fake
    forge with the same commit `verification` will ask it about, so that pre-seeding stays
    outside this adapter-agnostic module (see `run_lifecycle`'s docstring) — resolves and
    validates it exactly the way `run_lifecycle` itself does, rather than re-deriving or
    re-checking it a second way that could drift from this one. Raises `ValueError` naming the
    bad value, same as `run_lifecycle` did when this check lived inline.
    """
    resolved_commit = commit or default_commit(work_item)
    if not _COMMIT_RE.match(resolved_commit):
        raise ValueError(
            f"run: commit {resolved_commit!r} is not a lowercase hex commit sha of 7-40 characters"
        )
    return resolved_commit


def _read_events(trail_path: Path) -> list[dict[str, Any]]:
    """Every event in `trail_path`, in order. Raises `CorruptEvidenceTrail` on a bad line —
    the same exception, with the same line-naming message shape, that
    `stage_runner._read_trail_events` raises for the same reason (PRO-47 finding 6, secondary):
    a corrupt trail is not readable well enough to say what `_closed_outcome` needs it to say
    (which stages this work item has already closed), so this reuses the one meaningful
    exception for that rather than letting a raw `json.JSONDecodeError` surface on its own."""
    if not trail_path.exists():
        return []
    events = []
    for lineno, line in enumerate(trail_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise CorruptEvidenceTrail(
                f"{trail_path}: line {lineno} is not valid JSON ({exc}) — cannot tell which "
                "stages this work item has already closed"
            ) from exc
    return events


def _closed_stage(
    events: list[dict[str, Any]], stage_id: str, work_item: str
) -> tuple[str | None, str | None] | None:
    """The `(outcome, commit)` of the most recent `stage.exited` recorded for
    `(stage_id, work_item)`, or `None` if this stage has never exited for this work item.
    `stage_runner.classify_stage` cannot answer this by itself — a closed entered/exited pair
    and "never started" both read back as `"fresh"` to it (by design: that is what makes rework
    possible at all) — so this loop, which must never call a runner twice for the same closed
    stage at the same commit, reads the trail for the one fact `classify_stage` deliberately
    does not distinguish.

    `commit` (PRO-49, board rejection of PR #22's first round) is whatever `stage_runner.
    run_stage` stamped onto that `stage.exited` event — `None` for a trail written before this
    fix existed, which never recorded one at all. The caller treats that `None` as "not provably
    the same candidate" rather than "reusable", the same safe default `run_stage`'s own
    commit check now applies on resume: a trail that cannot prove it matches the candidate does
    not get to stand in for it (see `run_lifecycle`'s commit-binding check, directly below this
    function's one call site)."""
    result: tuple[str | None, str | None] | None = None
    for event in events:
        if (
            event.get("type") == "stage.exited"
            and event.get("stage") == stage_id
            and event.get("work_item") == work_item
        ):
            result = (event.get("outcome"), event.get("commit"))
    return result


def _resolved_stages(target: Path) -> dict[str, dict[str, Any]]:
    """The seven stages this project actually runs, project overrides included when
    `.delivery/config.yaml` exists (ADR-0001) — the same resolution `delivery status` and
    `delivery apply` already compute, reused rather than re-derived. A target with no config
    yet (run has not been `apply`-applied) still works, against plain core defaults, so this
    command has no hard dependency on `apply` having run first."""
    core_stages_doc = yaml.safe_load((CORE_ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))
    core_stages = core_stages_doc["stages"]
    config_path = target / ".delivery" / "config.yaml"
    project_stages_cfg: dict[str, Any] = {}
    if config_path.is_file():
        doc = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        project_stages_cfg = doc.get("stages") or {}
    gate_specs = gate_specs_by_id(core_stages, CORE_ROOT)
    resolved = stage_resolve.resolve(core_stages, project_stages_cfg, gate_specs)
    return {s["id"]: s for s in resolved}


# --- Canned stage content -------------------------------------------------------------------
#
# No content-authoring path exists yet (that is a different slice's problem; this one is the
# plumbing that proves all seven runners chain together at all). Every field below is fixed
# except the handful a caller plausibly wants to vary from the command line: the work item's
# short name, its candidate commit, and the forge PR number verification/release reason about.


def _discovery_doc(short_name: str) -> discovery_runner.DiscoveryInput:
    return discovery_runner.DiscoveryInput(
        short_name=short_name,
        condition=f"A team loses time on {short_name} today.",
        who_and_how_much="The team affected, repeatedly, every week.",
        claims=(
            discovery_runner.Claim(
                text=f"{short_name} currently takes longer than it should", evidence_ids=("E1",)
            ),
        ),
        sources=(
            discovery_runner.EvidenceSource(
                id="E1", shows="time spent", source="team log", date="2026-11-01",
                strength="moderate", reachable_by="link",
            ),
        ),
        assumptions=(
            discovery_runner.Assumption(
                text="The condition is steady, not a one-off spike", falsifier="a sustained drop",
                cost_to_check="1 day",
            ),
        ),
        already_true="A manual workaround exists today.",
        why_now="The manual workaround is close to its limit.",
        recommendation="Proceed to requirements.",
    )


def _requirements_doc(short_name: str) -> requirements_runner.RequirementsInput:
    return requirements_runner.RequirementsInput(
        short_name=short_name,
        requirements=(
            requirements_runner.RequirementRow(
                id="R1", requirement=f"Deliver {short_name}",
                acceptance_condition="AC-1: the change behaves as described end to end",
                traces_to="C1", priority="must",
            ),
        ),
        out_of_scope="Anything not named in the requirement above.",
        constraints="Must work within existing infrastructure.",
        open_questions="None.",
        measures=(
            requirements_runner.MeasureRow(
                id="M1", measure="time spent on the condition", source="team log",
                baseline="steady at the current level", direction="decrease", target="measurably lower",
                by_when="2026-12-31",
            ),
        ),
        how_each_measure_could_mislead="A short-lived dip could look like an improvement before it reverts.",
        what_we_are_not_measuring="Team headcount.",
    )


def _architecture_doc(short_name: str) -> architecture_runner.ArchitectureInput:
    return architecture_runner.ArchitectureInput(
        short_name=short_name, adr_number="0001", decision_title=f"Implement {short_name}",
        date="2026-11-06", decides=f"How {short_name} is implemented.",
        context=f"{short_name} needs a change to the running system.",
        decision="Make the smallest change that satisfies the requirement.",
        consequences="The condition improves; no other behaviour changes.",
        alternatives=(
            architecture_runner.Alternative(
                name="Do nothing", attractive="no engineering cost", rejected_because="the condition does not improve"
            ),
        ),
        approach="Implement the change and verify it against the requirement.",
        changes=(
            architecture_runner.PlanChange(n=1, change="Implement the change", paths=("src/app/**",), satisfies="R1"),
        ),
        sequence="Ship the one change.",
        risks=(
            architecture_runner.Risk(risk="regression", first_visible_as="a failing test", response="roll back"),
        ),
        rollback="Revert the change.",
    )


def _implementation_doc(short_name: str) -> implementation_runner.ImplementationInput:
    return implementation_runner.ImplementationInput(
        title=f"Implement {short_name}", plan_change_number=1,
        what_it_does=f"Implements {short_name} per the plan.", satisfies=("R1",), adr_ref="ADR-0001",
        changed_paths=("src/app/change.py",), verified_with="Ran the project's test suite; green.",
        reviewer_focus="The one changed path.", not_in_change="Nothing else.",
    )


def _verification_doc(short_name: str, commit: str, pr_number: int) -> verification_runner.VerificationInput:
    return verification_runner.VerificationInput(
        change=short_name, commit=commit, pull_request_id=f"#{pr_number}",
        test_plan="Unit test against the acceptance condition.",
        workflow_run_id="1", ci_concluded="success", ci_sha=commit,
        coverage=(
            verification_runner.AcceptanceCoverageRow(
                ac="AC-1", requirement="R1", test="test_ac1", asserts_it="Yes", result="pass"
            ),
        ),
        uncovered_notes="None.", defects=(), not_established="Load behaviour was not exercised.",
        reviewer="Quality, Security & Release Reviewer",
        security_verdicts=tuple(
            verification_runner.SecurityVerdict(id=item_id, verdict="pass", note="reviewed")
            for item_id, _ in verification_runner.SECURITY_ITEMS
        ),
    )


def _release_doc(short_name: str, commit: str, pr_number: int) -> release_runner.ReleaseInput:
    return release_runner.ReleaseInput(
        version_or_date="2026-11-06", short_name=short_name, commit=commit, pull_request_id=f"#{pr_number}",
        user_visible_change=f"{short_name} behaves as described in the requirements.",
        rollback="Revert the merge commit.", deployment="Deploys automatically on merge to main.",
        what_to_watch="The success measure for 48 hours after release.",
    )


def _outcomes_doc(short_name: str, commit: str, generated_at: str) -> outcomes_runner.OutcomesInput:
    return outcomes_runner.OutcomesInput(
        short_name=short_name, released_date=generated_at[:10], commit=commit, reported_date=generated_at[:10],
        measures=(
            outcomes_runner.MeasureOutcome(
                id="M1", measure="time spent on the condition", baseline="steady at the current level",
                now="measurably lower", direction_asked="decrease", verdict="moved as asked",
            ),
        ),
        measures_caveat="This is one iteration's reading.",
        process_findings="No unplanned interventions this iteration.",
        data_caveat="Numbers come from the team log.",
        intake_prompt=f"{short_name} was taking too long.",
        intake_ask=f"Fix {short_name}.",
        intake_who="The affected team.",
        prior_iteration="- Previous iteration: this one\n- What shipped: the change above\n- What the measures showed: M1 moved as asked\n- Why this follows from that: the change addresses the measured condition directly",
        constraints="Must not change any external contract.",
        conclusion="proceed",
        conclusion_detail="the condition is evidenced; continue to the next iteration",
    )


def run_lifecycle(
    *,
    target: Path,
    work_item: str,
    port_factory: Callable[[str], OrchestrationPort],
    forge: ForgePort,
    commit: str | None = None,
    pr_number: int = 1,
    short_name: str = "sample change",
    generated_at: str | None = None,
) -> RunReport:
    """Run — or resume — all seven stages for `work_item` against `target`, in declared order.

    `port_factory(stage_id)` is called once per stage this loop actually calls a runner for
    (never for a stage already closed); it returns the `OrchestrationPort` that stage's runner
    is given. Per-stage, not once for the whole run, because the two decision-bearing stages
    (`requirements`, `release`) each need their own adapter behaviour for "has a human answered
    this one yet" — `delivery/cli.py`'s factory is what makes that mean something concrete
    (an answer supplied on the command line, or none).

    `commit` defaults to `default_commit(work_item)` — see its docstring for why that default
    is safe to leave implicit across resuming calls. Raises `ValueError` for a `commit` that is
    not `gates/gate-result.schema.json`'s own shape (lowercase hex, 7-40 characters) — checked
    once, here (via `resolve_commit`), rather than letting a bad value surface only when
    `release` is reached five stages in.

    `forge` is used exactly as `ForgePort` declares it (`get_pr_head_ci_status`, reached only
    through `verification_runner.run`) and nothing else — this loop does not configure, script,
    or otherwise reach into a concrete adapter. A caller whose `forge` needs scripting before a
    real call can succeed (the test-only `FakeForge`, the one adapter with such a method) does
    that itself, before calling this function, which is why `delivery/cli.py` calls
    `resolve_commit` too: to pre-seed its fake forge with the same commit this loop will
    independently resolve (PRO-47 finding 3 — a `FakeForge.script(...)` call used to live here,
    which made `ci-green-on-head` tautological through this command and crashed the moment this
    function was driven with any `ForgePort` that was not `FakeForge`).
    """
    target = target.resolve()
    resolved_commit = resolve_commit(work_item, commit)

    resolved_stages = _resolved_stages(target)
    trail_path = target / TRAIL_REL
    gates_dir = target / GATES_REL
    gen_at = generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

    def call(stage_id: str, port: OrchestrationPort) -> StageOutcome:
        stage = resolved_stages[stage_id]
        gate = stage["gate"]
        common = dict(
            port=port, trail_path=trail_path, work_item=work_item, project_root=target,
            stage=stage, gate=gate, gate_results_dir=gates_dir,
        )
        if stage_id == "discovery":
            return discovery_runner.run(doc=_discovery_doc(short_name), commit=resolved_commit, **common)
        if stage_id == "requirements":
            return requirements_runner.run(doc=_requirements_doc(short_name), commit=resolved_commit, **common)
        if stage_id == "architecture":
            return architecture_runner.run(doc=_architecture_doc(short_name), commit=resolved_commit, **common)
        if stage_id == "implementation":
            return implementation_runner.run(doc=_implementation_doc(short_name), commit=resolved_commit, **common)
        if stage_id == "verification":
            return verification_runner.run(
                doc=_verification_doc(short_name, resolved_commit, pr_number), forge=forge, pr_number=pr_number,
                **common,
            )
        if stage_id == "release":
            return release_runner.run(doc=_release_doc(short_name, resolved_commit, pr_number), **common)
        if stage_id == "outcomes":
            return outcomes_runner.run(doc=_outcomes_doc(short_name, resolved_commit, gen_at), generated_at=gen_at, **common)
        raise AssertionError(f"run: unhandled stage id {stage_id!r}")  # pragma: no cover — STAGE_ORDER is exhaustive

    stage_reports: list[StageReport] = []

    for stage_id in STAGE_ORDER:
        stage = resolved_stages[stage_id]
        if not stage["enabled"]:
            stage_reports.append(StageReport(stage=stage_id, status="disabled"))
            continue

        closed = _closed_stage(_read_events(trail_path), stage_id, work_item)
        if closed is not None:
            prior_outcome, prior_commit = closed
            if not commits_match(prior_commit, resolved_commit):
                raise StageBlockedOnCandidateMismatch(
                    f"stage {stage_id!r} (work item {work_item!r}) was previously closed in the "
                    f"trail for commit {prior_commit!r}, but this run is for commit "
                    f"{resolved_commit!r} — refusing to treat a different candidate's result as "
                    "proof for this one. This check itself writes nothing further — but a stage "
                    "earlier in STAGE_ORDER that was not yet closed when this run started (for "
                    "example, one disabled on a prior invocation and re-enabled since) may "
                    "already have run for real and written its own trail evidence before this "
                    "check was reached; the trail is append-only, so that evidence stands "
                    f"regardless. Run this work item at commit {prior_commit!r} to see its prior "
                    f"result, or re-run it fresh at {resolved_commit!r} under a new --work-item "
                    "(PRO-49, board rejection of PR #22's first round: a completed stage's "
                    "result is bound to the commit it was completed for, never to the work item "
                    "alone)."
                )
            stage_reports.append(StageReport(stage=stage_id, status="already_done", outcome=prior_outcome))
            if prior_outcome not in TERMINAL_OK:
                return RunReport(work_item, resolved_commit, tuple(stage_reports), stop_reason="gate")
            continue

        port = port_factory(stage_id)
        outcome = call(stage_id, port)
        if outcome.status == "paused":
            # One retry, immediately: if `port_factory`'s adapter already resolved an answer
            # (an `--answer` the caller supplied), this is an ordinary resume and completes the
            # stage in the same invocation. If not, this repeats the same `"paused"` result with
            # no new trail events (see the module docstring) and the loop stops below.
            outcome = call(stage_id, port)

        if outcome.status == "paused":
            handle = outcome.decision_handle
            stage_reports.append(
                StageReport(
                    stage=stage_id, status="paused",
                    prompt=handle.prompt if handle else None,
                    options=handle.option_ids if handle else (),
                )
            )
            return RunReport(work_item, resolved_commit, tuple(stage_reports), stop_reason="paused")

        stage_reports.append(StageReport(stage=stage_id, status="exited", outcome=outcome.outcome))
        if outcome.outcome not in TERMINAL_OK:
            return RunReport(work_item, resolved_commit, tuple(stage_reports), stop_reason="gate")

    return RunReport(work_item, resolved_commit, tuple(stage_reports), stop_reason=None)
