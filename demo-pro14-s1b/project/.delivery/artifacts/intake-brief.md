---
artifact: intake.brief
stage: outcomes
role: product-analyst
gate: outcome-reported
---

# Intake: invoice location

## What prompted this

Support spends two days locating invoices, forty times a week (problem-brief.md).

## What is being asked for

Keep invoice lookup fast as ticket volume grows.

## Who is asking, and who is affected

Support team; indirectly, customers waiting on an invoice-related reply.

## Prior iteration

- Previous iteration: this one
- What shipped: the queue consumer and search index
- What the measures showed: M1 moved as asked
- Why this follows from that: lookups now hit an index instead of a spreadsheet

## Constraints known at intake

Must not change the existing invoice intake API's external contract.

## Conclusion requested

proceed — the condition is evidenced and improving; start the next cycle at requirements for the support-facing search UI
