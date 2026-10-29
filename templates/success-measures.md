---
artifact: success-measures
stage: requirements
role: product-analyst
gate: definition-of-ready
decision: approve-measures
---

# Success measures: <short name>

<!--
  What this work will be judged against. The outcomes stage reports against exactly this
  list, including the measures that have not moved and the ones not yet observable.

  This artifact is the subject of the `approve-measures` human decision (ADR-0006). The
  sponsor is approving these specific statements, so write them as if they will be quoted
  back — they will be.
-->

## Measures

<!--
  One row per measure. Every column is required; the gate checks three of them.

  source     — where the number comes from, specifically enough that someone else could
               fetch it. "Analytics" is not a source; a named dashboard, query or log is.
  baseline   — today's value. "Unknown" is permitted only with a plan in the next column
               for establishing it before release; a blank is not.
  direction  — increase / decrease / maintain.
  by when    — when the measure is expected to be observable. Some will not be by the time
               the outcome report is written, and saying so now prevents the report quietly
               dropping them later.
  satisfies: definition-of-ready/measure-has-source-baseline-direction
-->

| id | Measure | Source | Baseline | Direction | Target | By when |
|---|---|---|---|---|---|---|
| M1 | | | | | | |

## How each measure could mislead

<!--
  One line per measure: the way it could improve while the actual condition got worse.
  Every measure has one. A measure whose failure mode nobody can name has not been thought
  about, and it is the one that will be optimised against.
-->

## What we are not measuring

<!--
  Things that matter but will not be measured here, and why — too slow, too expensive, no
  source. Stating them stops the measured set from being read as the complete set.
-->

## Process measurement

<!--
  Not configured here. Lead time, rework, defect escape, intervention count and cost come
  from the evidence trail and ship in the core (ADR-0003). Do not restate them as product
  measures; they are produced whether or not anyone asks.
-->
