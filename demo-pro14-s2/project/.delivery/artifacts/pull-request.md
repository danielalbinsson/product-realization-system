---
artifact: pull-request
stage: implementation
role: implementer
gate: change-scope
---

# Add the invoice-lookup queue consumer

## What this change does

Adds a consumer that processes queued invoice lookups asynchronously and writes the search index.

## Plan reference

- Plan change: #1
- Satisfies: R1, R2
- ADR: ADR-0001

## Paths touched, against the plan

| Path | In plan? | Why, if not |
|---|---|---|
| src/queue/consumer.py | Yes | — |
| src/queue/__init__.py | Yes | — |

## How this was verified

Ran `npm test` and `npm run lint`; both green.

## What a reviewer should look at first

The backpressure handling in consumer.py and index-write ordering.

## Not in this change

Producer-side changes; tracked as a separate plan entry.
