---
artifact: plan
stage: architecture
role: architect
gate: decision-record
---

# Plan: invoice lookup

## Approach

Consume the queue and index results asynchronously.

## Changes

| # | Change | Paths it may touch | Satisfies | Depends on |
|---|---|---|---|---|
| 1 | Add the queue consumer and index writer | src/queue/** | R1 | — |

## Sequence

Ship the consumer and index together; backfill once both are live.

## Risks

| Risk | First visible as | Response |
|---|---|---|
| backlog growth under sustained load | queue depth alert | scale consumers horizontally |

## Rollback

Disable the consumer; fall back to the spreadsheet until re-enabled.

## Out of plan

Nothing deliberately excluded.
