# Fresh Copy PID verification after an engineer fix

A successful native receipt proves the exact candidate it observed. When an engineer changes the app, that receipt remains historical evidence and cannot unblock QA for the new version. Re-registering the previous live verifier is insufficient: its carried fixture receipt also belongs to the old candidate.

The `refresh_copy_pid.py` helper collects all five checks afresh in one guided run. It first compiles a labelled synthetic fixture containing the unchanged candidate GUI, then compiles the actual CLI/GUI. Both builds use cached dependencies with `--locked --offline`. The fresh binding names the target, run, candidate fingerprint and approved definition. Protected state, registered recipe, frozen helper bytes, interpreter and running attempt must match before native execution. Previous receipt statuses are never imported or rewritten.

## Dashboard flow

1. An operator prepares and reviews `refresh_copy_pid_recipe.py` with the current candidate binding, then registers it for the paused QA prerequisite. Registration launches nothing and consumes no AI calls.
2. Refresh the dashboard and select **Run verification** under **Verify Copy PID in the updated app**. Review the clipboard, capture and owned-process effects first.
3. In the labelled fixture, copy PID **991102** and paste into the dedicated verification destination, then check the step. This is synthetic fixture data, not a real OS PID.
4. Start the fixture timing recording. Wait for **Recording — click Copy PID now**, click row **991102** once and leave the other matching row alone. Only the clicked row may confirm. The recorder handles settling and baseline capture; no countdown is needed.
5. The helper closes the fixture and opens the actual app with two owned loopback listeners. Follow the displayed filters to observe the real target PID and exclude the control, then deliberately copy and paste the target PID into the dedicated destination.
6. Start the real-process timing recording and follow the click-now message. Once fresh verification passes, use the offered continuation to let QA review the fixed candidate. This is not acceptance.

There are at most three explicit takes per timing check. The same eight-second window, eighty-photo bound (including setup), real capture timestamps, deferred OCR and original two-second uncertainty predicate apply to both fixture and live timing. A failed take does not rerun paste. Only owned app windows are captured; never the desktop or paste destination. Existing screenshot permission is required; no Accessibility input is used. User Copy PID replaces clipboard text, and only explicit guarded paste may read it; the helper never reads or restores pre-test text. One 1,500-second shared deadline covers preparation and both native phases. Only owned resources are stopped and reaped.

Synthetic and actual process evidence have separate identity fields, filenames and build attribution. Final shared native helper hashes are recorded for both stages. Cancellation or an incomplete fixture cannot authorize the live phase or fabricate missing observations. Preparing with `--prepare-only` compiles and checks the receiver but produces no native pass.

## Verification and limits

Implementation checks exercise current-candidate binding, changed-source/definition/phase rejection, protected-attempt enforcement, no old-receipt imports, fixture row isolation, reliable timing reuse, prepare-only separation and owned fixture cleanup before live checks. Independent tests cover successful and incomplete fixture handoffs. Actual offline preparation of the fixed NoShitSherlock candidate compiled both Rust binaries and Swift helpers and passed the receiver self-test; it opened no native app or clipboard and captured no screen.

The updated candidate's real native verification still requires the user's guided run. Compilation, mock observations and prior-candidate receipts are not substitutes. This is a reviewed adapter for this task, not an automatic catalog for arbitrary products. The broader gap is automatic, reviewable reconfiguration of supported verification after a candidate changes; see the product feedback entry.


### Repair activation

The affected helper/host suites passed 83 focused checks, including 11 independently authored fresh-flow tests. Actual offline preparation compiled the fixed candidate's fixture and `sherlock` binaries, both native helpers, and passed the receiver self-test. A maintenance registration within the user's requested repair activated the fresh recipe for the paused Copy PID task. Both protected historical receipts, product source, run state and ten consumed AI calls remained unchanged. The running dashboard API confirms **Verify Copy PID in the updated app** is ready to run with no setup error. No native execution, QA resume or acceptance occurred during activation.
