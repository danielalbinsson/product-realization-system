"""The orchestration port (ADR-0002): exactly four operations, and no more.

| Operation                | Contract                                                             |
|---------------------------|-----------------------------------------------------------------------|
| `create_work_item`        | create a unit of work with a parent, return a stable id              |
| `request_human_decision`  | put a decision with options in front of a human; block until answered |
| `record_evidence`         | append an event to the evidence trail (ADR-0003)                     |
| `report_cost`             | attach a cost sample to the current work item                        |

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

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from delivery import evidence as evidence_mod


@dataclass(frozen=True)
class DecisionOption:
    """One choice offered to the human in `request_human_decision`."""

    id: str
    label: str


@dataclass(frozen=True)
class HumanDecision:
    """The human's answer. `option_id` is always one of the ids offered."""

    option_id: str
    responder: str | None = None
    reason: str | None = None


class OrchestrationPort(ABC):
    """Base class for every orchestration adapter. Four operations; no fifth without a new
    ADR entry (ADR-0002). Subclasses implement `_do_create_work_item` and
    `_do_request_human_decision`; `record_evidence` and `report_cost` are final here.
    """

    #: Short, stable identifier for this adapter. Used as `cost.source` in evidence events
    #: and nowhere else — it is not a config value and must not be read from one (ADR-0004).
    name: str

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

    # -- requestHumanDecision -------------------------------------------------------------

    def request_human_decision(
        self,
        *,
        prompt: str,
        options: Sequence[DecisionOption],
        work_item: str | None = None,
    ) -> HumanDecision:
        if not options:
            raise ValueError("request_human_decision: at least one option is required")
        target = work_item or self._current_work_item
        decision = self._do_request_human_decision(prompt=prompt, options=options, work_item=target)
        valid_ids = {o.id for o in options}
        if decision.option_id not in valid_ids:
            raise ValueError(
                f"request_human_decision: {self.name} adapter returned option_id "
                f"{decision.option_id!r}, not one of {sorted(valid_ids)}"
            )
        return decision

    @abstractmethod
    def _do_request_human_decision(
        self,
        *,
        prompt: str,
        options: Sequence[DecisionOption],
        work_item: str | None,
    ) -> HumanDecision:
        """Put a decision with options in front of a human; block until answered.

        See `adapters/paperclip/adapter.py` for the finding on what "block" means when the
        platform behind this call does not keep a call stack alive between heartbeats.
        """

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
