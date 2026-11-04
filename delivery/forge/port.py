"""The forge port (ADR-0007): exactly one read-only operation.

A forge (GitHub, today) is a structurally different external system from an orchestration
platform, and `delivery.orchestration.port.OrchestrationPort` is deliberately capped at four
operations by its own ADR (ADR-0002) — the point of that cap is to keep the port from
absorbing one platform's model, and widening it to cover a second, unrelated system would be
exactly the drift that cap exists to stop. So this is a second, independent port, not a fifth
`OrchestrationPort` operation.

| Operation                  | Contract                                                        |
|-----------------------------|------------------------------------------------------------------|
| `get_pr_head_ci_status`     | given a PR number, resolve its *current* head commit and report  |
|                             | the required workflow's latest attempt on that head               |

## The invariant this port exists to establish

PRO-34's root cause: `ci-green-on-head` used to compare fields that all came from one
caller-supplied document (`test-report.md`) — a commit, a workflow run id, a conclusion — and
the caller controlled every one of them. A self-consistent fabrication (`commit="not-a-real-
commit"`, a matching fake run id, `concluded="success"`) satisfied the check, because nothing
about it was ever checked against anything outside that document.

**No SHA crosses this port boundary inbound.** `get_pr_head_ci_status` takes a PR *number* —
identity the caller may legitimately assert, the same residual the module docstring on
`delivery/runners/verification.py` discusses — and returns the head SHA as an *output* of
resolving that PR against the forge. A caller cannot hand this port a commit and have it
echoed back as "the head"; the only way a SHA appears in the result is because the adapter
read it from the forge itself, in the same call that also resolves the workflow run. This is
the one property every implementation of this port must hold, including any test double: a
`FakeForge` that accepted a caller-supplied `head_sha` instead of returning a scripted one
would reintroduce exactly the shape of bug this port exists to close, just one layer up.

Repository identity and the required workflow are **adapter construction-time
configuration** (ADR-0004: `.delivery/config.yaml`'s `repository` and `ci.required_workflow`),
never a per-call argument and never read from a runner-supplied document — the call surface
on this port name only the PR number, nothing a target repository's own artifacts could
smuggle a different identity through.

## Three outcomes, not two

A caller judging `get_pr_head_ci_status`'s result must keep "the required workflow's latest
attempt on the live head completed and failed" distinct from "nothing could be established" —
collapsing either into the other is a defect in the caller, not in this port. This port
reports what it found; `delivery.runners.verification` is what turns that into `pass` /
`fail` / `blocked` (see that module for the three-way rule).

`tools/check_containment.py` enforces that no code outside `adapters/` imports a concrete
adapter of this port (ADR-0002's containment discipline, extended here because the same
reasoning applies: the port is what lifecycle code may depend on, the adapter is platform
detail).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


class ForgeUnavailable(RuntimeError):
    """The forge could not answer: network failure, a non-2xx response, a rate limit, an
    auth failure, or a PR number that does not resolve to a real pull request.

    Deliberately one exception for all of these rather than a taxonomy: every one of them
    means the same thing to a caller of this port — nothing was established, evaluate as
    `blocked`, never guess `pass` or `fail` from a call that did not complete.
    """


@dataclass(frozen=True)
class PRHeadCIStatus:
    """What `get_pr_head_ci_status` resolved, as of the moment it was called.

    `head_sha` and `workflow` are always populated on a successful call — resolving the PR's
    current head does not depend on a workflow run existing for it. `status`/`conclusion`/
    `run_id`/`run_attempt`/`run_url` are `None` together when no run of the required workflow
    exists yet on that head (queued-but-not-created, or never triggered) — that is not an
    error, it is "nothing to report yet", and the caller's job is to treat it as `blocked`,
    not to raise.

    `status` is one of GitHub's own workflow-run statuses (`"queued"`, `"in_progress"`,
    `"completed"`, ...); `conclusion` is only meaningful once `status == "completed"`
    (`"success"`, `"failure"`, `"cancelled"`, `"timed_out"`, `"startup_failure"`,
    `"action_required"`, `"skipped"`, `"neutral"`, ...). Passed through verbatim from the
    forge rather than re-encoded, so a value this port has never seen before still reaches the
    caller instead of being silently normalised into something it is not.
    """

    head_sha: str
    workflow: str
    status: str | None
    conclusion: str | None
    run_id: str | None
    run_attempt: int | None
    run_url: str | None


class ForgePort(ABC):
    """Base class for every forge adapter. One operation; no second without a new ADR entry
    (ADR-0007, mirroring the discipline ADR-0002 set for `OrchestrationPort`).
    """

    #: Short, stable identifier for this adapter.
    name: str

    #: `"owner/name"` — set once at construction from `.delivery/config.yaml`'s `repository`
    #: block (ADR-0004: the only place an owner or repo name may come from). Never a per-call
    #: argument: a runner-supplied document gets no say in which repository this adapter asks
    #: the forge about.
    repository: str

    @abstractmethod
    def get_pr_head_ci_status(self, *, pr_number: int) -> PRHeadCIStatus:
        """Resolve `pr_number`'s live head commit and the required workflow's latest attempt
        on it. Raises `ForgeUnavailable` if the forge could not answer.

        The required workflow is this adapter's own construction-time configuration, not a
        parameter here — see the module docstring for why.
        """
