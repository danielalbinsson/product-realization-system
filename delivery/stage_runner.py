"""Run one lifecycle stage end to end (PRO-14): entry, work, gate, pause, resume, exit.

Five PRs declared the seven stages in `lifecycle/stages.yaml` and built everything a stage
needs — the port, the trail, the content layer — but nothing called any of it in sequence.
This module is that sequence, and nothing else: it is adapter-agnostic library code that
talks to an `OrchestrationPort` and the evidence trail, the same contract every stage shares,
so a concrete stage ("run the requirements stage") is this generic machinery plus two small
caller-supplied functions — produce the declared artifacts, and judge the gate's criteria —
rather than its own bespoke entry/exit/pause/resume implementation.

`tools/check_containment.py` enforces that this module may depend on `delivery.orchestration
.port` and nothing under `adapters/` (ADR-0002); it is exercised against `FakeAdapter` in
`tools/test_stage_runner.py`, imported there the same way the rest of the port's contract
suite does.

## Every run, every time

    stage.entered -> [produce_artifacts] -> artifact.produced (per artifact)
        -> [evaluate_gate] -> gate.evaluated
        -> if the stage declares a required human_decision: open it and return paused
        -> else: stage.exited

Resuming a paused stage is **re-entry**, not a held call: a later invocation of `run_stage`
with the same `trail_path` and `work_item` finds the open decision via `pending_decisions()`
and either gets `None` back (still paused) or the answer, and only then records
`stage.exited`. There is no runner state anywhere but the trail (ADR-0002 amendment).

## The three states a run starts in

`classify_stage` tells `run_stage` which of these it is looking at, by scanning the trail —
not by being told, and not by remembering a previous call, because the process that resumes a
stage is routinely not the process that opened it:

| state             | trail shows                                              | `run_stage` does          |
|-------------------|-----------------------------------------------------------|----------------------------|
| `fresh`           | no open `stage.entered` for this stage                    | runs it from the top       |
| `paused_on_human` | an open `stage.entered` and a pending decision for it      | resumes the decision       |
| `paused_on_other` | an open `stage.entered`, no pending decision for it         | refused — see below        |

`paused_on_other` is deliberately not resumed automatically. A `stage.entered` with nothing
pending is ambiguous on its evidence alone — a crashed run, a run that is still mid-flight in
another process this run cannot see, or a stage whose body does nothing a decision could ever
make pending — and guessing which gets the guess wrong exactly as often as it matters. This
runner refuses with `StageBlockedOnUnknownState` rather than silently re-entering (which could
duplicate the stage's work against a run that is still in flight) or silently treating it as
done (which would exit a stage that never produced anything). An operator reads the trail at
the named stage and decides; that decision is not this module's to make.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from delivery import gates as gates_mod
from delivery.orchestration.port import (
    CorruptEvidenceTrail,
    DecisionHandle,
    DecisionOption,
    OrchestrationPort,
    pending_decisions,
)

__all__ = [
    "ArtifactSpec",
    "CriterionVerdict",
    "DecisionRequest",
    "MIN_COMMIT_PREFIX_LEN",
    "StageBlockedOnCandidateMismatch",
    "StageBlockedOnUnknownState",
    "StageOutcome",
    "classify_stage",
    "commits_match",
    "describe_recorded_commit",
    "last_recorded_commit",
    "run_stage",
]


class StageBlockedOnUnknownState(RuntimeError):
    """An open `stage.entered` exists for this stage with no pending human decision.

    See the module docstring's `paused_on_other` row for why this is refused rather than
    guessed at. The message names the stage and the trail so an operator has exactly what
    they need to go look.
    """


class StageBlockedOnCandidateMismatch(RuntimeError):
    """A resuming call names a `request_key`, or a `commit`, that does not match the pending
    decision found on the trail (PRO-38 follow-up, board review of PR #20; PRO-49, board
    rejection of PR #22's first round).

    `classify_stage` finds `paused_on_human` by stage id and work item alone — it has no notion
    of *which attempt* is pending, only that one is. That is fine as long as the candidate being
    resumed is the same one that opened the pending decision. It stops being fine the moment the
    candidate changes while the decision is still open: `requirements`'s digest-of-artifacts key
    and `release`'s commit-only key both change when their underlying artifact does, by design
    (`policies/human-decisions.yaml`), specifically so a reworked attempt gets its own card. A
    resume that ignores the caller's current `request_key` and blindly answers whatever handle
    `pending_decisions()` happens to return defeats that: an approval already sitting on the
    trail for the *old* candidate gets silently credited to the *new* one the moment it answers,
    because nothing ever compared the two. For `release` that is exactly ADR-0005's one
    unconditional guarantee broken — a reworked release at a different commit resolving to an
    earlier commit's approval — without a single bad `request_key` ever being minted; the keys
    were right, the resume just never looked at them.

    So a resuming call that supplies a `decision` is making a claim about which attempt it is
    for, and `run_stage` now holds it to that claim: a `request_key` that does not match the
    pending handle's is refused here rather than silently resolved against the wrong one. The
    fix is the same shape as `paused_on_other` — refuse and name what an operator needs to look
    at, not guess which of two candidates the human meant to answer. The pending decision for
    the old candidate still needs an answer (or to be superseded by an operator); this module
    does not invent a way to withdraw it, because the port has no such operation (ADR-0002) and
    inventing one is not this fix's job. A caller resuming the *same* candidate — the ordinary,
    intended retry — is unaffected: its `request_key` matches the handle it is about to resume,
    by construction, and `decision` remains optional on resume precisely for callers with no
    candidate identity to assert (see `run_stage`'s docstring).

    `request_key` is not always a reliable proxy for "which candidate", though — PRO-49 is the
    case that proves it. `requirements`'s `approve-measures` key is a digest of its rendered
    artifacts, not of the commit; a resuming call for a *different* commit but *identical*
    content (the common case in this codebase's own demos, where nothing about the rendered
    requirements varies with the commit) supplies the same `request_key` both times and the
    check above never fires. So `run_stage` also compares `commit`, independently, against the
    commit recorded on this attempt's own `gate.evaluated` event — the same field
    `prior-gates-passed-on-commit` already trusts at `release` — and raises this same exception
    when they disagree, before `port.resume_human_decision` is ever called (so a rejected resume
    writes nothing, the same guarantee the request_key check already gave). The two checks are
    deliberately independent: a stage whose `request_key` happens to be commit-free is still
    caught by the commit check, and a stage whose `request_key` does encode the commit is caught
    twice, which costs nothing and is the point (ADR-0005's own "redundancy is the point").
    """


@dataclass(frozen=True)
class ArtifactSpec:
    """One artifact a stage produced. `path` is repo-relative, per the evidence schema."""

    kind: str
    path: str
    digest: str | None = None

    def to_event_artifact(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"kind": self.kind, "path": self.path}
        if self.digest is not None:
            payload["digest"] = self.digest
        return payload


@dataclass(frozen=True)
class CriterionVerdict:
    """One criterion's verdict, in the shape `gates/gate-result.schema.json` requires.

    Producing this is the caller's judgement to make — a real role prompt's agent_judgement
    or a human's — not this runner's. The runner only rolls verdicts up and records them; see
    the module docstring for why that split is where it is.
    """

    id: str
    verdict: str
    note: str | None = None
    evidence: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"id": self.id, "verdict": self.verdict}
        if self.note:
            payload["note"] = self.note
        if self.evidence:
            payload["evidence"] = list(self.evidence)
        return payload


@dataclass(frozen=True)
class DecisionRequest:
    """What `run_stage` needs to open this stage's required human decision.

    `request_key` is the caller's to choose (ADR-0002, PRO-18) — `policies/human-decisions.yaml`
    carries the shape for each stage decision, and this runner does not invent one, because
    only the caller knows whether a given call is a retry of the same attempt or a new one.
    """

    request_key: str
    prompt: str
    options: tuple[DecisionOption, ...]


@dataclass(frozen=True)
class StageOutcome:
    """What a single `run_stage` call did. `status` is `"paused"` or `"exited"`."""

    status: str
    stage: str
    outcome: str | None = None
    reason: str | None = None
    decision_handle: DecisionHandle | None = None
    artifacts: tuple[ArtifactSpec, ...] = ()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _read_trail_events(trail_path: Path) -> list[dict[str, Any]]:
    """Every event in `trail_path`, in order. Raises `CorruptEvidenceTrail` on a bad line.

    Reuses the port's own exception type rather than inventing a second one: a line this
    function cannot parse is exactly the situation `CorruptEvidenceTrail` exists to name, and
    `classify_stage` has the same reason the port's decision scans do for refusing to guess
    past it — a stage this function cannot read the history of is not one it can honestly
    classify as fresh, paused, or anything else.
    """
    if not trail_path.exists():
        return []
    events: list[dict[str, Any]] = []
    for lineno, line in enumerate(trail_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise CorruptEvidenceTrail(
                f"{trail_path}: line {lineno} is not valid JSON ({exc}) — cannot tell whether "
                "any stage recorded at or after this line is open, closed, or never started"
            ) from exc
    return events


def classify_stage(trail_path: Path, stage_id: str, *, work_item: str | None = None) -> str:
    """`"fresh"`, `"paused_on_human"`, or `"paused_on_other"` — see the module docstring.

    A stage is open when its last `stage.entered`/`stage.exited` pair in the trail is an
    unmatched `entered` — mirrors `tools/validate.py`'s `evidence_problems`, which is the
    existing, tested definition of "open" this runner must agree with rather than invent a
    second one next to. `work_item`, if given, additionally scopes which `stage.entered`
    events count — two work items are two independent runs of the same stage id and must not
    be read as one one still open because of the other.
    """
    open_ = False
    for event in _read_trail_events(trail_path):
        if event.get("stage") != stage_id:
            continue
        if work_item is not None and event.get("work_item") not in (None, work_item):
            continue
        etype = event.get("type")
        if etype == "stage.entered":
            open_ = True
        elif etype == "stage.exited":
            open_ = False
    if not open_:
        return "fresh"
    pending = [
        h
        for h in pending_decisions(trail_path)
        if h.stage == stage_id and (work_item is None or h.work_item == work_item)
    ]
    return "paused_on_human" if pending else "paused_on_other"


def _last_gate_outcome(trail_path: Path, stage_id: str, gate_id: str) -> str | None:
    """The most recent `gate.evaluated` outcome recorded for this stage and gate, if any.

    Unlike `pending_decisions`/`recorded_request`, this is not one of the decision-identity
    scans `CorruptEvidenceTrail` exists to make every caller of stop cold for (PRO-19 finding
    2) — a resume that cannot re-read its own gate outcome has a clear, visible failure mode
    (it raises, same as `_read_trail_events` does on a bad line) rather than a silent
    wrong-answer one, since nothing here could mistake "unreadable" for "passed".
    """
    outcome: str | None = None
    for event in _read_trail_events(trail_path):
        if event.get("type") == "gate.evaluated" and event.get("stage") == stage_id and event.get("gate") == gate_id:
            outcome = event.get("outcome")
    return outcome


def last_recorded_commit(trail_path: Path, stage_id: str, work_item: str) -> str | None:
    """The `commit` stamped on the most recent `gate.evaluated` recorded for this stage and
    work item, or `None` if none was ever recorded — a caller that never passed `commit` when
    this attempt opened, or a trail predating commit stamping entirely.

    Scoped by `work_item`, unlike `_last_gate_outcome` (an existing gap this fix does not touch):
    two work items pausing the same stage id at different commits must never be read as one
    answering the other's question (PRO-49).

    Public, not private (PRO-51, fix round 4 on PR #22): `delivery/cli.py`'s
    `_make_port_factory` needs this exact fact — what commit a pending decision was opened
    against — to commit-bind its own eager-answer write, the same way `run_stage`'s own
    `paused_on_human` branch already does below. Promoted rather than reached into from outside
    this module as a private name, so the one definition of "what commit is this pending
    decision for" has one public home instead of two readings of the same trail.
    """
    commit: str | None = None
    for event in _read_trail_events(trail_path):
        if (
            event.get("type") == "gate.evaluated"
            and event.get("stage") == stage_id
            and event.get("work_item") == work_item
        ):
            commit = event.get("commit")
    return commit


def describe_recorded_commit(commit: str | None) -> str:
    """Readable prose for a `last_recorded_commit`-style result, for every message that names
    one (PRO-51 R2): `f"commit {commit!r}"` for a real commit, and a sentence explaining the
    absence — never a bare `{None!r}` leaking into a refusal a human or CI log has to read.
    `None` here always means the same thing wherever it is checked: a `stage.exited` or
    `gate.evaluated` written before commit stamping existed, or by a caller that never passed
    one — not "unknown" in any other sense.
    """
    if commit is None:
        return (
            "no recorded commit (a trail predating commit stamping, or an attempt whose "
            "gate.evaluated never recorded one)"
        )
    return f"commit {commit!r}"


#: The floor `_COMMIT_RE` (`delivery/run.py`) already enforces on every commit this codebase
#: accepts from a caller (7-40 lowercase hex characters) — shared here so `commits_match`'s own
#: "too short to be unambiguous" floor can never drift from the format check that lets a short
#: value through in the first place.
MIN_COMMIT_PREFIX_LEN = 7


def commits_match(a: str | None, b: str | None) -> bool:
    """Whether `a` and `b` name the same candidate commit (PRO-55, round 5 on PR #22).

    `None` matches nothing, not even another `None`: an absent commit means "not provably the
    same candidate" everywhere it is checked (`describe_recorded_commit`'s own docstring), never
    a wildcard. Otherwise this lowercases both and compares by prefix, not by `==`: `_COMMIT_RE`
    accepts anything from `MIN_COMMIT_PREFIX_LEN` to 40 hex characters, so a caller-supplied
    short commit (`--commit 19ba720`) and a full 40-character SHA recorded on the trail can both
    be valid, honest names for the same candidate, and plain string equality refused that pair
    even though git itself would call them a match — the bug this module's own commit check and
    `delivery/run.py`'s `_closed_stage` check used to share, each with its own `==`.

    Raises `ValueError`, rather than guessing, when either non-`None` value is shorter than
    `MIN_COMMIT_PREFIX_LEN`: a prefix that short is not unique enough to stand for one specific
    commit, so this never silently decides a match (or a mismatch) from one. In practice this
    only fires against a trail whose recorded commit is itself malformed — `resolve_commit`
    already enforces the floor on every value a caller supplies before it ever reaches here.
    """
    if a is None or b is None:
        return False
    a, b = a.lower(), b.lower()
    if len(a) < MIN_COMMIT_PREFIX_LEN or len(b) < MIN_COMMIT_PREFIX_LEN:
        raise ValueError(
            f"commit comparison: {a!r} and {b!r} must each be at least "
            f"{MIN_COMMIT_PREFIX_LEN} hex characters long — refusing to guess a match from an "
            "ambiguous-length prefix"
        )
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    return longer.startswith(shorter)


def _write_gate_result(
    *,
    gate_results_dir: Path,
    stage_id: str,
    gate: dict[str, Any],
    verdicts: Sequence[CriterionVerdict],
    outcome: str,
    commit: str | None = None,
) -> tuple[Path, str]:
    """Write one gate evaluation's result. Returns `(path, digest)` for the `gate.evaluated`
    event to carry (`gates/gate-result.schema.json`: "referenced by digest from the
    gate.evaluated event").

    Named by the digest of what gets written, not by `{stage}-{gate}.json` alone: a rejected
    human decision sends the stage back through `run_stage` from the top (rework), which
    evaluates the same gate again, and a fixed name made the second evaluation silently
    overwrite the first — destroying the exact result the first `gate.evaluated` event had
    already pointed a future reader at. Content-addressing means two evaluations with
    different verdicts are two files, so a digest recorded on the trail keeps resolving to
    the bytes it was computed from no matter what runs afterwards; two evaluations with
    identical content collapsing onto the same file is correct, not a collision, since there
    is nothing to tell them apart.
    """
    gate_results_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "gate": gate["id"],
        "stage": stage_id,
        "at": _now(),
        "blocking": gate["blocking"],
        "outcome": outcome,
        "criteria": [v.to_dict() for v in verdicts],
    }
    if commit is not None:
        payload["commit"] = commit
    body = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    path = gate_results_dir / f"{stage_id}-{gate['id']}-{digest[:16]}.json"
    path.write_text(body, encoding="utf-8")
    return path, digest


def run_stage(
    *,
    port: OrchestrationPort,
    trail_path: Path,
    work_item: str,
    stage_id: str,
    gate: dict[str, Any],
    human_decision: dict[str, Any] | None,
    produce_artifacts: Callable[[], Sequence[ArtifactSpec]],
    evaluate_gate: Callable[[Sequence[ArtifactSpec]], Sequence[CriterionVerdict]],
    decision: DecisionRequest | None = None,
    gate_results_dir: Path | None = None,
    actor: dict[str, Any] | None = None,
    commit: str | None = None,
) -> StageOutcome:
    """Run — or resume — one stage. See the module docstring for the full sequence.

    `gate` is the stage's **effective** gate (`delivery.stages.effective_gate`,
    criteria inlined from the gate's spec file) — never the core's gate declaration read on
    its own, for the same reason `delivery/gates.py` takes `blocking` as a parameter rather
    than reading it off the gate file: whether this gate blocks is a project's call
    (ADR-0001), and rolling verdicts up against the wrong policy produces an outcome that
    disagrees with what `tools/validate.py` will accept for this project.

    `human_decision` is the stage's `human_decision` field from `lifecycle/stages.yaml`
    (`None`, or a mapping with `required`). When it requires one, `decision` must be supplied
    on the **first** call (the one that opens it) with a `request_key` naming this attempt
    (ADR-0002, PRO-18); it is not required on a resuming call, which otherwise resolves purely
    from the trail. Passing the **same** `request_key` into a resuming call is harmless —
    `open_human_decision` treats a repeated key as the retry it is — but is unnecessary.

    Passing a **different** `request_key` into a resuming call is not harmless, and is no
    longer silently accepted: it means the candidate changed while a decision for the old one
    is still pending, and resuming would otherwise answer the new call with whatever the old
    attempt's decision resolves to — an earlier candidate's approval consumed by a changed one.
    See `StageBlockedOnCandidateMismatch`, which this raises instead.

    Raises `StageBlockedOnUnknownState` for `paused_on_other`, `StageBlockedOnCandidateMismatch`
    for a resuming call whose `request_key` does not match the pending decision, and
    `CorruptEvidenceTrail` for an unreadable trail line; all three propagate rather than being
    caught into a status, because all three are exactly the cases this runner must not guess
    its way past (see the module docstring and `_read_trail_events`).

    `commit`, if given, is stamped onto the `gate.evaluated` **and** `stage.exited` events this
    call records on a fresh run (never on a resume, which records no new `gate.evaluated`, but
    does record `stage.exited` — stamped with this call's `commit`, so a later `stage.exited`
    reader has the same provenance a `gate.evaluated` reader already did). It stays optional
    here, generically, because this is library code any project's lifecycle could drive and
    nothing here should force a stage to have an opinion about commits — but as of S2 continued
    (PRO-38), every one of the core's seven runners does pass it: `discovery`, `requirements`,
    `architecture`, `implementation` and `verification` thread through the caller-asserted
    candidate commit for their work item, and `release` always has
    (`docs/adr/0008-candidate-commit-identity.md`). Recording it directly on the trail, rather
    than only in a document, is what lets a later reader (`delivery/runners/release.py`'s own
    `prior-gates-passed-on-commit`, `delivery/run.py`'s completed-stage reuse check, or a future
    one) check a gate's commit against the trail rather than trust a caller's prose.

    On a resuming call, a `commit` that disagrees with the one recorded on this attempt's own
    `gate.evaluated` is refused the same way a mismatched `request_key` is (PRO-49, board
    rejection of PR #22's first round) — see `StageBlockedOnCandidateMismatch`, whose docstring
    explains why `request_key` alone is not always enough to catch this.
    """
    state = classify_stage(trail_path, stage_id, work_item=work_item)

    if state == "paused_on_other":
        raise StageBlockedOnUnknownState(
            f"stage {stage_id!r} (work item {work_item!r}) has an open stage.entered in "
            f"{trail_path} with no pending human decision — it may have crashed, or be "
            "mid-flight in another process this run cannot see. Not resuming automatically; "
            "an operator must inspect the trail at this stage before it runs again."
        )

    if state == "paused_on_human":
        handles = [
            h
            for h in pending_decisions(trail_path)
            if h.stage == stage_id and h.work_item == work_item
        ]
        handle = handles[0]
        if decision is not None and decision.request_key != handle.request_key:
            raise StageBlockedOnCandidateMismatch(
                f"stage {stage_id!r} (work item {work_item!r}) has a pending human decision "
                f"opened for request_key {handle.request_key!r}, but this call supplied "
                f"request_key {decision.request_key!r} — the candidate changed while that "
                "decision was still open. Resolve the pending decision (have it answered, or "
                "have an operator inspect the trail and supersede it) before resuming with a "
                "different candidate; this runner will not let a changed candidate consume an "
                "earlier candidate's answer (ADR-0005, see StageBlockedOnCandidateMismatch)."
            )
        if commit is not None:
            recorded_commit = last_recorded_commit(trail_path, stage_id, work_item)
            if not commits_match(recorded_commit, commit):
                raise StageBlockedOnCandidateMismatch(
                    f"stage {stage_id!r} (work item {work_item!r}) has a pending human decision "
                    f"opened against {describe_recorded_commit(recorded_commit)}, but this call "
                    f"supplied commit {commit!r} — the candidate changed while that decision was still open. "
                    "Resolve the pending decision (have it answered, or have an operator inspect "
                    "the trail and supersede it) before resuming with a different candidate; this "
                    "runner will not let a changed candidate consume an earlier candidate's "
                    "answer (ADR-0005, PRO-49, see StageBlockedOnCandidateMismatch). This check "
                    "is independent of the request_key check above because not every stage's "
                    "request_key varies with the commit."
                )
        answer = port.resume_human_decision(handle)
        if answer is None:
            return StageOutcome(status="paused", stage=stage_id, reason="awaiting_human_decision", decision_handle=handle)

        gate_outcome = _last_gate_outcome(trail_path, stage_id, gate["id"])
        if answer.option_id == "reject":
            port.record_evidence(
                {
                    "type": "rework.started",
                    "stage": stage_id,
                    "work_item": work_item,
                    "reason": f"decision:{handle.request_key.split(':', 1)[0]} — rejected"
                    + (f": {answer.reason}" if answer.reason else " (no reason given)"),
                }
            )
            exit_outcome = "fail"
        else:
            exit_outcome = gate_outcome or "blocked"

        exit_event: dict[str, Any] = {
            "type": "stage.exited", "stage": stage_id, "work_item": work_item, "outcome": exit_outcome,
        }
        if commit is not None:
            exit_event["commit"] = commit
        port.record_evidence(exit_event)
        return StageOutcome(status="exited", stage=stage_id, outcome=exit_outcome)

    # state == "fresh"
    # lifecycle/stages.yaml spells "no decision" as the bare YAML scalar `none`, which parses
    # to the string "none", not a null — tools/validate.py's own human_decision_problems
    # already treats exactly this shape as "no decision" (see its `continue  # "none"` branch);
    # this mirrors that rather than introducing a second reading of the same field.
    requires_decision = isinstance(human_decision, dict) and bool(human_decision.get("required"))
    if requires_decision and decision is None:
        raise ValueError(
            f"run_stage: stage {stage_id!r} declares a required human_decision but no "
            "DecisionRequest was supplied for this fresh run"
        )
    if requires_decision:
        assert decision is not None  # guarded above
        # Checked here, before anything is recorded, not left for `open_human_decision` to
        # catch later: that call is the last step of this branch, after stage.entered and
        # every artifact.produced and gate.evaluated event are already written. A request_key,
        # prompt, or options list that port.open_human_decision would refuse anyway must fail
        # here instead — otherwise this run leaves an open stage.entered with no decision ever
        # opened against it, which is exactly the ambiguous paused_on_other state this module
        # refuses to resume automatically. Failing before the first write means a bad
        # DecisionRequest costs nothing to retry; failing after it would require an operator to
        # go clean up a half-entered stage by hand.
        if not decision.request_key or not decision.request_key.strip():
            raise ValueError(f"run_stage: stage {stage_id!r} decision.request_key is required")
        if not decision.prompt or not decision.prompt.strip():
            raise ValueError(f"run_stage: stage {stage_id!r} decision.prompt is required")
        if not decision.options:
            raise ValueError(f"run_stage: stage {stage_id!r} decision.options must not be empty")

    port.record_evidence(
        {"type": "stage.entered", "stage": stage_id, "work_item": work_item, "actor": actor or {"kind": "agent"}}
    )

    artifacts = tuple(produce_artifacts())
    for artifact in artifacts:
        port.record_evidence(
            {
                "type": "artifact.produced",
                "stage": stage_id,
                "work_item": work_item,
                "artifact": artifact.to_event_artifact(),
            }
        )

    verdicts = tuple(evaluate_gate(artifacts))
    outcome = gates_mod.roll_up([v.verdict for v in verdicts], gate["blocking"])
    gate_event: dict[str, Any] = {
        "type": "gate.evaluated",
        "stage": stage_id,
        "work_item": work_item,
        "gate": gate["id"],
        "outcome": outcome,
    }
    if commit is not None:
        gate_event["commit"] = commit
    if gate_results_dir is not None:
        result_path, result_digest = _write_gate_result(
            gate_results_dir=gate_results_dir, stage_id=stage_id, gate=gate, verdicts=verdicts, outcome=outcome,
            commit=commit,
        )
        # Reuses the schema's existing generic `artifact` field (kind/path/digest) rather than
        # adding a new one: `gate.evaluated` is a fixed M0 event type (ADR-0003) and `artifact`
        # is already legal on any event, so this is the one way to link a result without a
        # schema revision. Same shape `core.override_used` already uses for the same reason —
        # a digest on the trail that still resolves to real bytes after other evaluations land.
        gate_event["artifact"] = {"kind": "gate-result", "path": str(result_path), "digest": result_digest}
    port.record_evidence(gate_event)

    if requires_decision:
        assert decision is not None  # guarded above
        handle = port.open_human_decision(
            request_key=decision.request_key,
            prompt=decision.prompt,
            options=list(decision.options),
            work_item=work_item,
            stage=stage_id,
        )
        return StageOutcome(
            status="paused", stage=stage_id, reason="awaiting_human_decision", decision_handle=handle, artifacts=artifacts
        )

    exit_event: dict[str, Any] = {"type": "stage.exited", "stage": stage_id, "work_item": work_item, "outcome": outcome}
    if commit is not None:
        exit_event["commit"] = commit
    port.record_evidence(exit_event)
    return StageOutcome(status="exited", stage=stage_id, outcome=outcome, artifacts=artifacts)
