# Exact-port real product pilot: accepted

Final status: **human acceptance recorded**, 2026-11-24. Candidate `c9a8cc706b0f3e909c5191a40e1a3462481246f2b97c8ee5e9921ac784bdcc6e`. The accepted result is local source and build output; no feature commit, remote, push, merge, deployment or publication occurred.

## Delivered feature and evidence

NoShitSherlock now supports `sherlock list --port PORT` and `sherlock watch --port PORT`, with optional JSON. It matches observed numeric TCP listener ports exactly, composes with existing filters, preserves grouped/tree context and existing schemas, validates range/repeated/missing values, and documents the flag. GUI and stopping behavior are unchanged.

Actual frozen host checks passed: formatting, locked offline Clippy and locked offline tests. Final test total: **38 passed**, with one ignored helper test entry explicitly launched by the integration fixture. Independent QA passed all ten criteria, including bounded direct-child reaping and ancestry/project checks for every additional context record.

A source-file manifest confirmed each test follow-up changed only tests/process_flow.rs relative to its incoming candidate. Root did not hand-edit feature/test code outside the coordinator. Local release CLI and bundle executable match SHA256 `ef594688cd2df98159bd9cab8c31469a105a9e7655f5e4a5ba1443914bab16d8`; operator packaging left the candidate source fingerprint unchanged. Packaging was a separate manual operator action, not a frozen check.

## Preserved run history

| Work item | Final saved status | Role calls | Fix rounds |
| --- | --- | --- |
| exact-port-001 | awaiting_scope | 1 | 0 |
| exact-port-002 | blocked | 7 | 2 |
| exact-port-cleanup-001 | blocked | 2 | 0 |
| exact-port-context-001 | accepted | 5 | 1 |

Total: 15 actual local role invocations across four work items, including the initial unapproved proposal and explicitly authorized repair follow-ups. The accepted final run used 5 of 5 role calls and 1 of 1 automatic fixes. Earlier blocked records were not rewritten, their limits were not reset, and their failed checks/findings remain intact. [Machine-readable observed summary](exact-port-pilot-results.json).

## Human decisions and operator work

The user explicitly approved: the feature concept; local Git repository/baseline creation; exact-port-002 scope; the bounded cleanup follow-up; its exact generated scope; the bounded context repair; its exact generated scope; and final candidate acceptance. Exact scope and candidate decisions are persisted by the coordinator. Setup/continuation authorization also remains in the chat record. Local actor attribution is not independent authentication proof.

Operator work included repository setup, request/check selection, the shared loopback-sandbox prerequisite and its independent review, source-manifest observation and local packaging. The root operator did not implement product changes by hand, silently retry blocked work or raise saved bounds. This is an accepted real-feature pilot with recorded intervention, not evidence of fully unattended software delivery.

## Contributions and next automation work

- Implemented explicit frozen --check-network loopback with managed proxy enforcement, empty external allowlist and unchanged no-network defaults/role permissions. Independent checks: 30 coordinator tests, 21 adapter tests and 17 real sandbox assertions. [QA](loopback-check-qa.md).
- Learned that engineer roles need trusted feedback from frozen host-only integration checks before submitting final reports. A future interface must execute only approved check identities, preserve sandbox/candidate bindings and never execute arbitrary model-proposed argv. Not implemented here.
- Zero-fix runs stop at a first integration mismatch. Choose bounds appropriate to a host-only integration change; do not bypass the stop when it happens. A future reviewable amendment flow could reduce repeated proposal work without silently raising bounds. Not implemented here.
- Fixture helpers need explicit ownership and bounded checked teardown; assert tree-context contracts and observed relationships rather than incidental single-element arrays.
- Reusable automatic per-file baseline manifests and optional packaging checks would reduce manual observation. Not implemented here.

The calendar pilot/live Vklass source coverage, configuration-only second-product reuse, Linux runtime, release/CI integration and public distribution remain unproven or outside this pilot. Raw logs remain private in product Git metadata. The original blocked-run report below remains historical evidence.

---

## Original blocked-run report

# Exact-port real product pilot

Status: **blocked at approved bounds**, 2026-11-24. This is observed local execution, not a demo or an accepted feature.

## Setup and scope

The user authorized the product feature, explicitly authorized a local repository/baseline commit, and later approved the generated exact scope hash. The product baseline is b8b4a9f, with no remote. The first unapproved lead proposal (exact-port-001) is preserved; preflight then required a real loopback-verification capability.

The reusable framework contribution is explicit frozen --check-network loopback. Default checks still deny network; role policies remain unchanged. Independent verification passed 30 coordinator tests, 21 adapter tests and 17 actual sandbox assertions. All33 existing product tests passed under the new wrapper. See [loopback QA](loopback-check-qa.md).

## Actual coordinated run

Run exact-port-002 used the approved definition, three frozen Cargo checks, a loopback-only policy,7 role-call maximum and2 fix rounds. It invoked actual local Codex roles in order: product lead, engineer, QA, engineer, QA, engineer, QA. Both fix cycles were automatically driven by concrete QA findings.

The feature implementation covers CLI-only --port filtering in list/watch, numeric validation, existing filters, JSON and tree context, help/README and real two-server/watch tests. No product feature edits were made by the root operator outside the coordinator.

Final frozen host checks all exited0: formatting, locked offline Clippy and locked offline tests. Tests:37 passed plus1 normally ignored helper entry that the integration fixture explicitly launches. These results do not override independent QA.

## Remaining finding

QA verdict: changes_requested. Six of seven acceptance criteria passed; fixture cleanup remains deficient. If a helper-owning fixture stalls and both it and its helper are killed, the parent cannot reap the helper; the harness waits only for its direct child. Some cleanup signal/wait outcomes are ignored, and the stalled-fixture regression does not cover the nested-helper case.

The coordinator correctly stopped: `Fix-round limit reached: Independent QA requested changes or did not pass all criteria.`. Final source candidate: `abb0a2fc1da7d1038919c17d7d00fecb11e84d23299189e7737b2369fa97f7d0`. No candidate acceptance, feature commit, push, merge or deployment occurred.

A narrowly scoped follow-up draft proposes direct harness ownership of fixture children and checked bounded teardown, retaining real integration coverage. It requires explicit user authorization for a new bounded work item; the original record/limits must not be edited or silently reset. No follow-up run has started.

## Manual boundaries and evidence

Repository setup, the shared sandbox prerequisite fix and its review, request/check selection, human scope approval, and local packaging were operator work. Packaging is outside the frozen coordinator checks and is not acceptance evidence. A local release/bundle can contain the unaccepted candidate; use the coordinator state and handoff, not artifact presence, to determine acceptance.

Canonical private records remain in the product Git metadata: .git/delivery-work/exact-port-002 and .git/operator-preflight. Raw prompts/output are not copied here or published. This pilot demonstrates actual role/check/fix coordination and enforced limits; it does not yet demonstrate an accepted end-to-end feature.
