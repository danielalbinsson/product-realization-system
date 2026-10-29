"""An in-memory orchestration adapter. No platform, no network, no filesystem beyond the
evidence trail every adapter writes (ADR-0002/0003).

This is what everything else in the system tests against. If a contract only passes against
the Paperclip adapter, the port is a description of Paperclip, not a port — this adapter is
what makes that failure visible instead of assumed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Sequence

from delivery.orchestration.port import DecisionHandle, DecisionOption, HumanDecision, OrchestrationPort


class FakeAdapter(OrchestrationPort):
    name = "fake"

    #: The one adapter that may honestly claim this: there is no platform and no later run,
    #: so an answer that exists at all exists now. Everything that depends on an adapter
    #: *not* being able to block has to be tested against something else (ADR-0002).
    supports_blocking = True

    def __init__(
        self,
        *,
        trail_path: Path,
        project: str = "fake-project",
        run: str = "fake-run",
        core_version: str = "0.0.0-fake",
        decide: Callable[[str, Sequence[DecisionOption]], HumanDecision | None] | None = None,
    ) -> None:
        super().__init__(trail_path=trail_path, project=project, run=run, core_version=core_version)
        self._next_id = 1
        self._next_decision_id = 1
        self._parents: dict[str, str | None] = {}
        self._answers: dict[str, HumanDecision] = {}
        # Default: pick the first offered option, immediately. A test that cares which option
        # gets chosen passes its own `decide` callback; a test that wants a decision to sit
        # unanswered passes one that returns None and calls `answer()` later.
        self._decide = decide or (lambda _prompt, options: HumanDecision(option_id=options[0].id, responder="fake-human"))

    def _do_create_work_item(self, *, title: str, parent: str | None) -> str:
        item_id = f"fake-work-{self._next_id}"
        self._next_id += 1
        self._parents[item_id] = parent
        return item_id

    def _do_open_human_decision(
        self,
        *,
        prompt: str,
        options: Sequence[DecisionOption],
        work_item: str | None,
    ) -> str:
        decision_id = f"fake-decision-{self._next_decision_id}"
        self._next_decision_id += 1
        answer = self._decide(prompt, options)
        if answer is not None:
            self._answers[decision_id] = answer
        return decision_id

    def _do_resume_human_decision(self, handle: DecisionHandle) -> HumanDecision | None:
        return self._answers.get(handle.id)

    def answer(self, decision_id: str, option_id: str, *, responder: str = "fake-human", reason: str | None = None) -> None:
        """Test helper: the human answers a decision that was left open.

        This is how a test models the thing the amendment is about — the answer arriving
        after the process that asked has already returned.
        """
        self._answers[decision_id] = HumanDecision(option_id=option_id, responder=responder, reason=reason)

    def parent_of(self, work_item: str) -> str | None:
        """Test helper: what parent a fake work item was created with."""
        return self._parents[work_item]
