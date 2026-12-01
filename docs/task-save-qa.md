# Saved task planning regression QA

2026-11-25. Independent browser verification of the reported failure: a saved task still displayed “Save your changes before planning this task.”

## Cause and correction

The server trims surrounding whitespace from task text. The browser previously retained the untrimmed submitted fields as its draft after a successful save, then compared them directly with the saved fields before planning. A pasted trailing newline could therefore make the task appear permanently unsaved.

The correction reconciles each unchanged submitted field with the server's saved value. Actual edits typed while the save is pending remain unsaved drafts. A late response also checks the selected task and original form before updating the editor, so navigating to another task cannot be overwritten by that response.

## Observed browser results

All five independent Chromium scenarios passed against a disposable Git project and fixture execution adapter:

| Scenario | Observed result |
| --- | --- |
| Original implementation | Loading the protected pre-fix JavaScript snapshot reproduced the error after a successful whitespace-padded save; no planning role was dispatched. |
| New task | Padded title and multiline text were replaced by canonical saved values; Plan dispatched exactly one fixture product lead and paused at scope approval. |
| Existing task edit | A whitespace-padded edit saved revision 2, then planned exactly once and paused at scope approval. |
| Edits during pending save | Delaying the real save response preserved subsequently typed title/outcome text. Planning refused these genuinely unsaved edits without dispatch. Saving them separately enabled one planning invocation. |
| Navigation during pending save | Delaying the source task's response while selecting and editing another task left that task and its unsaved draft selected. |

The fixture check profile was adopted using an explicitly labelled QA actor. No actual project task was planned, no real model was invoked, and no human product-scope approval or candidate acceptance was inferred.

Command, from the framework directory:

```sh
node .git/operator-preflight/task-save-qa-001/browser-regression.mjs
```

The private script, final results and raw log are under `.git/operator-preflight/task-save-qa-001/`. The verified JavaScript SHA-256 is `0d77fa0342eb606562b3563172f475407d99f5f553ba158b9024b75762263d25`.

One initial QA assertion read a task before its queued planning job had created coordinator state. Inspection showed the task subsequently reached scope review. The harness was corrected to wait for that specific task's `awaiting_scope` state instead of treating a prior completed global job as completion of the new request; the final run passed all five scenarios.

## Limits

This is functional browser regression evidence, not a visual redesign, hosted CI result, another live-model delivery or release verification. The coordinating agent separately ran JavaScript syntax, whitespace and the 17-test dashboard HTTP suite. Existing user tasks and their execution authority remain unchanged by QA.
