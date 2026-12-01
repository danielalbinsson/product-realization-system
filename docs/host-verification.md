# Run missing verification from the factory

When QA needs a host check that the ordinary frozen test commands cannot establish, the task can use a registered verification recipe. The current native port-filter recipe is guided: it uses real listeners, the freshly built app, its own window captures and local OCR. It does not turn a typed explanation into a pass.

## From the dashboard

1. Open the blocked task. Its Overview and Activity tabs show **Run verification**, the missing checks and the local effects. Your existing scope-review name is suggested for the record.
2. Choose **Run verification**. The factory builds the candidate, opens a test app window and starts two owned loopback listeners. It records progress without spending an agent invocation.
3. Follow the exact instruction shown for the native app, then return to the factory and choose **Check this step**. Instructions include the expected port/PID and filter state. A capture is checked by the host; clicking the button alone cannot pass it.
4. The check guides the initial owner/CLI comparison, manual refresh with Live paused, and Live refresh after an owned replacement listener stops. Keep the test window visible when instructed. **Cancel verification** closes only test-owned resources.
5. A passing result shows recorded observations and integrity-bound evidence files. **Continue to QA** becomes available after the verification job finishes. It sends that evidence to the existing independent QA role, using the remaining approved budget. Candidate acceptance remains a separate human action.

This Mac's observed preflight allowed window capture but denied synthetic Accessibility/event input. Guided interaction therefore requires your clicks in the test app. It does not require enabling Accessibility. If screen capture or the desktop is unavailable, the factory reports the actual missing permission/session and retains the blocked state. It never substitutes fixture tests for native proof.

## From a terminal or chat

The CLI operates on the same protected recipe, attempt and receipt as the dashboard. Use the framework's installed Python environment and an existing target/run:

```sh
.venv/bin/python bin/delivery work verification-status --target /path/to/product --id RUN_ID
.venv/bin/python bin/delivery work verify --target /path/to/product --id RUN_ID \
  --recipe-hash REVIEWED_HASH --candidate CANDIDATE --actor 'Your name'
```

While the verification process is active, inspect its progress from the GUI or another CLI/chat call. Use the reported attempt/step identifiers:

```sh
.venv/bin/python bin/delivery work verification-step --target /path/to/product --id RUN_ID \
  --attempt-id ATTEMPT_ID --step STEP_ID --operation capture
.venv/bin/python bin/delivery work verification-step --target /path/to/product --id RUN_ID \
  --attempt-id ATTEMPT_ID --step STEP_ID --operation cancel
.venv/bin/python bin/delivery work continue-verified --target /path/to/product --id RUN_ID \
  --receipt-hash PASSED_RECEIPT_HASH
```

GUI-started checks can be controlled from the CLI, and a live recorded CLI helper can be observed/controlled from the GUI. A delayed or repeated control for an obsolete attempt/step is refused. Closing the browser does not restart work. An uncertain dead attempt requires explicit inspection and `verification-recover --reason ... --confirm-stopped`; recovery never invents evidence.

CLI exit code 2 means a saved review/action wait, including recipe registration or a candidate ready for human acceptance. Completed verification returns 0; blocked, refused or cancelled verification returns 1. Inspect the printed status rather than treating every human wait as a failed check.

## Register a trusted native recipe

Registration is an operator/CLI setup action. The browser never supplies argv. For a native exact-port process inspector with the existing `sherlock` CLI and GUI:

```sh
.venv/bin/python adapters/native/recipe.py \
  --python /absolute/path/to/python --cargo /absolute/path/to/cargo \
  --output /private/path/native-verification.json
.venv/bin/python bin/delivery work verify-register --target /path/to/product --id RUN_ID \
  --recipe-file /private/path/native-verification.json --actor 'Local setup'
```

Inspect the generated recipe's effects and helper files. Registration freezes those bytes, argv, executable identity, timeout, source candidate and blocker. Run verification explicitly authorizes that reviewed check. Changed candidate/blocker/helper/evidence bytes require inspection and fresh review; neither a stale receipt nor the older free-text resume field can bypass a configured check.

The native helper's three required observations are `native-owner-match`, `manual-refresh` and `live-refresh`. It binds a unique query, Runtime/Purpose/Port values, expected PID labels, the specific native empty state and paused/Live footers. It builds offline, records the binary hash and checks it again at completion. Only its own window is captured; only its app/listeners/build children are cleaned up. The helper is bounded to 900 seconds, with a 930-second outer deadline including cleanup.

Other prerequisite types need their own reviewed recipe or an honest operator handoff. This does not grant general agent host access or change the original frozen checks/network policy. Reports/artifact receipts live in protected run metadata and are supplied as bounded untrusted observations to QA. They are not human approval or publication authority.

Recipe artifacts must be immutable evidence snapshots. Top-level `journal.json` and `receipt.json` are managed protocol state and cannot be listed as evidence artifacts: completing an attempt changes them. Copy actual observations to a separate file such as `host-observations.json`. A helper packaging mistake can invalidate a receipt even when the underlying observations passed; preserve the original attempt and repair evidence through a newly reviewed recipe without manufacturing results or silently rewriting history.

See [scope](host-verification-scope.md), [QA and limitations](host-verification-qa.md) and [coordinator contract](automation-coordinator.md).
