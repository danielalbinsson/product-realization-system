"""An in-memory orchestration adapter. No platform, no network, no filesystem beyond the
evidence trail every adapter writes (ADR-0002/0003).

This is what everything else in the system tests against. If a contract only passes against
the Paperclip adapter, the port is a description of Paperclip, not a port — this adapter is
what makes that failure visible instead of assumed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Sequence

from delivery.orchestration.port import DecisionOption, HumanDecision, OrchestrationPort


class FakeAdapter(OrchestrationPort):
    name = "fake"

    def __init__(
        self,
        *,
        trail_path: Path,
        project: str = "fake-project",
        run: str = "fake-run",
        core_version: str = "0.0.0-fake",
        decide: Callable[[str, Sequence[DecisionOption]], HumanDecision] | None = None,
    ) -> None:
        super().__init__(trail_path=trail_path, project=project, run=run, core_version=core_version)
        self._next_id = 1
        self._parents: dict[str, str | None] = {}
        # Default: pick the first offered option. A test that cares which option gets chosen
        # passes its own `decide` callback rather than relying on this default.
        self._decide = decide or (lambda _prompt, options: HumanDecision(option_id=options[0].id, responder="fake-human"))

    def _do_create_work_item(self, *, title: str, parent: str | None) -> str:
        item_id = f"fake-work-{self._next_id}"
        self._next_id += 1
        self._parents[item_id] = parent
        return item_id

    def _do_request_human_decision(
        self,
        *,
        prompt: str,
        options: Sequence[DecisionOption],
        work_item: str | None,
    ) -> HumanDecision:
        # Genuinely blocking: this call returns an answer before it returns, full stop. That
        # is the behaviour the port's contract describes, and it is also the thing the
        # Paperclip adapter cannot actually do — see its docstring on this same operation.
        return self._decide(prompt, options)

    def parent_of(self, work_item: str) -> str | None:
        """Test helper: what parent a fake work item was created with."""
        return self._parents[work_item]
