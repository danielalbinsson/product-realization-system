# Proposed scope: useful check feedback and approved continuation

Status: approved by the user in conversation on 2026-11-25; implemented and independently verified for the core acceptance conditions; the broader framework suite has a reproduced baseline timeout-fixture failure recorded in [the QA report](work-continuation-qa.md). This records approval of the core development scope, not an extension of any saved coordinator run or permission to publish.
Date: 2026-11-25.

## Problem and evidence

The accepted [exact-port pilot](exact-port-pilot.md) required four work items and 15 real role invocations, with two separately authorized repair follow-ups. Host checks could exercise local sockets that role commands could not. The existing coordinator passes check metadata and protected log paths to roles, but those paths are unavailable in the role sandbox. There is no reviewable way to extend exhausted bounds within the same run.

The user approved proceeding with the recommendation to improve this loop and then prove reuse on another project. This document makes the first core slice concrete. It does not approve a particular extension of an existing run or a second product's feature scope.

## Requirements and acceptance conditions

| ID | Requirement and observable acceptance condition |
| --- | --- |
| AC-1 | The next relevant engineer/QA invocation receives bounded stdout/stderr excerpts from actual completed frozen host checks, with command, observed exit, network policy and candidate identity. A subprocess test must demonstrate that a distinctive failed assertion reaches the subsequent fixture engineer without granting access to protected logs. |
| AC-2 | Diagnostic output is explicitly untrusted data and grants no commands or permissions. Excerpts come only from validated coordinator-owned regular files and are bound to captured output identity. Missing, changed, symlinked or non-UTF8 output cannot trigger arbitrary file reads, crashes or unlimited prompt growth. Full raw logs remain private. Legacy output without the required integrity metadata is marked unavailable. The implementation declares and tests fixed per-stream and total excerpt limits. |
| AC-3 | Only an eligible limit-blocked run can prepare a continuation. The review artifact and hash show the original definition/scope identity, exact source candidate, reason, used/current/proposed absolute limits and the precise next action. Preparation runs no role or check. |
| AC-4 | Continuation approval requires its exact hash and a nonempty human actor. Stale candidate/checkpoint, edited review artifacts, replay and concurrent mutation are refused. Preparation alone, ordinary resume and agent reports cannot grant more capacity. |
| AC-5 | Limits remain cumulative and within the existing hard ceilings of 20 role calls and 5 fixes. At least one proposed limit increases; none decreases. Consumed counts and original definition, scope approval, events and execution/check evidence are retained. |
| AC-6 | Target, request, scope, criteria, frozen checks, network policy, timeout and role permissions cannot change through continuation. Such changes require a separately reviewed scope. |
| AC-7 | Continuation resumes the exact pending action. An exhausted fix allowance schedules one counted fix; a role-call stop resumes the pending role. Required work is neither skipped nor charged twice, and successful phases are not needlessly repeated. |
| AC-8 | The mechanism cannot bypass acceptance, interruption/inflight execution, prerequisite, execution or integrity stops. An ambiguous legacy stop must be refused rather than guessed. |
| AC-9 | Older saved runs without the new fields keep their original scope hashes, policies, recovery semantics and acceptance binding. Existing regression checks continue to pass. |
| AC-10 | CLI help/status/handoff and documentation distinguish original budgets, approved extensions and consumed totals. They accurately describe next-invocation feedback; interactive host-check execution inside an active engineer invocation remains deferred. |

## Implementation plan

Use the workspace's product lead, engineer and independent QA responsibilities. The product lead has reviewed this proposal against the implementation and pilot evidence. The engineer implements the approved slice; independent QA reviews and exercises its acceptance conditions without editing the implementation under review.

Preserve the original frozen definition and approval. Add reviewed continuation authority and a validated effective-limits calculation, rather than editing original limits. Record the pending action explicitly where needed. Capture bounded check diagnostics and their provenance at the host boundary; deliver them as diagnostic data in later role prompts.

Allowed implementation paths:

- `delivery/work.py`, `delivery/work_cli.py`
- `tools/test_work_coordinator.py`
- `README.md`, `docs/automation-coordinator.md`, `docs/current-status.md`
- `docs/adr/0009-local-agent-execution-boundary.md`
- This scope document and a focused `docs/work-continuation-qa.md` evidence report

Implementation choices such as command spelling and helper extraction within those files are routine. Material changes to scope or authority return for review. No new dependencies or changes to runtime sandbox permissions are planned.

## Verification and bounds

Baseline: all 30 coordinator tests passed locally on 2026-11-25 before implementation.

Run focused coordinator regressions, CLI help/refusal exercises and an independently reviewed no-model subprocess scenario. Test stale approvals, exhausted budgets, source drift, output integrity and resume behavior, including after reloading saved state. Then run framework validation and the existing full test-script suite once. Record exact commands and observed results; fixture roles do not establish real-model delivery.

Use offline disposable targets and synthetic data. Up to two targeted fix/recheck rounds following independent QA are authorized by this proposed work plan; unresolved blockers after those rounds are reported for a new decision. These development bounds do not increase any saved coordinator run's budget. No automatic commits, pushes, merges, deployment, paid services or Paperclip startup are included.

## Second-project proof and deferred work

After verifying this slice, prepare a separate small feature scope in `products/family-calendar/`. The lead's candidate is an offline warning for exactly duplicated shared text, with no automatic merging or loss of the original records. Confirm the acceptance conditions against that project's documents before implementation. No private feeds, credentials or real children's data are needed for that proposed proof.

Interactive in-role check callbacks, arbitrary scope amendments, a web dashboard, project-configuration automation and packaging automation remain later slices. Do not describe this change as completing those capabilities or as proving configuration-only reuse.

## Success and rollback

Success means a real failed subprocess check supplies useful bounded feedback to a subsequent role, and a deliberately exhausted disposable run continues only after an exact recorded approval, retaining its earlier history and totals. Independent QA must verify the authority boundaries as well as the happy path. A later separately approved real feature supplies the model/product reuse evidence.

Before publication, rollback is to discard this slice's source changes. Saved experimental runs remain evidence; they must not be replayed under an older runtime that cannot validate their continuation authority. Downgrade compatibility for runs with approved extensions is not promised.

## Prepared second-project proposal — not yet approved

The existing family-calendar criterion AC-19 already calls for review of repeated shared items. Read-only inspection found independent draft/event storage and explicit confirmation/deletion actions, but no duplicate warning in the native app. This is a suitable small offline reuse test once the core passes QA.

Proposed product acceptance conditions:

1. Reviewing a pending draft shows a Swedish possible-duplicate warning when its unchanged original text exactly matches another pending draft or a saved event snapshot; the current draft is excluded from matching itself.
2. Both intended repeats and records for different children remain independently reviewable. No automatic merge, discard, child assignment or calendar insertion occurs. Similar text without an exact match is not represented as an exact duplicate.
3. Keep/confirm, discard and existing delete actions remain available. Removing the matching record updates the warning; reopening the store/app preserves detection from saved records.
4. Synthetic Swedish text exercises no match, multiple matches, draft/event matches, self-exclusion, persistence and removal in host-side Core tests. Compile the unsigned native app to verify integration; record the actual UI-check boundary.
5. The real coordinator drives planning, exact scope approval, implementation, frozen checks and independent QA. Record operator interventions and the number of core changes required by this second product. Do not infer live sharing, Vklass, device behavior or configuration-only reuse from offline tests.

Likely product paths are its Core duplicate-query logic/tests, app draft-review UI and product documentation. Exact paths, check commands and finite run budgets belong in that later generated scope. No product implementation or existing work-run extension is authorized by this proposal.

## Source-review correction (2026-11-25)

Detailed coordinator review for the newly authorized second-product run found that the calendar already has a case/whitespace-normalized `hasSimilarText` helper and a similar-content indicator. The earlier planning statement that no duplicate warning existed was too broad. The exact approved product scope replaces that heuristic with a shared exact-byte predicate and improves the existing review warning; it does not claim to introduce all duplicate-review behavior from nothing. The original planning history remains visible above.
