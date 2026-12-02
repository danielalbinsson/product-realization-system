# Independent QA: implementation handoff and pending verification

The focused core change passed independent fixture, HTTP and dashboard checks. Completed implementation can reach the existing frozen checks while unobserved evidence stays explicitly pending. Genuine implementation blockers still stop, and contradictory handoffs require an explicit reviewed correction. No historical product report was reclassified or rewritten by this QA work.

## Independent tests

`python tools/test_engineer_handoff.py`: **8 tests passed**, with the new script wired into CI. The tests verify:

- Fresh provider-facing output advertises the strict five-field handoff schema, including at most 24 typed pending-verification entries. Unknown kinds, extra fields, malformed entries and excessive lengths/counts fail validation. The legacy four-field schema and report identity remain unchanged.
- An implemented report with empty implementation blockers and pending verification runs an actual approved subprocess check before QA. A sentinel written by that process proves execution. QA receives the pending list alongside observed check results; the metadata is not substituted for those observations.
- Failed actual checks prevent QA, and a configured required host-verification gate still stops progression after passing checks. Pending metadata does not waive either gate.
- Genuine implementation blockers, contradictory implemented-plus-blockers reports, blank pending details and empty blocked reasons stop before checks or QA. No automatic retry or fix round consumes the remaining call budget.
- A contradictory handoff cannot retry without an explicit explanation. A reviewed correction uses one fresh engineer call, then the unchanged checks and independent QA path. Previous report bytes, scope approval and original limits remain preserved, and all actual calls remain charged.
- A separately approved fixture capacity decision supplies a bounded, explicitly untrusted explanation to the engineer. Its approval itself runs no role and does not rewrite the original definition or refund attempts.
- Real local HTTP reads remain inert. Missing/blank correction reasons refuse; an explicit corrected-handoff request preserves original charged attempts, approvals and limits while running the normal workflow.
- A legacy report at exhausted capacity remains byte-for-byte unchanged after inspection/resume attempts. No verification field is retroactively inserted, no call is refunded and no new role is dispatched beyond the approved limit.

Role reports are controlled fixtures. The sentinel check is a real subprocess through the trusted fixture execution port; it is not evidence of provider confinement, native clipboard behavior or the real product feature working. Fixture QA acceptance in a file-content-only scope is not a native-behavior verdict or recorded human acceptance.

`python tools/check_ci_coverage.py`: clean, with all 59 tool test/check scripts referenced. `python tools/check_containment.py` and `git diff --check`: clean when independent checks completed. Broader coordinating-agent checks are attributed separately.

## Bounded dashboard review and correction

A separate dashboard exposed only disposable fixtures. Initial desktop/narrow smoke checks passed, but screenshot inspection found a decision-context defect: the old engineer-correction explanation remained prefilled after the workflow reached a different QA prerequisite question. That could invite another call using an unrelated stale explanation.

The coordinating agent corrected the resume-form context handling. A single bounded confirmation pass then passed **29 assertions** at 1440 × 1000 and 320 × 844:

- The new correction label and required explanation are visible; submitting an empty reason starts no role.
- Text and focus survive polling within the same decision context.
- Handoff correction advances through a real frozen check to fixture QA, which remains blocked on unobserved native evidence. Typed pending metadata remains present; no acceptance is recorded.
- Scope, approved capacity, all previous attempts and the fix counter remain unchanged. The one corrected engineer call and QA call remain charged.
- The correction explanation clears when the workflow reaches a different prerequisite, when the blocker reason changes, or when the candidate changes. Controlled context-change tests altered only disposable fixture metadata and restored it afterward.
- No page-level horizontal overflow or browser runtime error occurred. Actual screenshots were inspected, including the corrected empty prerequisite field.

The previously unavailable in-app browser client could not be used; the explicitly permitted managed Chromium software-verification harness exercised the isolated local dashboard instead. No signed-in user browser or clipboard API was involved. Owned fixture servers were stopped after verification.

## Original product boundary

This QA pass did not dispatch real product roles, approve or resume a real capacity extension, modify product source, adopt operator edits, rewrite its saved reports or waive acceptance criteria. The coordinating agent separately recorded operator preflight results for the existing product checks; those observations are not silently inserted into the saved run's missing check/QA history.

The original Copy PID run remains subject to its recorded capacity and unobserved native-behavior requirements. A concrete extension proposal is a separate user decision, not approval or a promise that two further calls will finish the feature. Physical clipboard/paste behavior was not verified here.

## Coordinating-agent checks

All 67 local CI check/test commands passed. Separately, the original task's exact format, Clippy and test argv passed under its protected loopback check runner. These were operator preflight observations; they were not written into the original run as coordinator check results or QA evidence. Its source, scope, saved reports, attempts and limits were verified unchanged before extension preparation. Native clipboard paste and visible confirmation were not exercised. No live delivery model, extension approval or resume was performed during verification.
