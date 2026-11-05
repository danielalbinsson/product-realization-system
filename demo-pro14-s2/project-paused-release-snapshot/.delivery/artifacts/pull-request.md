---
artifact: pull-request
stage: implementation
role: implementer
gate: change-scope
---

# Add the queue consumer and search index

## What this change does

Adds a consumer that processes queued invoice lookups asynchronously and writes results to a small search index support can query directly.

## Plan reference

- Plan change: #1
- Satisfies: R1, R2
- ADR: ADR-0001

## Paths touched, against the plan

| Path | In plan? | Why, if not |
|---|---|---|
| src/queue/consumer.py | Yes | — |
| src/queue/__init__.py | Yes | — |
| src/search/index.py | Yes | — |

## How this was verified

Ran `npm test` and `npm run lint`; both green against the plan's declared paths.

## What a reviewer should look at first

The backpressure handling in consumer.py under a simulated burst.

## Not in this change

The support-facing UI for the new search index; tracked as a separate plan entry.
