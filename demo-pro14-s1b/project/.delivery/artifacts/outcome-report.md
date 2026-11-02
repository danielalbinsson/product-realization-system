---
artifact: outcome-report
stage: outcomes
role: product-analyst
gate: outcome-reported
---

# Outcome report: invoice location

- **Released:** 2026-11-02 · **Commit:** e8c2f91 · **Reported:** 2026-11-02

## Measures

| id | Measure | Baseline | Now | Direction asked | Verdict |
|---|---|---|---|---|---|
| M1 | Median time for support to locate an invoice | 2 days | 35 minutes | decrease | moved as asked |

## What the measures do not show

Support also closed a backlog of stale tickets this period, which independently shortens the measured median.

## Process ledger

> Measured process data from disposable validation projects is real but synthetic (ADR-0003): it shows the shape of the loop and where humans get pulled in, not what a client engagement costs.

- Generated at: `2026-11-02T09:40:00Z`
- Trail: `demo-pro14-s1b/project/.delivery/evidence/trail.jsonl`
- Project key(s): pro27-demo
- Events measured: 20 (lines read: 20)

## Elapsed time, end to end

- First event: `2026-11-02T09:27:42Z`
- Last event: `2026-11-02T15:55:10Z`
- Duration: 23,248.0s

## Lead time per stage

| Stage | Completed | Mean duration | Incomplete (never exited) |
|---|---|---|---|
| discovery | 1 | 0.0s | — |
| requirements | 0 | — | — |
| architecture | 1 | 0.0s | — |
| implementation | 1 | 0.0s | — |
| verification | 1 | 0.0s | — |
| release | 0 | — | — |
| outcomes | 0 | — | `pro14-s1b-run-0001` entered `2026-11-02T15:55:10Z` |

## Rework rate

- `rework.started`: 0 against 5 stage entries — rate 0.0%

## Defect escape (gate failures, weighted by how late the stage was)

- Failing gates: 0, weighted total: 0

| Stage | Failures | Weight | Weighted |
|---|---|---|---|
| discovery | 0 | 0 | 0 |
| requirements | 0 | 0 | 0 |
| architecture | 0 | 0 | 0 |
| implementation | 0 | 0 | 0 |
| verification | 0 | 0 | 0 |
| release | 0 | 0 | 0 |
| outcomes | 0 | 0 | 0 |

## Human interventions — count and location

Total: 0

- Planned (required decisions): 0
- Expected (optional consultations): 0
- Unplanned: 0

## Cost per shipped change

No cost samples on this trail — this column is empty, not zero (ADR-0003).

## Override count

- Distinct overrides in use: 0

## What the process showed

No unplanned interventions this iteration.

## Caveat on this data

This is a demonstration project; the numbers are illustrative, not measured against a real support queue.

## Next intake

See .delivery/artifacts/intake-brief.md: conclusion **proceed**.
