---
artifact: plan
stage: architecture
role: architect
gate: decision-record
---

# Plan: invoice lookup

## Approach

A queue decouples intake from processing so bursts are absorbed rather than timed out; the consumer writes to a small search index support queries directly.

## Changes

| # | Change | Paths it may touch | Satisfies | Depends on |
|---|---|---|---|---|
| 1 | Add the queue consumer and search index | src/queue/**; src/search/** | R1, R2 | — |

## Sequence

Single change; no ordering constraint against other work.

## Risks

| Risk | First visible as | Response |
|---|---|---|
| Queue backlog grows unbounded under sustained load | consumer lag metric rising | add backpressure and alert on lag |

## Rollback

Disable the consumer and fall back to the existing spreadsheet; the queue itself is additive.

## Out of plan

Nothing deliberately excluded.
