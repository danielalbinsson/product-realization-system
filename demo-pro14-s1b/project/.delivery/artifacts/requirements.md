---
artifact: requirements
stage: requirements
role: product-analyst
gate: definition-of-ready
---

# Requirements: invoice location

## Requirements

| id | Requirement | Acceptance condition | Traces to | Priority |
|---|---|---|---|---|
| R1 | A search over the invoice index returns matching results quickly enough to replace the spreadsheet. | AC-1: A search over the index returns within 1s at the 95th percentile. | C1 | must |

## Out of scope

Bulk re-indexing of invoices older than two years — not now; the spreadsheet already excludes them.

## Constraints

Must not change the existing invoice intake API's external contract.

## Open questions

None outstanding.
