# Clear next actions: independent QA

2026-11-30. Scope: [clear next actions](next-action-scope.md). Independent QA used disposable local Git targets, fixture role reports and real loopback HTTP/check/helper subprocesses. No actual product task, host verification, QA continuation or acceptance was invoked by these tests.

## Backend and HTTP evidence

Seven independent scenarios passed:

| Scenario | Observed result |
| --- | --- |
| Scope → candidate → acceptance | Guidance names the pending operator decision; checked/QA-reviewed candidate is distinguished from local acceptance. Git commit and release are explicitly not tracked. |
| Stale acceptance | Changed candidate evidence loses completion and directs inspection; no accepted delivery record is invented. |
| Project recommendation | Empty project offers Add task; missing profile directs its review; eligible saved tasks retain explicit priority/creation order. Repeated reads preserve coordinator/backlog bytes and dispatch no roles. |
| Unconfirmed saved worker | Saved inflight execution is an operator inspection, never a confirmed factory worker. |
| Confirmed planning worker | An actual guarded fixture role changes owner to Factory and points to Activity; completion returns ownership to the operator for scope review. |
| Guided host capture → receipt | Actual synthetic guided helper requires operator capture; its passing receipt points to Continue to QA while the coordinator remains blocked and the original three role calls stay unchanged. |
| Failed capture and finishing worker | Specific failed-check feedback is retained; a receipt whose factory job is still finishing advises waiting instead of continuing QA prematurely. |

Command, run from the framework root:

```sh
.venv/bin/python .git/operator-preflight/next-action-qa-001/independent_qa.py
```

The first test-harness pass assumed a synthetic profile recommendation for a missing profile and used `control` instead of the actual `operation` endpoint field. Those harness assumptions were corrected. The expected Continue to QA text was also aligned with the implementation's exact label. These were not runtime defects.

## Browser verification

Preferred Browser runtime setup failed because its import of `node:process` is disallowed. QA used disposable Playwright tooling and an existing cached Chromium binary instead, after fetching current Playwright documentation through Context7. The application gained no runtime dependency.

The primary desktop/narrow batch exposed one concrete defect: saved-task guidance was included in the Overview panel and disappeared on Activity. Run guidance already persisted correctly. The engineer moved saved-task guidance outside its tabs. Primary observations also confirmed scope navigation, accepted-result guidance, explicit untracked commit/release labels, approval draft/focus preservation across polling, project isolation, profile navigation, empty-project Add task and no horizontal overflow. All navigation preserved fixture metadata bytes.

| Before | After | Why |
| --- | --- | --- |
| A saved idea's next-action guidance disappeared when Activity was selected. | Guidance stays outside the tab panels. | The operator can always see who acts next and return to the relevant control. |

Final confirmation passed **49 browser assertions** across 1440×960 and 390×844 layouts. A supplemental portion of that same final round passed **20 assertions** for unsaved edits and the actual accepted NoShitSherlock GUI task. Saved guidance remained visible across tabs; its next action changed to Save changes after editing, survived polling, and returned focus to the retained editor draft. Scope guidance opened existing review controls without submitting them; approval text and focus survived polling. Accepted guidance returned to the actual project recommendation. Empty-project Add task and missing-profile navigation worked, and no tested page overflowed horizontally.

Actual NoShitSherlock inspection used only GET requests. Its accepted task showed local acceptance, explicitly untracked commit/release state and Choose next task returning to the project recommendation. That read-only observation did not advance any real workflow. The coordinating agent separately checked preservation of 716 product-evidence file hashes.

The visual pass retained the warm Review desk design with legible hierarchy and wrapping. The actual narrow task exposed a final ordering problem: its long QA summary preceded the guidance. The engineer moved the existing summary after the guidance. A narrowly scoped structural closure passed **6 assertions** across actual desktop/narrow views: guidance precedes the reported summary in DOM order, remains visible, and inspection issues only GET requests. This was a structural correction check; no new screenshot pass, broad regression run or further visual audit was performed. The 49 + 20 earlier confirmation counts remain separate.

## Limits

Role reports and human decisions in these tests are synthetic fixtures. They establish dashboard behavior, not another completed product delivery. Commit and release records remain outside coordinator tracking. Exact approvals, host receipts and QA budgets remain enforced by the existing coordinator; guidance buttons navigate to those controls and do not execute them. No push, merge, deployment or publication was performed.

No blocking defect remains from these checks. Private scripts, logs, screenshots and source hashes are under `.git/operator-preflight/next-action-qa-001/`. Fixture launch credentials remain in a temporary private config and are not included in this report.
