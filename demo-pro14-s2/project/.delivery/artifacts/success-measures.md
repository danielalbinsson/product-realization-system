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
| M1 | p95 invoice lookup latency | dashboard | 2 days (manual) | decrease | 1 hour | 2026-12-01 |

## How each measure could mislead

A cached result could look fast without the index existing yet.

## What we are not measuring

Support headcount.

## Process measurement

Not configured here. Lead time, rework, defect escape, intervention count and cost come from the evidence trail and ship in the core (ADR-0003).
