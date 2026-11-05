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
| R1 | Support can search invoices by customer or invoice number | AC-1: a search over 10k invoices returns within 1s at the 95th percentile | C1 | must |
| R2 | Search results reflect lookups processed within the last 5 minutes | AC-2: a lookup processed more than 5 minutes ago always appears in search results | A1 | must |

## Out of scope

The support-facing UI redesign is not in scope; tracked as a separate plan entry. Bulk export of lookup history is not in scope for this iteration.

## Constraints

Must not change the invoice API's external contract.

## Open questions

None.
