"""The orchestration port (ADR-0002): exactly four operations, and no more.

| Operation                | Contract                                                             |
|---------------------------|-----------------------------------------------------------------------|
| `create_work_item`        | create a unit of work with a parent, return a stable id              |
| `request_human_decision`  | **two-phase.** `open_human_decision` puts a decision in front of a    |
|                           | human and returns a durable handle without blocking;                 |
|                           | `resume_human_decision` returns the answer, or `None` if still open  |
| `record_evidence`         | append an event to the evidence trail (ADR-0003)                     |
| `report_cost`             | attach a cost sample to the current work item                        |

`request_human_decision` was a single blocking call until M1-10 (ADR-0002, *Amendment*). It
is two phases because the platforms behind it do not keep a call stack alive while a human
thinks: a Paperclip agent runs in short heartbeats, and the answer arrives by waking a
*later run*, not by a function call returning. A handle that only exists in one process's
memory cannot be resumed by the process that is actually given the answer, so the handle is
written to the evidence trail and `pending_decisions()` reads it back.

## Decision-attempt identity: `request_key` (PRO-18)

Two-phase decisions made a question that the single blocking call never had to answer: when a
later run calls `open_human_decision` again, is it *retrying the attempt already in flight*,
or *opening a new one*? The caller is the only thing that knows, and until PRO-18 the caller
was never asked — identity was inferred from the question's wording, by hashing the prompt
and option ids into the platform's idempotency key. That inference is wrong in both
directions, and both directions were reproduced before this was written:

- **Retry looked new.** A retry got the same platform decision back (the platform deduped on
  the content hash) and recorded a *second* `human.decision_requested` for it. One decision,
  two request events — which `tools/validate.py` rejects outright as a reused decision id, so
  an ordinary retry produced an invalid evidence trail.
- **A new attempt looked like a retry.** `approve-release` asks the same words every time.
  After a rejection and rework, the release manager opening a fresh approval got the *old,
  already-answered* decision back, and `resume_human_decision` returned the previous
  approval immediately. A changed release shipped on an approval nobody gave it.

So identity is now explicit and durable: every `open_human_decision` takes a **`request_key`**
naming the decision *attempt*, it travels through the adapter to the platform's idempotency
key, and it is written into the trail on the handle. The key is what makes both halves true at
once, and neither is derivable from the wording:

- same key → same attempt → one handle, one `human.decision_requested`, however many runs
  retry it;
- different key → different attempt → a new decision the human must answer again, however
  identical the words.

Choosing it is the caller's job and belongs with the caller's own notion of an attempt — for
`approve-release` that is the commit being released plus the rework cycle, not the sentence
put to the human. `policies/human-decisions.yaml` carries that guidance per decision point.

Two of these are genuinely platform-specific and stay abstract: creating a work item and
putting a decision in front of a human both require reaching an actual orchestration
platform. The other two are not — `record_evidence`'s storage is JSONL in the target repo
for every adapter, always (ADR-0003), and `report_cost` is nothing more than recording a
`cost.sampled` event against the current work item. Making those two concrete here, rather
than abstract methods each adapter re-implements, is what keeps "every adapter writes to the
trail" true by construction instead of by convention: an adapter cannot forget to call
`evidence.append`, because it never gets the chance to skip it.

Nothing in this module imports an adapter. `tools/check_containment.py` enforces that no code
outside `adapters/` imports one either (ADR-0002) — this port is the only thing lifecycle
definitions, role prompts, gates, and templates may depend on.
"""

from __future__ import annotations

import json
import sys
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterator, Sequence

from delivery import evidence as evidence_mod

CORE_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(CORE_ROOT / "tools"))
from validate import is_rfc3339, load_schema  # noqa: E402 — reuse the core's own validation (PRO-26):
# tools/validate.py already owns schema loading, and delivery/cli.py and delivery/ledger.py
# already reach it the same way, so this is the established shape of the dependency rather
# than a new one. `tools/check_containment.py` only polices access to adapters/ and the
# platform (ADR-0002); it has no opinion on delivery/ reading tools/, and continues to pass
# with this import in place.


@lru_cache(maxsize=1)
def _event_validator():
    """The evidence event schema, loaded once per process (PRO-26).

    `record_evidence` is on the hot path for every event a stage runner emits, so re-reading
    and re-checking evidence/schema/event.schema.json from disk on every call — what
    `load_schema` does unconditionally — would make every event cost a file read and a
    meta-schema check it does not need past the first.
    """
    return load_schema("evidence/schema/event.schema.json")


class InvalidEvidenceEvent(ValueError):
    """Raised when an event fails the schema or its RFC 3339 timestamp check.

    Raised before `evidence_mod.append` is ever called, so the event never reaches the trail
    (PRO-26). The trail is append-only (ADR-0003): once a bad event is written, it cannot be
    removed, only superseded by a second event nothing knows is a correction. Catching the
    defect here costs the caller a traceback instead.
    """


class CorruptEvidenceTrail(RuntimeError):
    """Raised when a line in the evidence trail cannot be parsed as JSON (PRO-19 finding 2).

    Every scan a decision call depends on — `pending_decisions`, `recorded_request`, and
    `_decision_already_answered` — raises this on the first unreadable line rather than
    skipping it, because skipping is the wrong fix here specifically even though
    `tools/validate.py`'s `evidence_problems` does exactly that and gets away with it.
    `validate.py` is an audit: it reports every problem it can find and keeps going, which is
    the right behaviour for a tool whose job is to list what is wrong. This code instead
    answers "has a human been asked?" and "did they answer?", and skipping a damaged
    `human.decision_requested` line would make a retry look new (opening a duplicate decision)
    while skipping a damaged `human.decision_answered` line would make an answered decision
    look pending (asking again) — both are the silent-wrong-answer failure this whole area of
    the port exists to prevent, and both would leave a trail that still validates clean.

    So a line that cannot be read must never be reported as "no such attempt" or "not yet
    answered" — it must stop the call cold with something an operator can act on: which trail,
    which line. `tools/validate.py` is the tool to reach for next, to find every other problem
    the trail might have.
    """


def _read_trail_lines(trail_path: Path) -> Iterator[dict[str, Any]]:
    """Yield every non-blank line of `trail_path`, parsed as JSON, in order.

    Raises `CorruptEvidenceTrail` naming the trail and the 1-indexed line number on the first
    line that is not valid JSON, instead of skipping it — see `CorruptEvidenceTrail` for why a
    decision scan cannot afford the lenient behaviour `tools/validate.py` uses.
    """
    for lineno, line in enumerate(trail_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            yield json.loads(line)
        except json.JSONDecodeError as exc:
            raise CorruptEvidenceTrail(
                f"{trail_path}: line {lineno} is not valid JSON ({exc}) — the evidence trail "
                "cannot be scanned past this point, so whether any decision recorded at or "
                "after this line was requested or has an answer is unknowable from here, and "
                "must not be read as a clean no-such-attempt or still-pending result. Fix or "
                "remove the line before retrying; tools/validate.py can help locate every "
                "problem in the trail, not just this one."
            ) from exc


class BlockingNotSupported(RuntimeError):
    """Raised when `await_human_decision` is called on an adapter that cannot block.

    Not a convenience error. The whole point of the M1-10 amendment is that an adapter whose
    platform answers on a later run must not pretend to block, so the blocking helper is
    refused rather than quietly degraded into a sleep loop — which is exactly what the
    Paperclip adapter used to do.
    """


@dataclass(frozen=True)
class DecisionOption:
    """One choice offered to the human in `open_human_decision`."""

    id: str
    label: str


@dataclass(frozen=True)
class HumanDecision:
    """The human's answer. `option_id` is always one of the ids offered."""

    option_id: str
    responder: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class DecisionHandle:
    """A decision that has been opened and may not be answered yet.

    This is the thing that makes the two-phase split real rather than cosmetic. It carries
    everything `resume_human_decision` needs — including the option ids, so a resuming
    process can validate the answer without having to re-state the question — and it round
    trips through the evidence trail, so the process that resumes a decision need not be the
    process that opened it.

    `request_key` is the attempt's identity and `id` is the platform's: the key is chosen by
    the caller before anything exists on the platform, the id is what the platform called the
    thing it created. Keeping both on the handle is what lets a later run recognise its own
    retry — it knows its key, it does not yet know the id (PRO-18).
    """

    id: str
    prompt: str
    option_ids: tuple[str, ...]
    request_key: str
    work_item: str | None = None
    stage: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id,
            "prompt": self.prompt,
            "options": list(self.option_ids),
            "request_key": self.request_key,
        }
        if self.work_item is not None:
            payload["work_item"] = self.work_item
        if self.stage is not None:
            payload["stage"] = self.stage
        return payload

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "DecisionHandle":
        missing = [k for k in ("id", "prompt", "options", "request_key") if k not in raw]
        if missing:
            raise ValueError(f"DecisionHandle.from_dict: missing {', '.join(missing)}")
        return cls(
            id=str(raw["id"]),
            prompt=str(raw["prompt"]),
            option_ids=tuple(str(o) for o in raw["options"]),
            request_key=str(raw["request_key"]),
            work_item=raw.get("work_item"),
            stage=raw.get("stage"),
        )


def pending_decisions(trail_path: Path) -> list[DecisionHandle]:
    """Every decision in the trail that was opened and has not been answered.

    A stage runner that paused on a human decision resumes by reading this, not by holding a
    handle in memory it no longer has. Order is the order they were opened.

    Raises `CorruptEvidenceTrail` if a line cannot be parsed — see that class's docstring for
    why this does not skip the line and carry on (PRO-19 finding 2).
    """
    if not trail_path.exists():
        return []
    opened: dict[str, DecisionHandle] = {}
    answered: set[str] = set()
    for event in _read_trail_lines(trail_path):
        decision = event.get("decision") or {}
        decision_id = decision.get("id")
        if not decision_id:
            continue
        if event.get("type") == "human.decision_requested":
            opened.setdefault(str(decision_id), DecisionHandle.from_dict(decision))
        elif event.get("type") == "human.decision_answered":
            answered.add(str(decision_id))
    return [handle for decision_id, handle in opened.items() if decision_id not in answered]


def recorded_request(trail_path: Path, request_key: str) -> DecisionHandle | None:
    """The handle already recorded for `request_key`, or `None` if this attempt is new.

    The trail is the only durable record of which attempts exist, so this — not an in-process
    cache — is what tells a later run whether it is retrying or starting something. Answered
    attempts are included deliberately: a retry of an answered attempt must still resolve to
    the same handle, and the `None` case has to mean "never opened" rather than "opened and
    since settled", or every rediscovered retry would open a duplicate (PRO-18).

    Raises `CorruptEvidenceTrail` if a line cannot be parsed, rather than returning `None` —
    `None` means "never opened", and a line this call cannot read is not evidence of that
    (PRO-19 finding 2).
    """
    if not trail_path.exists():
        return None
    for event in _read_trail_lines(trail_path):
        if event.get("type") != "human.decision_requested":
            continue
        decision = event.get("decision") or {}
        if str(decision.get("request_key")) == str(request_key):
            return DecisionHandle.from_dict(decision)
    return None


class OrchestrationPort(ABC):
    """Base class for every orchestration adapter. Four operations, one of them two-phase;
    no fifth operation without a new ADR entry (ADR-0002). Subclasses implement
    `_do_create_work_item`, `_do_open_human_decision` and `_do_resume_human_decision`;
    `record_evidence` and `report_cost` are final here.
    """

    #: Short, stable identifier for this adapter. Used as `cost.source` in evidence events
    #: and nowhere else — it is not a config value and must not be read from one (ADR-0004).
    name: str

    #: Whether this adapter can honestly hold a call open until a human answers. False by
    #: default, because the default should be the honest one: most platforms, including
    #: Paperclip, answer on a later run. A subclass sets this True only if waiting inside one
    #: process is how its platform actually works (the in-memory fake, and an interactive CLI
    #: adapter with a person at the keyboard). `await_human_decision` refuses to run when it
    #: is False. Declared as a class attribute, not the public name below — see
    #: `supports_blocking`'s docstring for why.
    _supports_blocking: bool = False

    @property
    def supports_blocking(self) -> bool:
        """Whether this adapter can honestly hold a call open until a human answers.

        Read-only by construction: a plain mutable attribute here let any caller flip it on an
        already-built instance — `adapter.supports_blocking = True`, no subclassing, no
        private access — and fully defeat `BlockingNotSupported` (PRO-13 finding 3). A
        property with no setter makes that assignment raise `AttributeError` instead of
        silently succeeding. Subclasses opt in by setting the class attribute
        `_supports_blocking = True`, not by overriding this property.
        """
        return type(self)._supports_blocking

    #: Whether this adapter's platform deduplicates `open_human_decision` on `request_key` —
    #: whether calling `_do_open_human_decision` twice with the same `request_key` is
    #: guaranteed to resolve to one platform-side decision rather than mint two. False by
    #: default, same reasoning as `_supports_blocking`: the honest default is "no", and the
    #: crash window this declares (PRO-19 finding 3) is one an adapter must not be assumed to
    #: close just because it would be convenient if it did. A subclass sets this True only if
    #: its platform actually guarantees it — the Paperclip transport's idempotency key is
    #: derived from `request_key`, so `PaperclipAdapter` does; `FakeAdapter` deliberately does
    #: not, because it stands in for a platform with no idempotency at all. Declared as a class
    #: attribute, not the public name below — see `idempotent_request_key`'s docstring for why.
    _idempotent_request_key: bool = False

    @property
    def idempotent_request_key(self) -> bool:
        """Whether this adapter's platform deduplicates `open_human_decision` on `request_key`.

        This is what the crash window between `_do_open_human_decision` succeeding and the
        trail's `human.decision_requested` append (PRO-19 finding 3) depends on. If the process
        dies in that window, nothing is in the trail; a retry calls `recorded_request`, correctly
        finds nothing, and calls `_do_open_human_decision` again. When the platform is
        idempotent on `request_key`, that second call resolves to the *same* platform decision —
        the window closes. When it is not, the second call mints a second, unrelated decision
        and orphans the first; if a human had already answered the orphan, that answer is
        unrecoverably lost, and the resulting trail still validates clean. The port's trail
        check (`recorded_request` before opening) does not close this window by itself — it
        only prevents a *second request event*, not a second platform decision — so this
        property, not a comment, is what an adapter must state honestly.

        Read-only by construction, for the same reason `supports_blocking` is: a capability
        that could be flipped on an already-built instance is a capability the port cannot
        trust when deciding what guarantee a given adapter actually provides. Subclasses opt in
        by setting the class attribute `_idempotent_request_key = True`, not by overriding this
        property.
        """
        return type(self)._idempotent_request_key

    def __init__(self, *, trail_path: Path, project: str, run: str, core_version: str) -> None:
        self._trail_path = trail_path
        self._project = project
        self._run = run
        self._core_version = core_version
        self._current_work_item: str | None = None
        evidence_mod.ensure_trail(trail_path)

    # -- createWorkItem ------------------------------------------------------------------

    def create_work_item(self, *, title: str, parent: str | None = None) -> str:
        if not title or not title.strip():
            raise ValueError("create_work_item: title is required")
        item_id = self._do_create_work_item(title=title, parent=parent)
        if not item_id:
            raise ValueError(f"create_work_item: {self.name} adapter returned an empty id")
        self._current_work_item = item_id
        return item_id

    @abstractmethod
    def _do_create_work_item(self, *, title: str, parent: str | None) -> str:
        """Create a unit of work with a parent, return a stable id. Platform-specific."""

    # -- requestHumanDecision, phase 1: open ----------------------------------------------

    def open_human_decision(
        self,
        *,
        request_key: str,
        prompt: str,
        options: Sequence[DecisionOption],
        work_item: str | None = None,
        stage: str | None = None,
    ) -> DecisionHandle:
        """Put a decision in front of a human and return immediately.

        Never blocks, for any adapter. The returned handle is also written to the evidence
        trail as `human.decision_requested`, which is what lets a different process — a
        later heartbeat, a resumed run — pick the decision up via `pending_decisions()`.

        `request_key` names the *attempt* (PRO-18, see the module docstring). Calling this
        again with a key the trail already carries is a **retry**: it returns the handle
        recorded the first time, opens nothing on the platform, and records nothing — so a
        decision retried across ten runs is still one decision with one request event.
        Calling it with a key the trail has never seen is a **new attempt**, and gets a new
        decision the human has to answer, even if the wording is identical to one they
        already answered.

        It is required, not defaulted. There is no honest default: deriving one from the
        prompt is what made a fresh approval resolve to a stale one, and generating a new one
        per call would make every retry a duplicate. Only the caller knows which of the two
        it is doing, so the caller has to say.
        """
        if not request_key or not request_key.strip():
            raise ValueError(
                "open_human_decision: request_key is required — it is what distinguishes "
                "retrying this attempt from opening a new one (ADR-0002, PRO-18)"
            )
        if not prompt or not prompt.strip():
            raise ValueError("open_human_decision: prompt is required")
        if not options:
            raise ValueError("open_human_decision: at least one option is required")
        option_ids = [o.id for o in options]
        if any(not o.id or not o.id.strip() for o in options):
            raise ValueError("open_human_decision: every option needs a non-empty id")
        if len(set(option_ids)) != len(option_ids):
            raise ValueError(
                f"open_human_decision: duplicate option ids {sorted(option_ids)} — the "
                "answer would be ambiguous"
            )

        target = work_item or self._current_work_item

        # Retry fast path. Checked before the platform call, so a retry costs no interaction
        # and cannot depend on the platform's own deduplication being configured correctly —
        # an adapter whose platform has no idempotency at all still gets one decision here.
        existing = recorded_request(self._trail_path, request_key)
        if existing is not None:
            self._check_retry_matches(
                existing, prompt=prompt, option_ids=option_ids, work_item=target, stage=stage
            )
            return existing

        decision_id = self._do_open_human_decision(
            request_key=request_key, prompt=prompt, options=options, work_item=target
        )
        if not decision_id or not str(decision_id).strip():
            raise ValueError(f"open_human_decision: {self.name} adapter returned an empty decision id")

        handle = DecisionHandle(
            id=str(decision_id),
            prompt=prompt,
            option_ids=tuple(option_ids),
            request_key=request_key,
            work_item=target,
            stage=stage,
        )
        event: dict[str, Any] = {"type": "human.decision_requested", "decision": handle.to_dict()}
        if target is not None:
            event["work_item"] = target
        if stage is not None:
            event["stage"] = stage
        full_event = {
            **evidence_mod.base_event(
                project=self._project,
                run=self._run,
                event_type=event["type"],
                core_version=self._core_version,
            ),
            **event,
        }
        # Same reasoning as the answered event below: the scan and the write are one step, or
        # two processes opening the same attempt concurrently both pass the scan and the
        # append-only trail (ADR-0003) carries two request events it can never un-record.
        appended = evidence_mod.append_if_absent(
            self._trail_path,
            already_present=lambda: recorded_request(self._trail_path, request_key) is not None,
            event=full_event,
        )
        if not appended:
            # Lost the race. The other process's handle is the recorded one, so it is the one
            # that exists: returning ours would hand the caller a decision id with no request
            # event behind it, which `resume_human_decision` would then answer into a trail
            # that never recorded the question.
            winner = recorded_request(self._trail_path, request_key)
            if winner is None:  # pragma: no cover — the lock makes this unreachable
                raise RuntimeError(
                    f"open_human_decision: request_key {request_key!r} was reported as already "
                    "recorded but cannot be read back from the trail"
                )
            # And it is checked here exactly as it is on the fast path above. Whether a key
            # collision is caught cannot depend on scheduling: two callers sharing one key for
            # two different questions is the same caller mistake whether the second arrives a
            # day later or a microsecond later, and only the sequential order of the two was
            # ever refused. Concurrently, the loser silently received a handle to a question it
            # had not asked — and would then have recorded the human's answer to *that* question
            # as the answer to its own.
            #
            # Unlike the fast path this raises after the platform call, so the loser's own
            # decision is left open on the platform with no request event behind it. That is the
            # right trade and not a leak worth avoiding: an extra card a human can ignore costs
            # a glance, while the alternative is an answer attributed to the wrong question.
            self._check_retry_matches(
                winner, prompt=prompt, option_ids=option_ids, work_item=target, stage=stage
            )
            return winner
        self._mirror_evidence(full_event)
        return handle

    def _check_retry_matches(
        self,
        existing: DecisionHandle,
        *,
        prompt: str,
        option_ids: Sequence[str],
        work_item: str | None,
        stage: str | None,
    ) -> None:
        """Refuse a retry that is not actually a retry of the same attempt.

        A request key that two different decisions share is worse than no key at all: the
        second caller silently receives the first one's handle, and is then answered by a
        human who was asked something else. The key is caller-chosen, so this is a mistake a
        caller can make — one scope too coarse to tell two decisions apart — and it is the
        one failure the key itself cannot detect. Hence a check rather than a comment.

        The whole *context* is retry identity, not just the words (PRO-19 finding 1):
        `work_item` and `stage` are written to the trail on the handle exactly like `prompt`
        and `option_ids` are, and a caller that reuses a key across two different work items or
        stages has made the same mistake as one that reuses it across two different questions —
        `approve-release:attempt-1` is not a valid key shape on its own if two releases can both
        reach for it. `work_item` here is the *resolved* target (`target` in
        `open_human_decision`, i.e. `work_item or self._current_work_item`), not the raw
        argument the caller passed, because the resolved value is what actually gets recorded
        on the handle — comparing against the raw argument would let an explicit `None` collide
        with whatever `_current_work_item` happened to resolve it to the first time.

        Every field compares exactly, including `stage`. A retry that omits `stage` when the
        recorded attempt had one is therefore a mismatch, not a silent match: a caller that
        cannot repeat its own context has not demonstrated it is replaying the same attempt, and
        treating a missing field as a wildcard would reopen exactly the hole this check exists
        to close, just one field at a time.

        Called from both places `open_human_decision` can resolve a key to an already-recorded
        handle: the retry fast path, and the reconciliation after losing the append race. The
        two differ only in timing, so a mismatch has to raise from either — a guard that one
        interleaving slips past is not a guard.
        """
        if (
            existing.prompt == prompt
            and existing.option_ids == tuple(option_ids)
            and existing.work_item == work_item
            and existing.stage == stage
        ):
            return
        raise ValueError(
            f"open_human_decision: request_key {existing.request_key!r} was already used for a "
            f"different decision (recorded prompt {existing.prompt!r} with options "
            f"{list(existing.option_ids)}, work_item {existing.work_item!r}, stage "
            f"{existing.stage!r}; now asked {prompt!r} with options {list(option_ids)}, "
            f"work_item {work_item!r}, stage {stage!r}). A retry must repeat its question and "
            "its context (work item and stage); a different context is a different attempt and "
            "needs its own key."
        )

    @abstractmethod
    def _do_open_human_decision(
        self,
        *,
        request_key: str,
        prompt: str,
        options: Sequence[DecisionOption],
        work_item: str | None,
    ) -> str:
        """Create the decision on the platform and return its stable id. Must not block.

        `request_key` is passed down so an adapter whose platform *has* an idempotency
        mechanism can use it as that key — then a retry that races past the port's own trail
        check still resolves to one platform-side decision rather than two.

        That "races past" case is a live one, not theoretical: this call can succeed and then
        the process can die *before* the trail records it, in the window between this method
        returning and `open_human_decision`'s `append_if_absent` running. A retry then finds
        nothing in the trail and calls this method again (PRO-19 finding 3). **The port's trail
        check does not make the contract hold either way** — that claim was false and is
        withdrawn. It holds only for an adapter whose platform is idempotent on `request_key`
        and says so by setting `_idempotent_request_key = True`: the second call then resolves
        to the first decision instead of minting a second, orphaning the first, and possibly
        losing an answer a human already gave it. An adapter that cannot make that guarantee
        must leave `_idempotent_request_key` at its default `False` rather than paper over the
        gap — see `idempotent_request_key`.
        """

    # -- requestHumanDecision, phase 2: resume --------------------------------------------

    def resume_human_decision(self, handle: DecisionHandle) -> HumanDecision | None:
        """The answer to an open decision, or `None` if the human has not answered yet.

        Safe to call repeatedly, including after the answer has arrived: the
        `human.decision_answered` event is recorded exactly once per decision. Recording it
        per call would make the ledger's human-intervention count measure how often the
        runner polled, which is the same defect shape as the override count that counted
        apply runs instead of overrides (ADR-0001).
        """
        decision = self._do_resume_human_decision(handle)
        if decision is None:
            return None
        if decision.option_id not in handle.option_ids:
            raise ValueError(
                f"resume_human_decision: {self.name} adapter returned option_id "
                f"{decision.option_id!r} for decision {handle.id!r}, not one of "
                f"{sorted(handle.option_ids)}"
            )
        payload = {**handle.to_dict(), "selected_option_id": decision.option_id}
        if decision.responder is not None:
            payload["responder"] = decision.responder
        event: dict[str, Any] = {"type": "human.decision_answered", "decision": payload}
        if handle.work_item is not None:
            event["work_item"] = handle.work_item
        if handle.stage is not None:
            event["stage"] = handle.stage
        if decision.reason is not None:
            event["reason"] = decision.reason
        full_event = {
            **evidence_mod.base_event(
                project=self._project,
                run=self._run,
                event_type=event["type"],
                core_version=self._core_version,
            ),
            **event,
        }
        # `_decision_already_answered` (the scan) and `append` (the write) must happen as one
        # step: two resumes racing the same already-answered decision can otherwise both pass
        # the scan before either writes, double-recording an answer the append-only trail
        # (ADR-0003) can never un-record (PRO-13 finding 2). `append_if_absent` holds a file
        # lock across both.
        appended = evidence_mod.append_if_absent(
            self._trail_path,
            already_present=lambda: self._decision_already_answered(handle.id),
            event=full_event,
        )
        if appended:
            self._mirror_evidence(full_event)
        return decision

    @abstractmethod
    def _do_resume_human_decision(self, handle: DecisionHandle) -> HumanDecision | None:
        """The platform's answer to an open decision, or `None` if still open. Must not block."""

    def _decision_already_answered(self, decision_id: str) -> bool:
        """Raises `CorruptEvidenceTrail` rather than returning `False` for an unreadable line —
        `False` means "not yet answered", and this call cannot tell that from a line it could
        not parse (PRO-19 finding 2)."""
        if not self._trail_path.exists():
            return False
        for event in _read_trail_lines(self._trail_path):
            if event.get("type") != "human.decision_answered":
                continue
            if str((event.get("decision") or {}).get("id")) == str(decision_id):
                return True
        return False

    # -- requestHumanDecision: the blocking convenience, for adapters that may have one ----

    def await_human_decision(
        self,
        *,
        request_key: str,
        prompt: str,
        options: Sequence[DecisionOption],
        work_item: str | None = None,
        stage: str | None = None,
        poll_interval_seconds: float = 0.0,
        timeout_seconds: float | None = None,
    ) -> HumanDecision:
        """Open a decision and wait for the answer in this process.

        Refused unless the adapter sets `supports_blocking = True`. Lifecycle stage runners
        must not call this even on an adapter that allows it: a runner that blocks is a
        runner that cannot be resumed, which is the thing the amendment exists to prevent.
        It is here for the in-memory fake and for an interactive CLI adapter, where waiting
        in-process is what actually happens.
        """
        if not self.supports_blocking:
            raise BlockingNotSupported(
                f"await_human_decision: the {self.name} adapter answers decisions on a later "
                "run, so it cannot block. Use open_human_decision(), return, and resume with "
                "pending_decisions() + resume_human_decision() on a later run (ADR-0002)."
            )
        handle = self.open_human_decision(
            request_key=request_key, prompt=prompt, options=options, work_item=work_item, stage=stage
        )
        deadline = None if timeout_seconds is None else time.monotonic() + timeout_seconds
        while True:
            decision = self.resume_human_decision(handle)
            if decision is not None:
                return decision
            if deadline is not None and time.monotonic() >= deadline:
                raise TimeoutError(
                    f"await_human_decision: decision {handle.id!r} was not answered within "
                    f"{timeout_seconds}s"
                )
            if poll_interval_seconds:
                time.sleep(poll_interval_seconds)

    # -- recordEvidence --------------------------------------------------------------------

    def record_evidence(self, event: dict[str, Any]) -> dict[str, Any]:
        """Append an event to the evidence trail. Final: storage is not an adapter concern.

        The trail is JSONL in the target repository for every adapter, always (ADR-0003).
        An adapter may additionally mirror the event to its platform by overriding
        `_mirror_evidence`; it may never make that mirror the only place the event lands,
        which is exactly what not overriding this method guarantees.

        The event's schema shape and timestamp are checked before writing (PRO-26).
        Cross-event checks, such as stage entry/exit pairing, remain the responsibility
        of target validation; they require the surrounding trail, not one event alone.
        """
        full_event = {
            **evidence_mod.base_event(
                project=self._project,
                run=self._run,
                event_type=event["type"],
                core_version=self._core_version,
            ),
            **event,
        }
        errors = sorted(_event_validator().iter_errors(full_event), key=lambda e: list(e.path))
        if errors:
            detail = "; ".join(
                f"{'/'.join(str(p) for p in e.path) or '(root)'}: {e.message}" for e in errors
            )
            raise InvalidEvidenceEvent(
                f"record_evidence: event type {event.get('type')!r} fails "
                f"evidence/schema/event.schema.json ({detail}) — not appended. Fix the event "
                "shape and call record_evidence again; the trail is append-only (ADR-0003) "
                "and nothing about it can be changed once a bad event lands in it."
            )
        # jsonschema treats "format: date-time" as annotation-only without a
        # FormatChecker. The target validator checks this separately, so the writer
        # must make the same check before an invalid timestamp reaches the trail.
        if not is_rfc3339(full_event["at"]):
            raise InvalidEvidenceEvent(
                f"record_evidence: at {full_event['at']!r} is not an RFC 3339 timestamp — not appended"
            )
        evidence_mod.append(self._trail_path, full_event)
        self._mirror_evidence(full_event)
        return full_event

    def _mirror_evidence(self, event: dict[str, Any]) -> None:
        """Optionally mirror an already-recorded event to the platform. No-op by default."""
        return None

    # -- reportCost --------------------------------------------------------------------------

    def report_cost(
        self,
        *,
        amount: float,
        currency: str = "USD",
        work_item: str | None = None,
    ) -> dict[str, Any]:
        """Attach a cost sample to the current work item.

        Implemented once, here: a cost sample *is* a `cost.sampled` evidence event (ADR-0003),
        so this is `record_evidence` with that shape rather than a second storage path.
        """
        target = work_item or self._current_work_item
        if target is None:
            raise ValueError(
                "report_cost: no current work item — call create_work_item first, or pass "
                "work_item explicitly"
            )
        return self.record_evidence(
            {
                "type": "cost.sampled",
                "work_item": target,
                "cost": {"amount": amount, "currency": currency, "source": self.name},
            }
        )
