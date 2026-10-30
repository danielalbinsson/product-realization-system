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

from pathlib import Path
from typing import Sequence

from adapters.paperclip.transport import PaperclipTransport
from delivery.orchestration.port import DecisionHandle, DecisionOption, HumanDecision, OrchestrationPort


class PaperclipAdapter(OrchestrationPort):
    name = "paperclip"

    #: Paperclip answers a saved decision by waking a *later run*. There is no call to hold
    #: open across that gap, so this adapter declares that it cannot block and
    #: `await_human_decision` refuses rather than degrading into a sleep loop — which is
    #: what this adapter did before the M1-10 amendment, and what the M1-3 finding was about.
    _supports_blocking = False

    #: True: the transport derives the interaction's `idempotencyKey` deterministically from
    #: `request_key` (and `issue_id`) — see transport.py's "Decision-attempt identity" section
    #: — so two calls to `_do_open_human_decision` with the same `request_key` resolve to one
    #: platform decision rather than minting two. That is what closes the crash window between
    #: a successful platform call and the trail append (PRO-19 finding 3): a retry that reopens
    #: after a crash in that window lands on the same interaction instead of orphaning it.
    _idempotent_request_key = True

    def __init__(
        self,
        *,
        transport: PaperclipTransport,
        issue_id: str,
        trail_path: Path,
        project: str,
        run: str,
        core_version: str,
    ) -> None:
        super().__init__(trail_path=trail_path, project=project, run=run, core_version=core_version)
        self._transport = transport
        self._issue_id = issue_id

    def _do_create_work_item(self, *, title: str, parent: str | None) -> str:
        return self._transport.create_work_item(title=title, parent_issue_id=parent or self._issue_id)

    def _do_open_human_decision(
        self,
        *,
        request_key: str,
        prompt: str,
        options: Sequence[DecisionOption],
        work_item: str | None,
    ) -> str:
        """Save the decision on the issue and return its id. Returns straight away.

        This is the half of the old `request_human_decision` that Paperclip can actually
        do. The other half — getting the answer — is `_do_resume_human_decision`, called on
        whatever run happens to be alive when the human has answered.

        `request_key` goes down to the transport, which makes it the interaction's
        `idempotencyKey`. Paperclip deduplicates on that key, so this is the layer at which
        "same attempt" and "new attempt" become true of the control plane and not only of
        our trail: two runs retrying one attempt leave the human one card to answer, and a
        fresh attempt after rework gets a new card even though it reads identically to the
        one they approved last week (PRO-18).
        """
        options_payload = [{"id": o.id, "label": o.label} for o in options]
        issue = work_item or self._issue_id
        return self._transport.create_decision(
            issue_id=issue, prompt=prompt, options=options_payload, request_key=request_key
        )

    def _do_resume_human_decision(self, handle: DecisionHandle) -> HumanDecision | None:
        """One poll, no loop. `None` means the human has not answered yet, which is an
        ordinary state and not an error: the caller returns and tries again on a later run.

        RESOLVED (M1-10): the M1-3 finding recorded here said the port's "block until
        answered" contract was the wrong shape for a platform that answers on a later run,
        and that fixing it was a port-shape change rather than an adapter change. ADR-0002
        is amended and this is the adapter against the amended contract. The sleep loop,
        its `poll_interval_seconds`/`timeout_seconds` constructor arguments, and the
        TimeoutError they raised are all gone — there is nothing left to time out.
        """
        issue = handle.work_item or self._issue_id
        result = self._transport.poll_decision(decision_id=handle.id, issue_id=issue)
        if result is None:
            return None
        return HumanDecision(
            option_id=result["option_id"],
            responder=result.get("responder"),
            reason=result.get("reason"),
        )
