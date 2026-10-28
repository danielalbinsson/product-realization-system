# Milestones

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
