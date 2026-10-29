---
artifact: problem-brief
stage: discovery
role: discovery-analyst
gate: evidence-sufficiency
---

# Problem brief: <short name>

## The condition

<!--
  One or two sentences describing an observed user or business condition. Not a solution,
  not a feature, not a technology.

    condition:  "Support handles ~40 invoice-location requests a week; median resolution 2 days."
    solution:   "We need invoice search."

  If the intake named a solution, state the condition that solution was reaching for, and
  say in Assumptions below that the connection between the two is not yet evidenced.
  satisfies: evidence-sufficiency/problem-is-a-condition
-->

## Who this affects, and how much

<!--
  Which population, how many, how often, and what it currently costs them. Each figure is a
  claim and needs a row in the evidence log.
-->

## Claims

<!--
  Every factual statement this brief rests on, as a numbered list. One line each. Every
  claim must be traceable to a row in the evidence log by id.
  satisfies: evidence-sufficiency/evidence-per-claim

  | # | Claim | Evidence |
  |---|---|---|
  | C1 | <claim> | E1, E3 |
-->

| # | Claim | Evidence |
|---|---|---|

## Assumptions

<!--
  Everything believed but not evidenced. Each one needs what would falsify it and what it
  would cost to find out — an assumption with no falsifier is a belief being laundered.

  A brief with no assumptions has almost certainly hidden them. Say so if the list is
  genuinely empty and explain why.
  satisfies: evidence-sufficiency/assumptions-declared

  | # | Assumption | What would falsify it | Cost to check |
  |---|---|---|---|
-->

| # | Assumption | What would falsify it | Cost to check |
|---|---|---|---|

## What is already true

<!--
  Existing behaviour, systems or workarounds in this area. The most common discovery finding
  is that something already does part of this, badly or invisibly.
-->

## Why now

<!-- What changes if this waits a quarter. "Nothing" is a legitimate and useful answer. -->

## Recommendation

<!--
  One of: proceed to requirements / gather more evidence (naming which) / stop.
  A discovery that cannot recommend stopping is not discovery.
-->
