---
artifact: pull-request
stage: implementation
role: implementer
gate: change-scope
---

# <change #n from the plan>: <what it does>

<!--
  The pull request body. One pull request per planned change — a core convention
  (policies/guardrails.yaml), not a style preference: it is what keeps a review, a gate
  result and an evidence trail pointing at the same unit of work.

  Agents open pull requests. A human merges.
  satisfies: change-scope/conventions-satisfied
-->

## What this change does

<!-- Two or three sentences, in terms of behaviour rather than files. -->

## Plan reference

<!--
  - Plan change: #<n>
  - Satisfies: R<n>, R<n>
  - ADR: <the ADR that chose this approach>

  A pull request with no plan entry behind it is either unplanned work or a plan that was
  not updated. Both are findings; neither is fixed by omitting this section.
-->

## Paths touched, against the plan

<!--
  The declared path list from the plan, and anything the diff touches outside it. The
  change-scope gate computes this independently — stating it here is so a reviewer sees the
  same thing the gate does, and so a deliberate excursion carries its reason next to it.
  satisfies: change-scope/paths-within-plan

  | Path | In plan? | Why, if not |
  |---|---|---|
-->

| Path | In plan? | Why, if not |
|---|---|---|

## How this was verified

<!--
  What was run and what it showed. Commands come from `.delivery/config.yaml` (`ci.test`,
  `ci.lint`) — name the command and the result, not the toolchain.

  This is the implementer's own check. The verification stage reviews it independently and
  is not bound by it.
-->

## What a reviewer should look at first

<!--
  The part most likely to be wrong, and why. A pull request that points only at its happy
  path is asking for approval rather than review.
-->

## Not in this change

<!-- What a reader might expect to find here and will not, and where it is instead. -->
