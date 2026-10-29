---
artifact: outcome-report
stage: outcomes
role: product-analyst
gate: outcome-reported
---

# Outcome report: <short name>

- **Released:** <date> · **Commit:** <SHA> · **Reported:** <date>

## Measures

<!--
  Every measure from the success-measures artifact, including the ones that did not move
  and the ones not yet observable. A measure dropped from this table is a target that
  stops being a target anyone remembers.

  `not yet observable, next check <date>` is a complete row. An empty row is not.
  satisfies: outcome-reported/every-measure-reported

  | id | Measure | Baseline | Now | Direction asked | Verdict |
  |---|---|---|---|---|---|

  Verdict: moved as asked | moved the wrong way | no change | not yet observable
-->

| id | Measure | Baseline | Now | Direction asked | Verdict |
|---|---|---|---|---|---|

## What the measures do not show

<!--
  Where a number moved for a reason other than this change, or did not move for a reason
  unrelated to it. The attribution problem, stated rather than glossed. Also note any
  measure that improved while the underlying condition did not — the failure mode the
  success-measures artifact predicted for it.
-->

## Process ledger

<!--
  Generated from this project's evidence trail, never written by hand (ADR-0003). Attach or
  embed the generated output; do not retype the numbers.
  satisfies: outcome-reported/ledger-attached

  Read at minimum:
    - lead time per stage, and where the elapsed time actually went
    - rework: which gate failed, how often, and what the failure was
    - human interventions by class — planned, expected, unplanned — and the unplanned ones
      by category (ADR-0006). The unplanned categories are the automation backlog.
    - cost per shipped change, with the caveat that it travels with
    - core overrides used: the count is the assumption-leak measure (ADR-0001)
-->

## What the process showed

<!--
  The interventions that should not have been needed, named individually with their
  category. This is the section the next iteration of the *system* comes from, as distinct
  from the next iteration of the product.

  A report with no unplanned interventions is either a very short piece of work or a trail
  nobody classified.
-->

## Caveat on this data

<!--
  Where the project was a validation project rather than a real engagement, say so. Measured
  process data from a disposable project is real but synthetic: it shows the shape of the
  loop and where humans get pulled in, not what a client engagement costs. That caveat
  travels with every ledger (ADR-0003).
-->

## Next intake

<!--
  What follows, as an intake brief (templates/intake-brief.md). "Stop, and why" is a
  complete answer and closes the loop.
  satisfies: outcome-reported/next-intake-produced
-->
