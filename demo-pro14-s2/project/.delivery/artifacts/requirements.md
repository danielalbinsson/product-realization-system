---
artifact: requirements
stage: requirements
role: product-analyst
gate: definition-of-ready
---

# Requirements: invoice lookup

## Requirements

| id | Requirement | Acceptance condition | Traces to | Priority |
|---|---|---|---|---|
| R1 | Support can look up an invoice by order id in under 1s | AC-1: a search returns within 1s | C1 | must |
| R2 | Support can look up an invoice by customer email in under 2s | AC-2: a search returns within 2s | C1 | must |

## Out of scope

Bulk export is not covered.

## Constraints

Must work within existing infra; no new managed services.

## Open questions

None.
