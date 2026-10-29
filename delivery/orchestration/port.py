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
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from delivery import evidence as evidence_mod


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
    """

    id: str
    prompt: str
    option_ids: tuple[str, ...]
    work_item: str | None = None
    stage: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id,
            "prompt": self.prompt,
            "options": list(self.option_ids),
        }
        if self.work_item is not None:
            payload["work_item"] = self.work_item
        if self.stage is not None:
            payload["stage"] = self.stage
        return payload

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "DecisionHandle":
        missing = [k for k in ("id", "prompt", "options") if k not in raw]
        if missing:
            raise ValueError(f"DecisionHandle.from_dict: missing {', '.join(missing)}")
        return cls(
            id=str(raw["id"]),
            prompt=str(raw["prompt"]),
            option_ids=tuple(str(o) for o in raw["options"]),
            work_item=raw.get("work_item"),
            stage=raw.get("stage"),
        )


def pending_decisions(trail_path: Path) -> list[DecisionHandle]:
    """Every decision in the trail that was opened and has not been answered.

    A stage runner that paused on a human decision resumes by reading this, not by holding a
    handle in memory it no longer has. Order is the order they were opened.
    """
    if not trail_path.exists():
        return []
    opened: dict[str, DecisionHandle] = {}
    answered: set[str] = set()
    for line in trail_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        decision = event.get("decision") or {}
        decision_id = decision.get("id")
        if not decision_id:
            continue
        if event.get("type") == "human.decision_requested":
            opened.setdefault(str(decision_id), DecisionHandle.from_dict(decision))
        elif event.get("type") == "human.decision_answered":
            answered.add(str(decision_id))
    return [handle for decision_id, handle in opened.items() if decision_id not in answered]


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
        prompt: str,
        options: Sequence[DecisionOption],
        work_item: str | None = None,
        stage: str | None = None,
    ) -> DecisionHandle:
        """Put a decision in front of a human and return immediately.

        Never blocks, for any adapter. The returned handle is also written to the evidence
        trail as `human.decision_requested`, which is what lets a different process — a
        later heartbeat, a resumed run — pick the decision up via `pending_decisions()`.
        """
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
        decision_id = self._do_open_human_decision(prompt=prompt, options=options, work_item=target)
        if not decision_id or not str(decision_id).strip():
            raise ValueError(f"open_human_decision: {self.name} adapter returned an empty decision id")

        handle = DecisionHandle(
            id=str(decision_id),
            prompt=prompt,
            option_ids=tuple(option_ids),
            work_item=target,
            stage=stage,
        )
        event: dict[str, Any] = {"type": "human.decision_requested", "decision": handle.to_dict()}
        if target is not None:
            event["work_item"] = target
        if stage is not None:
            event["stage"] = stage
        self.record_evidence(event)
        return handle

    @abstractmethod
    def _do_open_human_decision(
        self,
        *,
        prompt: str,
        options: Sequence[DecisionOption],
        work_item: str | None,
    ) -> str:
        """Create the decision on the platform and return its stable id. Must not block."""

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
        if not self._trail_path.exists():
            return False
        for line in self._trail_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            event = json.loads(line)
            if event.get("type") != "human.decision_answered":
                continue
            if str((event.get("decision") or {}).get("id")) == str(decision_id):
                return True
        return False

    # -- requestHumanDecision: the blocking convenience, for adapters that may have one ----

    def await_human_decision(
        self,
        *,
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
        handle = self.open_human_decision(prompt=prompt, options=options, work_item=work_item, stage=stage)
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
