# Implementation handoff and pending verification

Later state: after the separate five-to-seven capacity decision and continuation, Copy PID reached passing frozen checks and QA, with native paste/visible-feedback evidence still missing. Its current next-step clarity is tracked in [evidence-first guidance](evidence-first-next-step.md). The five-call diagnosis below is the original handoff checkpoint, not a recommendation to repeat that extension or evidence that the feature is accepted.


An engineer can finish implementation before the factory's frozen host checks, native observations or independent QA have run. Those later observations must remain explicitly unverified, but they are not automatically unfinished implementation. This focused fix separates the two without relaxing scope, evidence or acceptance requirements. See [scope](engineer-handoff-scope.md) and [current status](current-status.md).

## The report contract

New strict engineer output includes `verification_pending`: up to 24 objects with a `kind` and a nonblank `detail` of at most 2,000 characters. Allowed kinds are `frozen_checks`, `host_verification` and `independent_qa`.

```json
{
  "status": "implemented",
  "summary": "The scoped change is ready for host verification.",
  "changed_files": ["src/gui.rs"],
  "blockers": [],
  "verification_pending": [
    {"kind": "frozen_checks", "detail": "The factory's formatting, lint and test commands have not run."},
    {"kind": "host_verification", "detail": "Native paste and visible confirmation still require observation."}
  ]
}
```

`blockers` means a real obstacle to finishing implementation. A valid `implemented` report with empty blockers advances to the unchanged frozen host checks and existing verification/QA gates. `verification_pending` is untrusted report data, not a pass, new tool permission or substitute for observed evidence. Legacy reports without this field remain valid/readable and are not rewritten or migrated.

## When the handoff needs correction

A fresh implemented report with nonempty blockers contradicts itself. A blocked report with no concrete implementation blocker, or a blank pending-verification detail, also needs correction. The factory stops with `blocked_kind=handoff` and an actionable protocol message; it does not guess which prose to ignore, mark verification passed or blindly repeat engineering.

In the dashboard, open **Review handoff report**, inspect the latest engineer report in Activity/History, and explain what the corrected handoff should clarify. **Request corrected handoff** explicitly requests another bounded engineer invocation under the existing scope and approved capacity. Normal positively-confirmed-not-started accounting still applies. The reason is recorded; no automatic retry occurs. A genuine implementation blocker still stops normal progress and requires its real prerequisite to be resolved.

Correction does not edit the earlier report or refund its call. If no capacity remains, review an exact cumulative extension before any later resume. After the corrected report, checks and native/host/QA evidence may still expose real failures or missing observations; handoff correction does not guarantee acceptance.

## The motivating Copy PID run

Read-only inspection found five charged calls: one lead and four engineer invocations, zero of one allowed fixes, approved scope, and no saved coordinator check results or QA. The last report claimed implementation complete while listing pending frozen host checks and native clipboard/paste/visible confirmation as blockers. The old prerequisite path repeated engineering before the host-check phase.

The focused fix preserves that product source, scope, reports, attempts and consumed budgets. The operator separately ran its frozen formatting, Clippy and test commands successfully under the approved protected loopback policy. Those preflight observations do not rewrite the saved engineer report or manufacture coordinator check/QA records. Physical native clipboard paste and visible confirmation remain unverified; GUI-event tests are not that observation.

The planned minimum extension is **five to seven cumulative role calls**, keeping the existing **one-fix limit**: a corrected engineer handoff and subsequent QA need at least two calls if the remaining evidence permits progression. Preparing the exact proposal does not approve it, increase effective capacity or start a model. The user must review its actual saved hash, approve it and explicitly resume through the GUI. No such model call, approval or resume is performed by this fix. The feature is not accepted merely because host preflight passed or capacity was proposed.

## Verification and limits

Independent focused QA passed eight tests. Backend regression results passed 50 coordinator, 14 Claude and 26 Codex tests. These are fixture/host contract results, not a new live-model product delivery. All 67 local CI check/test commands passed. Independent QA passed eight focused tests and a 29-assertion desktop/narrow correction-flow confirmation. The first GUI pass found that an old handoff explanation could carry into a new QA prerequisite field; the fix scopes that text to its phase, blocker, candidate and reason while preserving edits during unchanged polling. See [independent evidence and limits](engineer-handoff-qa.md).

This changes only the engineer handoff contract and explicit correction path. It adds no unrelated schema field, source adoption, heuristic blocker override, acceptance exception, budget reset, model permission, product code change, automatic extension approval or replay. Native evidence and the existing candidate-specific QA/acceptance rules remain authoritative.
