---
artifact: requirements
stage: requirements
role: product-analyst
gate: definition-of-ready
---

# Requirements: <short name>

<!--
  Derived from the problem brief. Every requirement traces back to a claim or an assumption
  in it; a requirement that traces to neither came from somewhere nobody can name.
-->

## Requirements

<!--
  One row per requirement. Keep them small enough that the acceptance condition is a single
  observable fact.

  `acceptance condition` is the load-bearing column. It must be falsifiable: something a
  test or an observation could show to be untrue. The verification gate counts coverage
  against exactly these ids, so a requirement without one cannot be verified, only asserted.

    weak:   "Search is fast."
    usable: "A search over 10k invoices returns within 1s at the 95th percentile."

  `traces to` cites the problem brief: C<n> for a claim, A<n> for an assumption. A
  requirement resting on an assumption is legitimate and worth seeing as such.
  satisfies: definition-of-ready/acceptance-condition-per-requirement
-->

| id | Requirement | Acceptance condition | Traces to | Priority |
|---|---|---|---|---|
| R1 | | AC-1: | C1 | must |

## Out of scope

<!--
  What this work will not do, as a list, including the things someone could reasonably have
  assumed were included. Naming only what is in scope defers the expensive disagreement to
  delivery.

  For each: one line on why, and whether it is "not now" or "not ever".
  satisfies: definition-of-ready/out-of-scope-stated
-->

## Constraints

<!--
  What the solution must hold true regardless of approach: compatibility, data handling,
  availability, anything the architecture stage is not free to decide away. Distinct from
  requirements — a constraint has no acceptance condition of its own, it bounds the others.
-->

## Open questions

<!--
  Questions whose answers would change a requirement, with who can answer each. If any of
  them blocks, this is what the approve-measures decision needs to see rather than a
  requirement written as if the answer were known.
-->
