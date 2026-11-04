# ADR-0007 — The forge port, and the invariant it exists to hold

- **Status:** accepted
- **Date:** 2026-11-04
- **Milestone:** M1 (PRO-34)

## Context

Independent review of PR #19 found that `delivery/runners/verification.py`'s `ci-green-on-head`
criterion returned `pass` for a self-consistent fabrication: `commit="not-a-real-commit"`,
`ci_sha="not-a-real-commit"`, `workflow_run_id="nonexistent-workflow"`, `ci_concluded="success"`.
The root cause was structural, not a missing comparison: the check only ever compared fields
**within one caller-supplied document** (`test-report.md`), and the caller controlled every
field being compared. No document-only check can catch an internally consistent lie — there is
nothing outside the document to disagree with it. `gates/verification.yaml`'s own `fails_when`
text already named the real check: read workflow runs filtered by head SHA, i.e. ask GitHub.

Asking GitHub means reaching a forge, and a forge is a structurally different external system
from an orchestration platform. `delivery/orchestration/port.py`'s `OrchestrationPort` is
capped at four operations by ADR-0002, deliberately, so that the port does not absorb one
platform's model — widening it to also cover an unrelated system would be exactly the drift
that cap exists to prevent. A forge needs its own port, which needs its own ADR entry, the same
way ADR-0002 requires for a genuine fifth operation on `OrchestrationPort`.

## Decision

**A new, narrow, read-only forge port:** `delivery.forge.port.ForgePort`, exactly one
operation:

```
get_pr_head_ci_status(pr_number) -> {head_sha, workflow, status, conclusion, run_id, run_attempt, run_url}
```

It takes **PR identity, not a SHA.**

### The invariant: no SHA crosses the port boundary inbound

This is the one property the whole change exists to establish, stated here explicitly the same
way ADR-0002's two-phase amendment stated its own invariant (durable decision handles) rather
than leaving it to be inferred from the code:

**A caller may assert which pull request it means. A caller may never assert which commit that
pull request's head currently is.** `get_pr_head_ci_status`'s only input is `pr_number`; the
head SHA is an **output** of the call, resolved by the adapter from the forge itself, never
echoed back from anything passed in. The adapter resolves the head in two reads:

1. `GET /repos/{owner}/{repo}/pulls/{n}` → the live `head.sha`.
2. `GET /repos/{owner}/{repo}/actions/runs?head_sha=<that sha>` → the **required** workflow's
   **latest attempt** on that head.

A PR number is a pointer the forge resolves at call time; a SHA handed in by a caller would be
evidence the caller asserts — the exact shape of the defect this ADR exists to close, just
moved one layer up from "the whole report is fabricated" to "the SHA alone is fabricated but
everything else is real." Any future change to this port that adds a SHA parameter, in any
form, defeats the reason it exists and needs its own review against this document, not a quiet
addition.

**Repository and the required workflow are adapter construction-time configuration**
(`.delivery/config.yaml`'s `repository` block and new `ci.required_workflow` field — ADR-0004:
the only place an owner or repo name may come from), never a per-call argument and never read
from a runner-supplied document. A document can name a PR number; it cannot redirect which
repository or which workflow the question is asked against.

### Three outcomes, kept separate

`delivery.runners.verification._evaluate_ci_green_on_head` turns a `PRHeadCIStatus` into one
of three verdicts, and the distinction is deliberate, not incidental:

- **`fail`** — the required workflow's latest attempt on the live head *completed
  unsuccessfully* (`failure`, `cancelled`, `timed_out`, `startup_failure`, `action_required`).
  CI ran and returned a verdict; the verdict is adverse.
- **`blocked`** — evidence is missing, pending, or unavailable: no PR identity, the forge
  unavailable (network error, 5xx, rate limit, auth failure, or an unresolvable PR number), no
  run of the required workflow on the live head yet, the latest attempt still `queued` or
  `in_progress`, or a `completed` run whose conclusion is not itself a verdict (`skipped`,
  `neutral`). Nothing was proven either way.
- **`pass`** — live head resolved, required workflow found, latest attempt `completed` with
  conclusion `success`.

Collapsing `fail` into `blocked`, or `blocked` into `fail`, is a defect either way: a blocked
gate still blocks (ADR-0005's human release decision never sees a false pass either way), but
`fail` means "CI told us no" where `blocked` means "we could not ask" — a release note, an
incident retro, and a human reading the trail all need to be able to tell those apart, and a
system that cannot is lying by omission in one direction the moment it is accurate in the
other.

### Evidence recording

Every `ci-green-on-head` verdict — `pass`, `fail`, and `blocked` alike — records, in the
criterion's own `note`, the identifiers the verdict was actually derived from: `repository`
(from configuration), `pr_number`, the **resolved** `head_sha`, the required `workflow`, and
`run_id` / `run_attempt` / `run_url` where they resolved. On `blocked`, whichever of these
resolved before the gap is recorded, plus the reason it stopped. This is what makes a
wrong-PR or wrong-head verdict visible after the fact instead of silently plausible — the same
reasoning ADR-0003 applies to the trail generally, applied here to one criterion's own record.

### Containment

`tools/check_containment.py`'s existing discipline — no code outside `adapters/` imports an
adapter module (ADR-0002) — applies unchanged to this port's adapters: `adapters/github/forge.py`
(the real adapter) and `adapters/fake/forge.py` (the test double). No new checker is needed;
the existing regex matches `adapters.github.*` and `adapters.fake.*` the same way it already
matches `adapters.paperclip.*`. `tools/test_containment.py` carries explicit reject cases for
both, same discipline as every other adapter import the checker is proven to catch.

## Consequences

`delivery/runners/verification.py`'s `run()` gains two new parameters, `forge: ForgePort` and
`pr_number: int | None` — the one plumbing change in scope (PRO-34 section 2.6). `pr_number`
travels as its own parameter, never through `VerificationInput` or the rendered
`test-report.md`, so that nothing written to disk can stand in for it the way the fabricated
document used to stand in for the whole criterion.

`pr_number` itself remains caller-supplied — eliminating that is a larger change than this
estimate holds, and is explicitly out of scope (PRO-34 section 5). It cannot manufacture a
green result by itself (the forge decides that from the number given), but a wrong number
would evaluate the wrong PR. The accepted mitigations: repository from configuration, resolved
identifiers recorded on every verdict, and absent or unparseable PR identity resolving to
`blocked`, never `pass`.

No retry or backoff beyond a single timeout on the two HTTP reads. An unavailable forge
resolves to `blocked`, which is already the correct, honest answer — resilience engineering
here would only delay reaching an outcome that is already right (PRO-34 section 3).

## Alternatives rejected

**A fifth `OrchestrationPort` operation.** Rejected for the reason stated above: a forge is a
different kind of external system than an orchestration platform, and ADR-0002's cap of four
exists specifically to keep the port from absorbing a platform's model. Bolting a GitHub call
onto that port would make the same mistake ADR-0002 was written to avoid, just against a
second platform instead of the first.

**Accepting a caller-supplied `head_sha`, trusted only if it "looks real."** Any heuristic for
"looks like a real commit" (hex length, format) is defeated by a fabrication that merely copies
the shape of a real SHA — which is exactly what the PR #19 finding already was. The only
version of this that closes the hole is one where the SHA never arrives as input at all.

**Passing `required_workflow` as a per-call argument instead of adapter configuration.** Would
let a runner-supplied document influence which workflow decides the gate, which is the same
category of mistake as letting it supply the SHA, just aimed at a different field.
