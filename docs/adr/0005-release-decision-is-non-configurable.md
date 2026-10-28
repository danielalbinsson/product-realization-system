# ADR-0005 — The human release decision is not configurable

- **Status:** accepted
- **Date:** 2026-10-28
- **Milestone:** M0

## Context

`lifecycle/stages.yaml` said of the release gate: *"This gate is not configurable to false."*

It was configurable to false. Review of PR #1 found that a target repository's
`.delivery/config.yaml` could set `release.enabled: false`, or `release.gate.blocking: false`,
and `tools/validate.py` accepted both and exited 0. The core's own stage definition could be
edited the same way with the same result, because the validator checked only
`human_decision.required` and never the gate's blocking status.

So the strongest guarantee in the system was a sentence in a comment. That is worse than no
guarantee, because a reader has no way to tell the two apart.

The cause is a seam that was otherwise working correctly. ADR-0001 makes configuration the
single place projects differ, and the schema expressed that uniformly — every stage got the
same permissive shape. Uniformity was the bug: one stage is not like the others.

A non-blocking release gate is the more dangerous of the two bypasses. Disabling the stage is
visible; demoting the gate leaves the stage running, still producing a release-readiness
record, while the release proceeds whether or not a human agreed. It reads as a tuning knob
and behaves as an override.

## Decision

**The release stage's human decision cannot be removed by configuration, at any layer.**

A project may tune `release.gate.thresholds` — what readiness means is genuinely
project-specific. A project may not set `release.enabled` to anything but `true`, and may not
set `release.gate.blocking` to anything but `true`. Omitting them is fine and inherits the
core's defaults, which block. Every other stage keeps the full configurability ADR-0001
grants, including being disabled.

**Enforced in three places, deliberately redundant:**

1. [`config/config.schema.json`](../../config/config.schema.json) — `release` is removed from
   the permissive `patternProperties` and given its own subschema pinning both fields to
   `const: true`.
2. [`tools/validate.py`](../../tools/validate.py) — `release_config_problems` and
   `release_core_problems` re-check the same invariant without reading the schema, and
   `release_core_problems` also guards the core's own `lifecycle/stages.yaml`.
3. [`tools/test_negative.py`](../../tools/test_negative.py) — asserts that every bypass is
   refused by **both** of the above, and that legitimate configuration still passes.

Redundancy is the point rather than an oversight. A single guard is one careless edit from
being gone, and the edit that removes it looks like a simplification. Two independent guards
mean a permissive change to either one leaves the other standing and turns the suite red.

## Consequences

The claim in `lifecycle/stages.yaml` is now true, and `tools/test_negative.py` is the evidence.
Nine release-gate cases run in CI, four of which must be **accepted** — without those the suite
could pass by freezing all configuration, which would break ADR-0001 in the course of
defending this ADR.

Two guards will drift apart eventually. When they do the suite fails, which is the intended
outcome: a disagreement between the contract and its second opinion is a thing to look at, not
a thing to average.

A project that genuinely must ship without a human in the loop cannot express that in
configuration. It is a core change, visible in a pull request against this repository and
subject to this ADR being superseded. That is the correct cost. The whole proposition of an
agent-operated lifecycle rests on a human holding the decision to ship; if that is negotiable
per project, it is not a property of the system.

`human_decision: "none"` — the shape every non-gated stage uses — now reports a clear problem
on the release stage. Before this change it raised `AttributeError` and crashed the validator.
CI would still have failed, but on a traceback rather than a finding, and a guard that is only
correct by crashing is one refactor from being incorrect silently.

## Alternatives rejected

**Fix the schema only.** Smallest diff, and it leaves the core's own `stages.yaml` editable —
moving the hole one layer up rather than closing it. It also makes the guarantee depend
entirely on a file whose permissiveness caused the defect.

**Fix the validator only.** Then the published contract still advertises the bypass as legal
configuration, and anything generating or completing config from the schema would offer it.

**Keep it as documentation and rely on review.** This is what we had. Review found it, but
only because a human read a 500-line pull request closely enough to notice a default. That is
not a control, it is a fortunate outcome.

**Make it configurable but emit a loud evidence event.** Consistent with ADR-0001's treatment
of overrides as counted rather than forbidden, and wrong here. Counting works for assumption
leaks, where the cost is drift that shows up later. The cost of a bypassed release decision is
an unreviewed deployment, which a number in a ledger does not undo.
