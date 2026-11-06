# ADR-0008 — The candidate commit is one value the caller asserts, not something any stage derives

- **Status:** accepted — **amended 2026-11-05 (PRO-38, board review of PR #21)**, see
  *Amendment: `verification` must check its own assertion against the forge*. The amendment
  closes an enforcement gap in one stage; the decision below — that the candidate commit is a
  caller-asserted value, not derived — stands unchanged.
- **Date:** 2026-11-05
- **Milestone:** M1 (PRO-38, S2 continued)

## Context

`gates/release-readiness.yaml`'s `prior-gates-passed-on-commit` criterion states, in its own
`fails_when` prose: *"A gate result on the trail refers to a different commit than the one being
released, or a blocking gate has no `gate.evaluated` event at all for this change."* Read
literally, that is strict equality between every prior blocking stage's recorded `commit` and the
commit named on the release. PR #20 implemented exactly that — `delivery/runners/release.py`'s
`evaluate_gate` fails closed on a missing, absent, or mismatched `commit` — but at the time none
of `discovery`, `requirements`, `architecture`, `implementation` or `verification` stamped
`commit` on their own `gate.evaluated` events, so the criterion correctly reported every one of
them as unproven on every real run. The board kept S2 open specifically to close that gap and
asked that the model, not just the plumbing, be decided and written down, because strict equality
runs into two real tensions rather than being a pure wiring exercise:

1. **`discovery`, `requirements` and `architecture` run before any code exists.** There is no
   commit for them to read off a diff, a build, or a CI run — unlike `verification`, which at
   least has a PR head to point at.
2. **`verification` stamps the commit it read CI on — the forge's live PR head at the time of
   that call.** If what ships is a different commit (a non-fast-forward merge commit created at
   merge time), that SHA literally differs from the one `verification` tested, even when the
   merge is clean and introduces no new, unreviewed tree content.

Neither tension has a answer inside `prior-gates-passed-on-commit` itself — they are about what
"the commit" means for the five stages that never had one wired through, not about how the
criterion compares two SHAs once it has them both.

## Decision

**The candidate commit is a single value, named once per work item by whoever is driving that
work item's lifecycle run, and passed unchanged into every one of that work item's seven
`stage_runner.run_stage(..., commit=...)` calls.** No stage derives it from its own artifact,
inspects a repository, or asks a forge for it. This is not a new discipline invented for this
fix — it is the discipline `release`'s own `request_key` (`approve-release:{doc.commit}`) has
used since PRO-38's first half: the commit is the caller's assertion, the same way `request_key`
itself is the caller's assertion (`delivery/stage_runner.py`'s `DecisionRequest` docstring).
`prior-gates-passed-on-commit` simply extends that existing assertion discipline to the other
five stages rather than inventing a second one next to it.

Concretely: `discovery.run`, `requirements.run`, `architecture.run` and `implementation.run` each
gained a required `commit: str` parameter, forwarded straight to `stage_runner.run_stage`.
`verification.run` already had `VerificationInput.commit` (the commit its CI section is about)
and now forwards it the same way. None of the five inspects, parses, or validates the commit
beyond what `stage_runner.run_stage` already does (nothing — `commit` is an opaque string at that
layer; `gates/gate-result.schema.json`'s pattern constrains its *shape* when the gate result is
written and validated, same as it already did for `release`).

### Resolving tension 1: pre-implementation stages have no SHA of their own

They stamp the orchestrator's assertion anyway. `discovery`, `requirements` and `architecture`
are being run *in service of* a specific candidate change — the orchestrator driving the
lifecycle knows which one (the branch, the PR, the work item) the same way it already knows
`work_item` — so naming the candidate commit for them is no stranger than naming `work_item` for
them, even though neither is "read off" anything either stage's own artifact contains.

**Consequence, stated plainly rather than routed around:** if the commit changes after an early
stage already ran — a rebase, a late amend, a force-push to the PR branch — that stage's
previously-recorded `gate.evaluated` no longer matches the new candidate, and
`prior-gates-passed-on-commit` correctly reports it as unproven until the stage is re-run against
the new commit. This is not a false positive and this ADR does not carve out an exception for
early stages on the grounds that re-running them is inconvenient: `gates/release-readiness.yaml`'s
own prose names "gates passing on an earlier commit of the same branch" as "the common version of
this failure and the easiest to miss," and a changed commit after `discovery` ran is exactly that
failure, just earlier in the lifecycle than the `verification`-vs-`implementation` case PR #20
first caught it in.

### Resolving tension 2: verification's commit vs. the commit that ships

This ADR does **not** teach `prior-gates-passed-on-commit` any notion of "a clean fast-forward
merge is equivalent to its head" or any other git-ancestry equivalence. Building that would mean
reading repository history inside a gate criterion that today reads only the evidence trail — a
materially larger piece of work than threading a parameter through five call sites, and exactly
the kind of design argument the board's brief flagged as the board's call, not a line item inside
a commit. Two supported paths exist instead, both achievable without new machinery:

- **Ship via a fast-forward or rebase merge.** Neither creates a new commit — the SHA that lands
  on the target branch *is* the SHA `verification` already tested, so strict equality holds
  without anything special. `demo-pro14-s2/` takes this path: one candidate commit, asserted once
  by the generating script, threaded unchanged through all seven stages.
- **Re-run (or re-stamp) `verification` against the actual merge commit before `release` runs**,
  if a project's process genuinely produces a new SHA at merge time. `prior-gates-passed-on-commit`
  then has a real `gate.evaluated` event for that exact commit to check, the same as any other
  stage. Skipping this and naming the merge commit to `release` anyway is not a gap in the
  criterion — it is the criterion doing exactly what it is for: reporting, correctly, that
  `verification` was never proven against the commit being released.

## Consequences

- `discovery.run`, `requirements.run`, `architecture.run` and `implementation.run` each take a
  new required `commit: str`. Existing callers (tests, any orchestrator) must supply one; there
  is no default, so a caller cannot silently skip provenance for a stage by omission the way an
  optional parameter would invite.
- `verification.run` forwards `VerificationInput.commit`, previously rendered into
  `test-report.md` for human context only and never forwarded to the trail.
- `demo-pro14-s2/` is regenerated end to end: one real project, one candidate commit, all seven
  stages run for real by their runners (not hand-seeded), `prior-gates-passed-on-commit` passing
  because every prior stage actually ran on that commit — closing the staleness this evidence's
  own README previously documented against itself.
- `prior-gates-passed-on-commit`'s strict-equality behaviour is unchanged by this ADR. Nothing
  about the criterion was loosened to make a demo pass; the fix is entirely in getting five more
  runners to supply the provenance the criterion was already, correctly, demanding.

## Amendment: `verification` must check its own assertion against the forge (2026-11-05, board review of PR #21)

**What was wrong.** The decision above says every stage stamps the candidate commit as "one
value the caller asserts," and that none of the five non-`verification` stages can do better,
because none of them has any way to check that assertion against anything external —
`discovery`, `requirements` and `architecture` run before code exists, and `implementation` has
no forge call of its own. `verification` is different: it already asks the forge, by PR number,
for the PR's live head (`gates/verification.yaml`'s `ci-green-on-head`). PR #21 as first written
did not use that fact — it called the forge to decide whether CI was green, and separately
stamped `doc.commit` onto the trail as the candidate, and never compared the two. The board's
independent reproduction: a seven-stage run where every stage, `verification` included, asserts
candidate commit B, while the forge's actual live head is a different commit, A. `verification`
recorded `pass`/B anyway — true to the letter of "the caller asserts it," but false to the fact
that this was the one stage with an independent way to know better and did not use it. `release`'s
`prior-gates-passed-on-commit` then read that recorded `pass`/B at face value, because nothing
upstream of it had ever lied before.

**Why this is an amendment, not a reversal.** The decision that the candidate commit is a
caller-asserted value, threaded unchanged through every stage, still holds — `discovery` through
`implementation` still have no way to check it and still don't try. What changes is narrower:
`verification` already holds a second, independent source of truth about one specific commit (the
forge's live head) every time it runs, and from here on it is obligated to use it, because
not using it means its own CI check is answering a question about a commit it was never asked
to verify against the commit the trail says it did verify.

**The fix.** `delivery.runners.verification._evaluate_ci_green_on_head` takes the candidate
commit as a third explicit parameter — reaching it the same way `pr_number` already does, never
through `VerificationInput` or the rendered document — and checks it against the forge-resolved
`head_sha` before it looks at status or conclusion at all. No candidate given is `blocked` (the
same "nothing to ask about" shape `pr_number`'s own absence already had); a candidate that
disagrees with the live head is `fail`, not `blocked`, because the forge did answer — it just
answered about a different commit than the one this call claims to be verifying. See
`delivery/runners/verification.py`'s docstring and `gates/verification.yaml`'s `ci-green-on-head`
`fails_when` prose for the detail; `tools/test_forge_port.py` and
`tools/test_seven_stage_candidate_commit.py` carry the matching accept/reject cases, the latter
reproducing the board's exact seven-stage scenario end to end.

**What this does not fix, and does not claim to.** `discovery`, `requirements`, `architecture`
and `implementation` still cannot be checked against anything external — this amendment does not
give them one. A caller that asserts a wrong candidate commit to one of those four stages is
still only caught the way the original ADR always caught it: by a later stage's prior-gate scan
at `release` noticing the trail disagrees with itself, not by the stage in question knowing
better. That asymmetry is real, is a property of which stages happen to talk to a forge, and is
not this amendment's to resolve.

## Alternatives rejected

**Relax `prior-gates-passed-on-commit` to accept "no commit recorded" as a pass for stages that
historically never stamped one.** Rejected outright — this is the fabricated-CI failure shape one
level up (PR #19) and the hand-seeded-fixture shape one level up again (PR #20's own deliverable
4): asserting a gate was proven against a commit when the trail does not show that. The board's
brief named this exact move as the one not to make.

**Teach the criterion git ancestry, so a merge commit whose parents include a verified commit
counts as "the same" commit.** Rejected as out of scope for this fix: it requires this gate to
read a repository, not just the evidence trail, which is a structurally different and larger
change (the same category of reasoning ADR-0007 used to give the forge its own port rather than
widen `OrchestrationPort`). If a future need makes this worth doing, it is its own ADR against
its own estimate, not folded in here.

**Derive each early stage's "commit" from something indirect — a timestamp, a trail sequence
number, a digest of the stage's own artifacts.** Rejected because it invents a second notion of
commit identity next to the one `release`'s `request_key` already established, for no benefit:
`prior-gates-passed-on-commit` needs to compare against the literal commit being released, and
nothing indirect compares honestly against that without first being translated back into a real
SHA — at which point the orchestrator was the one holding that SHA all along.
