---
artifact: outcome-report
stage: outcomes
role: product-analyst
gate: outcome-reported
---

# Outcome report: paperclip adapter wiring demo v2

- **Released:** 2026-11-10 · **Commit:** 123f5d1b06f947aa423ffb2d8e19c69d0af12698 · **Reported:** 2026-11-10

## Measures

| id | Measure | Baseline | Now | Direction asked | Verdict |
|---|---|---|---|---|---|
| M1 | time spent on the condition | steady at the current level | measurably lower | decrease | moved as asked |

## What the measures do not show

This is one iteration's reading.

## Process ledger

> Measured process data from disposable validation projects is real but synthetic (ADR-0003): it shows the shape of the loop and where humans get pulled in, not what a client engagement costs.

- Generated at: `2026-11-10T19:39:14Z`
- Trail: `/Users/tommyalbinsson/.paperclip/instances/default/projects/48a6d3ea-db4a-422b-a420-9dcbdda5266e/fea9cefb-17a8-476c-b8ed-7c3f4136ec65/_default/demo-pro44-live/project/.delivery/evidence/trail.jsonl`
- Project key(s): delivery-run
- Events measured: 33 (lines read: 33)

## Elapsed time, end to end

- First event: `2026-11-10T11:42:31Z`
- Last event: `2026-11-10T19:39:14Z`
- Duration: 28,603.0s

## Lead time per stage

| Stage | Completed | Mean duration | Incomplete (never exited) |
|---|---|---|---|
| discovery | 1 | 0.0s | — |
| requirements | 1 | 5,184.0s | — |
| architecture | 1 | 0.0s | — |
| implementation | 1 | 0.0s | — |
| verification | 1 | 0.0s | — |
| release | 1 | 23,419.0s | — |
| outcomes | 0 | — | `pro44-live-demo-v2` entered `2026-11-10T19:39:14Z` |

## Rework rate

- `rework.started`: 0 against 7 stage entries — rate 0.0%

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

Total: 2

- Planned (required decisions): 2
- Expected (optional consultations): 0
- Unplanned: 0

### Planned — by decision

- `approve-measures`: 1
- `approve-release`: 1

**requirements** (1):
- `pro44-live-demo-v2` at `2026-11-10T13:08:55Z`: None

**release** (1):
- `pro44-live-demo-v2` at `2026-11-10T19:39:14Z`: None

## Cost per shipped change

No cost samples on this trail — this column is empty, not zero (ADR-0003).

## Override count

- Distinct overrides in use: 0

## What the process showed

No unplanned interventions this iteration.

## Caveat on this data

Numbers come from the team log.

## Next intake

See .delivery/artifacts/intake-brief.md: conclusion **proceed**.
