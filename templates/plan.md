---
artifact: plan
stage: architecture
role: architect
gate: decision-record
---

# Plan: <short name>

<!--
  How the decided approach becomes a sequence of reviewable changes. The plan is read twice
  by a machine: the implementation gate checks the diff against each change's declared
  paths, and the verification gate reads the requirements each change claims to satisfy.
  Vague entries here become ungated work later.
-->

## Approach

<!-- Two or three sentences. The shape of the solution, with a pointer to the ADR that chose it. -->

## Changes

<!--
  One row per change, each small enough that a single review can carry it — a reviewer
  should be able to hold the whole diff in their head and say yes or no without trusting it.

  `paths` is the declared file list, globs allowed. The change-scope gate compares the diff
  against exactly this and fails on anything outside it, so the list is a commitment rather
  than an estimate. Generated files the toolchain writes without being asked (lockfiles,
  generated clients) belong in the list explicitly.

  `satisfies` cites requirement ids. A change satisfying nothing should say why it is in
  the plan — refactors and groundwork are legitimate and should be visible as such.
  satisfies: decision-record/plan-decomposes-to-reviewable-changes
-->

| # | Change | Paths it may touch | Satisfies | Depends on |
|---|---|---|---|---|
| 1 | | | R1 | — |

## Sequence

<!--
  The order, and what forces it. Where two changes are independent, say so — the sequence
  is a constraint and an unnecessary one costs elapsed time for nothing.
-->

## Risks

<!--
  One row per risk: what could go wrong, how it would first become visible, and what the
  response is. A risk with no detection signal is one that will be discovered by its
  consequences.
-->

| Risk | First visible as | Response |
|---|---|---|

## Rollback

<!--
  How this is undone after release. The release gate reads the release note for this, but
  the time to work it out is while the approach is still being chosen — a plan whose
  rollback is "restore from backup" has made a decision without noticing.
-->

## Out of plan

<!--
  Work this plan deliberately does not do, and what would trigger it. The change-scope gate
  will refuse it in the diff; recording it here is what makes that refusal a known boundary
  instead of a surprise.
-->
