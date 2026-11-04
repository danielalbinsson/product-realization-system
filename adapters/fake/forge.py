"""An in-memory forge adapter (ADR-0007). No network. What `delivery/runners/verification.py`
and its tests run `ci-green-on-head` against instead of the real GitHub API.

Scripted per PR number, not per call: a test registers what `pr_number` resolves to once
(`script(...)` or `script_unavailable(...)`), and every `get_pr_head_ci_status(pr_number=...)`
call against that number returns it — there is no notion here of "the second call differs
from the first", because the real adapter has no such notion either (each call is an
independent, fresh read of the forge's current state).

Deliberately does **not** accept a caller-supplied `head_sha`: the one invariant this port
exists to hold is that a SHA only ever comes *out* of a call, never goes in (see
`delivery/forge/port.py`'s module docstring). A fake that took a `head_sha` parameter here
would make it trivial to write a test — or, worse, a caller — that treats a SHA as acceptable
input to this port, which is the exact shape of the bug PRO-34 exists to close. The SHA is
part of the *scripted response*, which is this double standing in for "the forge's current
state", not part of the call.
"""

from __future__ import annotations

from delivery.forge.port import ForgePort, ForgeUnavailable, PRHeadCIStatus


class FakeForge(ForgePort):
    name = "fake"

    def __init__(self, *, repository: str = "fake-owner/fake-repo") -> None:
        self.repository = repository
        self._results: dict[int, PRHeadCIStatus] = {}
        self._unavailable: dict[int, str] = {}

    def script(
        self,
        pr_number: int,
        *,
        head_sha: str,
        workflow: str = "ci",
        status: str | None,
        conclusion: str | None,
        run_id: str | None = None,
        run_attempt: int | None = None,
        run_url: str | None = None,
    ) -> None:
        """Register what `pr_number` resolves to. `status`/`conclusion`/`run_id`/
        `run_attempt`/`run_url` all `None` together models "no run of the required workflow
        on this head yet"."""
        self._results[pr_number] = PRHeadCIStatus(
            head_sha=head_sha,
            workflow=workflow,
            status=status,
            conclusion=conclusion,
            run_id=run_id,
            run_attempt=run_attempt,
            run_url=run_url,
        )
        self._unavailable.pop(pr_number, None)

    def script_unavailable(self, pr_number: int, *, reason: str = "scripted unavailable") -> None:
        """Register that asking the forge about `pr_number` raises `ForgeUnavailable` —
        network error, 5xx, rate limit, auth failure, or a PR number the forge does not
        recognise, all collapse to this one outcome (see `ForgeUnavailable`'s docstring)."""
        self._unavailable[pr_number] = reason
        self._results.pop(pr_number, None)

    def get_pr_head_ci_status(self, *, pr_number: int) -> PRHeadCIStatus:
        if pr_number in self._unavailable:
            raise ForgeUnavailable(self._unavailable[pr_number])
        if pr_number not in self._results:
            raise ForgeUnavailable(f"fake forge: no PR #{pr_number} has been scripted")
        return self._results[pr_number]
