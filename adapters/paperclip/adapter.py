"""The one adapter M1 ships: the orchestration port (delivery/orchestration/port.py)
implemented against the Paperclip control plane.

No credential, token, or URL is hard-coded here — `PaperclipTransport` reads them from the
environment (see transport.py). This module deliberately does not override `_mirror_evidence`:
mirroring an evidence event to Paperclip is optional per ADR-0002, and guessing at a mapping
with no real validation-project run to check it against is exactly the "convenient adapter
that mirrors Paperclip's model" the ADR warns against. If M2 shows a mirror is worth it, that
is a one-method addition here, not a port change.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Sequence

from adapters.paperclip.transport import PaperclipTransport
from delivery.orchestration.port import DecisionOption, HumanDecision, OrchestrationPort


class PaperclipAdapter(OrchestrationPort):
    name = "paperclip"

    def __init__(
        self,
        *,
        transport: PaperclipTransport,
        issue_id: str,
        trail_path: Path,
        project: str,
        run: str,
        core_version: str,
        poll_interval_seconds: float = 2.0,
        timeout_seconds: float = 3600.0,
    ) -> None:
        super().__init__(trail_path=trail_path, project=project, run=run, core_version=core_version)
        self._transport = transport
        self._issue_id = issue_id
        self._poll_interval = poll_interval_seconds
        self._timeout = timeout_seconds

    def _do_create_work_item(self, *, title: str, parent: str | None) -> str:
        return self._transport.create_work_item(title=title, parent_issue_id=parent or self._issue_id)

    def _do_request_human_decision(
        self,
        *,
        prompt: str,
        options: Sequence[DecisionOption],
        work_item: str | None,
    ) -> HumanDecision:
        """Put a decision in front of a human; block until answered.

        FINDING (M1-3): this is a faked blocking call over a resumable primitive, and the
        fake is incomplete.

        The port says "block until answered." Paperclip does not have a call that blocks:
        an agent runs in short heartbeats, asking a human something is saving a decision
        record and returning control, and the answer arrives by *waking a later heartbeat*,
        not by a function call returning. There is no call stack to suspend across that gap.

        What this method actually does is open the decision, then loop `poll_decision` with
        a sleep, inside *this* process, for up to `timeout_seconds`. That reproduces
        "blocks until answered" faithfully only for the slice of cases where the human
        answers while this process happens to still be running and holding the loop open —
        which is not how Paperclip is designed to be used. A real agent run is not expected
        to sit in a sleep loop for the minutes or hours a human decision can take; the
        platform's own model is: save the interaction, return, exit the heartbeat, and let a
        *new* run pick up the answer later. This method cannot do that and still return a
        `HumanDecision` to its caller, because "return later, in a different process" is not
        an option Python's call/return model offers a synchronous port method.

        So: either `request_human_decision`'s "block until answered" is the wrong contract
        for an adapter whose platform is heartbeat-resumable rather than call-blocking, or
        every such adapter has to carry this same poll-loop compromise. I believe it is the
        former — the port's shape leaked a call-and-wait assumption that happens to be true
        of a hypothetical synchronous platform and is not true of Paperclip, and will not be
        true of a CLI/local adapter either (M2, ADR-0002), which has exactly the same
        "ask, then come back later" shape when the question needs a person at a keyboard who
        is not there right now. Reported as the ADR-0002 finding this task asked for; not
        fixed here, because fixing it is a port-shape change (a two-phase `request` +
        separate `resume`/poll operation) and this task is explicitly scoped to not widen
        the port or wire stage runners to it. STILL UNRESOLVED after the PRO-4 review pass:
        this finding is about the port's shape, not about whether the HTTP calls underneath
        it are correct — fixing the wire contract (see transport.py) does not touch it, and
        it must be resolved before any stage runner is wired to this adapter (M2+).
        """
        options_payload = [{"id": o.id, "label": o.label} for o in options]
        issue = work_item or self._issue_id
        decision_id = self._transport.create_decision(issue_id=issue, prompt=prompt, options=options_payload)

        deadline = time.monotonic() + self._timeout
        while True:
            result = self._transport.poll_decision(decision_id=decision_id, issue_id=issue)
            if result is not None:
                return HumanDecision(
                    option_id=result["option_id"],
                    responder=result.get("responder"),
                    reason=result.get("reason"),
                )
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"request_human_decision: decision {decision_id!r} was not answered within "
                    f"{self._timeout}s. Paperclip answers a saved decision on a later heartbeat; "
                    "this adapter can only wait within the lifetime of the process that opened it."
                )
            time.sleep(self._poll_interval)
