# Milestones

Historical original plan. Its feature descriptions and state labels are not a current implementation inventory. See [current status](current-status.md) for observed capability, tests and remaining validation; no milestone completion is inferred solely from implemented code.

| | Milestone | Exit condition | State |
|---|---|---|---|
| M0 | Foundations | repo exists, architecture ADRs merged, evidence schema fixed, CI green | **in progress** |
| M1 | The smallest working lifecycle | one shipped change on validation project A, complete evidence trail, generated ledger, written list of every human intervention | not started |
| M2 | Prove reuse | validation project B running the lifecycle by configuration, measured apply cost, honest core-diff report | not started |
| M3 | Harden, document, publish v0.1 | tagged v0.1, usage guide, portability map, comparative ledger, recommendation | not started |

## What M0 deliberately does not build

The seven stages are **declared** in `lifecycle/stages.yaml` with their inputs, outputs,
gates and decision points. They are not implemented. Neither is the `apply` CLI, nor either
orchestration adapter.

That is the point of the milestone. M0's output is the set of decisions everything later is
judged against, and building the implementations first is the reliable way to end up with a
seam that nobody respects. The checks in `tools/` exist so the decisions are enforced from
the first commit rather than asserted in a document.

## The number that decides whether this worked

At M2: **how many lines of the core have to change to accept validation project B.**

A core that needs substantial surgery has leaked project A's assumptions, which means
ADR-0001 was wrong. That outcome gets reported as a finding and the ADR gets superseded. It
does not get explained away.

## Known weakness, recorded in advance

In M1 the agent that builds the system is also the agent implementing inside the validation
run — a system validated by its own author, which is weak evidence. The quality and security
reviewer provides partial independence. The stronger answer is a separate delivery engineer
at M2 who did not build the system, so the second validation is run by someone the system
has to actually work for. That hire is made on M1's evidence rather than guessed at now.


## Current evidence map — 2026-11-25

The table above preserves the original roadmap states. It must not be used as a present-day feature inventory.

| Milestone | Current evidence and remaining condition |
| --- | --- |
| M0 foundations | Core assets, runners and the local coordinator exist; original release/CI criteria are not automatically re-certified by implementation |
| M1 working delivery | One real CLI feature reached independent QA and human acceptance after recorded interventions; this is not a claim of a published change or a complete seven-stage lifecycle ledger |
| M2 reuse | A different technology/product was exercised, but required a reusable loopback capability; configuration-only second-product reuse and measured apply cost remain to be demonstrated |
| M3 harden/publish | No tagged framework release or public-product distribution is claimed. VERSION remains the existing development prerelease |

See [current status](current-status.md) and the [pilot report](exact-port-pilot.md) for actual commands, results and limits.
