---
artifact: success-measures
stage: requirements
role: product-analyst
gate: definition-of-ready
decision: approve-measures
---

# Success measures: invoice lookup

## Measures

| id | Measure | Source | Baseline | Direction | Target | By when |
|---|---|---|---|---|---|---|
| M1 | Median invoice lookup resolution time | support shift log | 2 days | decrease | under 1 hour | 2026-12-15 |
| M2 | Invoice lookup requests handled without escalation | helpdesk export | unknown — not tracked today; will be established from the first two weeks post-release | increase | 90% | 2026-12-15 |

## How each measure could mislead

M1 could drop because fewer people ask at all, not because lookups got faster. M2 could rise because support stops escalating difficult cases rather than resolving them faster.

## What we are not measuring

Qualitative satisfaction with the search experience.

## Process measurement

Not configured here. Lead time, rework, defect escape, intervention count and cost come from the evidence trail and ship in the core (ADR-0003).
