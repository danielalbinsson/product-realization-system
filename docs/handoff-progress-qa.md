# Independent QA: honest progress during handoff

The reported defect was a live publication being presented as **Publication needs attention** before its owned worker had finished. QA checked the bounded presentation repair using disposable accepted projects, paused fake GitHub providers, real local Git commits/updates and the actual dashboard. No user product, real GitHub branch or PR was modified by this QA.

## Independent contracts

The five tests in `tools/test_handoff_progress_independent.py` passed independently. They verify:

- Actual publication workers paused at branch upload, PR creation and full PR verification remain `working`, show no receipt and disable review/publication/recovery controls. Duplicate HTTP submissions return 409.
- A finished failed worker and a saved uncertain intent without a live worker remain inspectable rather than being presented as running.
- Missing/completed Futures and another project's job cannot conceal an interruption.
- A real local commit's saved intent is neutral progress only while the matching owned commit worker runs, then yields its real receipt.
- A real local sync transition is neutral progress under its owned worker, then yields its verified local receipt. Original acceptance records remain unchanged.

After the dependent-panel repair, the paused publication contract was rerun successfully with added assertions that sync shows `waiting`, has no warning reason and cannot offer recovery during the matching live publication. The coordinating agent separately reports its affected regression checks; those are not additional independently authored tests.

## Actual browser verification

Owned headless Chromium at **1440×1000** and **320×900** recorded **78 passing assertions** with no browser runtime errors. Some assertions deliberately repeat at successive held stages; this is a count of observations, not 78 distinct scenarios.

The first request was deliberately withheld before reaching the server. The UI immediately showed **Sending the request…**, disabled a second click and kept the submitted draft visible. After allowing the request, explicit fake-provider gates held each stage long enough to poll and inspect:

1. **Uploading the reviewed branch**
2. **Creating and verifying the draft pull request**
3. **Verifying the created pull request**
4. **Recording the verified pull request**

Each active stage hid conflicting saved-state warnings and recovery controls, disabled repeated publication and preserved reviewer/consent state. No PR success link appeared until the exact verified receipt was recorded and the worker finished. A deliberately failed upload subsequently exposed read-only recovery; a saved interruption with no owned worker likewise remained inspection rather than progress.

The narrow run also paused an actual disposable local commit after its intent save and an actual disposable fast-forward before source installation. Both showed neutral progress and disabled repeated actions, then completed with their real local receipts. Pending/upload/commit/sync layouts had no horizontal page overflow.

A final latest-source confirmation checked the whole handoff area, including a dependent sync panel. It paused an owned publication at read-only account preflight over the previously failed synthetic branch, then deliberately aborted before another external write. Publication showed neutral preparation; sync showed **Waiting for the current handoff step to finish**, with no false attention/inspection warning or recovery action. This did not replay the completed PR publication or fast-forward.

The initial browser attempt stopped on a harness wording mismatch while the request was still deliberately withheld. Only the wording assertion was corrected; provider control state confirmed no request had reached a worker and no effect had occurred. The subsequent bounded pass and final dependent-panel confirmation completed. The already-installed local Playwright/Chromium fallback was used as previously approved; no dependency or browser installation occurred.

Private scripts, phase observations and screenshots are retained under `.git/operator-preflight/handoff-progress-qa-001/`. The latest desktop dependent-waiting screenshot was visually inspected. These are local/fake observations and do not establish hosted GitHub behavior.

## Protection, cleanup and limits

The fixture's successful publication produced one fake branch upload and one fake draft PR; the failed case produced only its deliberately uncertain fake upload. The saved-interruption case had no effects. The final preflight confirmation had zero external effects. Original acceptance hashes remained unchanged for all five fixture projects. The local commit and local sync were confined to disposable targets.

Only the two owned QA dashboard/control-server sets and their Chromium contexts were stopped, and disposable repositories were cleaned up. The user's running dashboard and product were untouched by this QA.

Saved intents still do not prove a live worker or successful result. Unknown outcomes after shutdown/restart continue to require inspection. This pass does not claim exhaustive transport failures, all process-crash windows, a real user-product update or any actual hosted PR/merge result.


## Coordinating checks and activation

The affected regression command passed 71 tests. A final focused 34-test HTTP/dashboard/progress run passed after dependent-panel waiting was added. Python compilation, JavaScript syntax and diff-whitespace checks passed. The idle primary dashboard restarted with the same three project registrations and Codex execution route; registry bytes were unchanged. No publication or source update followed activation automatically.
