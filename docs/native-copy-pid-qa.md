# Independent QA: native Copy PID implementation and evidence-only handoff

The implementation/preflight checks passed. This is **not a native behavior pass** and does not authorize actual native execution. Independent QA used static source/build attribution, pure receiver logic, capture/launch spies, synthetic subprocess evidence and disposable dashboard targets. It did not open the native fixture or receiver, run capture preflight, read/write the physical clipboard or capture a native window.

## Same-candidate harness attribution

Independent static review approved the final `prepared-reviewed` harness attribution with **11 checks passed**:

- The actual source fingerprint matched the reviewed candidate `c1af592e79377b2fc7453d4bbee11ff38c1025f1629fc1d8acb00a5f5fddcedb`.
- Every recorded candidate build-input hash matched current source. The copied `gui.rs` bytes were identical to the candidate; the wrapper bytes/hash and added fixture manifest hash matched the final prepared inputs.
- The fixture, receiver and capture executable hashes matched the prepared attribution record.
- Preparation explicitly recorded `native_executed: false`; its report correctly remained blocked with native observations unverified.

The wrapper includes the unchanged candidate GUI module and constructs its initial fixture data/state. It inherits the candidate's actual `App::update`; it does not implement a replacement Copy PID callback, clipboard path, feedback timer or repaint behavior. Its window title is the generic **COPY PID VERIFICATION FIXTURE**. Synthetic owner `991102` is fixture data, not evidence that an OS process with that PID exists or was discovered.

Source attribution includes `gui.rs` SHA-256 `fda02cd9887b4d53fb89af9d13f26f2ea016381b928f77bcb6765d91b7143a82` and final wrapper SHA-256 `4d6ae5b9fb0a0ef2a689b97d779e866dbf4bd8c9745c2699e48512a9cfe6b870`. The protected QA attribution record also binds the reviewed native helper source hashes. A changed helper/wrapper/build input requires renewed review; this approval does not turn compilation into clipboard or visual-feedback evidence.

The coordinating agent separately performed cached `--locked --offline` fixture compilation and Swift compilation/pure receiver self-test. I inspected the final attribution hashes and intentionally unverified preparation report. I did not repeat or reinterpret that build as a native launch.

## Independent adapter checks

```sh
python -m unittest adapters.native.test_copy_pid adapters.native.test_port_filter
```

**20 tests passed** in 1.306 seconds: 11 independent Copy PID contracts plus nine existing guided-native regressions. All capture/native-launch paths in these checks are mocked; existing portable process-cleanup fixtures are not native-app observations.

The tests cover exact fixture data, unique Copied attribution to the correct row, unchanged other copy controls, observed transition bracketing and rejection of missing/discontinuous/slow/nonfinite timing data. They prove wrong/stale ownership never reaches a capture command, a post-capture ownership mismatch discards its synthetic frame, and failed owned-child cleanup cannot become a pass. A closed receiver refuses before sealing a paste observation.

Preparation spies prove source bytes remain unchanged, only offline compilation/pure self-test commands are constructed, no native launch/capture helper is called, and symlinked candidate source refuses. Wrapper/recipe checks preserve the unchanged GUI include and frozen helper set.

The receiver's actual pure `receive` function was extracted unchanged and compiled **without AppKit or NSApplication**. Controlled closures prove unchanged changeCount performs zero content reads; changed-but-unstable counters, nil/incorrect/newline/whitespace/Unicode payloads reject; only the six expected UTF-8 bytes match. Unexpected fixture text is not emitted. Static source review confirms self-test exits before application initialization and no clipboard seeding, backup, clearing or restoration path exists. These are logic/source results, not a physical pasteboard test.

Two implementation defects were reported and corrected before final checks: package imports initially worked only as a standalone script, and frame capture initially lacked live per-frame owner/window revalidation. The final package-safe import and pre/post capture ownership checks pass the independent regressions. No physical capture was used to discover or confirm those fixes.

## Independent evidence-only authority checks

`python tools/test_native_evidence_handoff.py`: **7 tests passed** in 5.186 seconds; the script is wired into CI. Synthetic Python evidence helpers run only in disposable Git targets and explicitly claim no native observation.

A stopped current-candidate seven-used/seven-approved QA-limit fixture can register, run and record a passing synthetic receipt while preserving its status, phase, limit blocker, pending QA action, all seven attempts, fix count, original definition/approval, blocked QA bytes/check history and source. Recording neither dispatches QA nor accepts the candidate. Duplicate recording refuses without another state change.

Other phases, stale QA/candidates, failed criteria, inflight/integrity states and mismatched limit actions remain ineligible. Source drift, failed evidence, wrong receipts and altered artifacts refuse. A separately approved fixture capacity decision appends its own history while the anchored receipt context stays valid; changing the prior event anchor refuses. This fixture-only approval does not change any real product capacity.

Real local HTTP checks cover capability token, Origin, strict payloads, busy serialization, inert reads and recording without an execution adapter. CLI recording succeeds despite deliberately malformed AI configuration and cannot spend an eighth call. No native recipe is run by these tests.

## Bounded dashboard review

The combined desktop/narrow pass at **1440 × 1000** and **320 × 844** passed **29 assertions**. It records controlled synthetic evidence with an explicit actor, retains typed actor/focus across polling, leaves QA paused at seven calls, preserves reports/scope/limits and offers neither ineffective Continue QA nor duplicate recording. The UI explicitly requires a separate capacity decision before another QA review. No overflow or browser runtime error occurred; actual dashboard screenshots were inspected.

A subsequent concrete clarity correction changed the configured-state primary action from setup wording to **Review configured verification** and routed it to the real host controls. The single bounded affected confirmation passed **13 assertions** across both widths: correct primary label, no duplicate secondary control, focus routed into genuine configured controls, Run reachable but unclicked, unchanged fixture state and no overflow/errors. Unconfigured setup guidance remains separate. These screenshots show the isolated web dashboard, not native product windows.

The in-app browser client was previously unavailable; the explicitly permitted managed Chromium test harness exercised disposable dashboards with no execution adapter factory. Owned browser contexts and fixture servers were stopped after verification.

## Authority and remaining native observation

Independent QA did not write real-run recipes/receipts, approve real capacity, resume product roles, alter product source, waive criteria, accept or release the feature. The coordinating agent separately reports the final local CI command set and actual-product preservation checks. A later **separately user-approved registration-only** action by the coordinating agent is outside these disposable tests; registration alone is not native execution or proof.

Actual native clipboard/paste and timed visible feedback remain unverified by this report. Their later execution requires the concrete reviewed effects/permissions and explicit operator action. That action will deliberately replace the clipboard with fixture text; there is no prior clipboard read/backup/restore. Missing permission, unexpected content, ambiguous frames or uncertain cleanup must remain a blocked result. Static attribution approval, compilation, mocked frames and synthetic receipts must never be presented as the missing native observations.
