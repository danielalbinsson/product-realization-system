# Independent QA: timed verification and nonaccepting closure

The approved slices passed the focused independent checks below. Model reports were controlled fixtures; browser observations used actual managed Chromium over disposable applications. No real product was changed, no paid model ran, and no release action was taken.

## Independent regression checks

`python tools/test_run_closure.py`: **8 tests passed**. The script is wired into CI and verifies:

- Actual fixture dispatch accounting reaches the 20-call ceiling, and a separate run reaches five fix rounds while some role capacity remains. Both can close without acceptance, without resetting or reissuing capacity.
- Closing preserves candidate, definition, approvals, attempts, checks, QA and receipt reference. It starts neither a role nor checks and creates no accepted-version handoff or commit. Exact retries are idempotent; changed actor/reason, stale candidate, live/pending execution and nonexhausted work refuse.
- Current worktree and Git HEAD may differ from the recorded candidate. Closure preserves both without adopting, restoring or committing source. Closed work refuses ordinary resume, recovery, extension and acceptance. Changing frozen evidence/budgets after closure is detected.
- An explicitly requested follow-up saves one linked draft with historical candidate/closure provenance. Lost-response retries preserve an already edited draft, and no role, new delivery run or source change occurs.
- Real local HTTP checks cover capability token, Origin, strict payloads, stale-review failure, busy serialization, inert reads and both mutation jobs with no executor configured. CLI closure and follow-up succeed with deliberately malformed AI configuration and preserve an unadopted current worktree.
`python -m unittest adapters.web.test_runner.BrowserIsolationTests`: **3 tests passed**. Separate spies prove missing or mismatched clipboard initialization refuses before candidate navigation. Context binding precedes initialization; it grants no native permissions. Host-side memory is bounded, reset between bindings, and refuses denied/unavailable or unsupported operations. These failure-path tests do not start a browser or touch a native clipboard.

`python tools/test_first_run_reliability.py`: **16 tests passed** after updating fresh generation to v3. Explicit v1/v2 stored-plan validation and hash preservation remain covered alongside receipt integrity, bounded excerpts, coverage omissions and unchanged-evidence QA retry refusal.

The first broad CI run caught an architecture violation in the new QA test location: three adapter-specific clipboard spies had been placed under `tools/`. They were moved to `adapters/web/test_runner.py`, with no containment exception or hidden import. The moved class, remaining eight closure tests and `tools/check_containment.py` then passed. This correction changes test location only; it does not change the verified runtime.

`python tools/check_ci_coverage.py`: clean, with all 58 tool test/check scripts referenced. `git diff --check`: clean when independent checks completed. Broader coordinating-agent suites are attributed separately.

## Actual browser behavior

Independent commands:

```sh
RUN_BROWSER_CAPABILITY_FIXTURES=1 .venv/bin/python -m unittest adapters.web.test_runner.NativeBrowserCapabilityFixtures
RUN_BROWSER_CAPABILITY_FIXTURES=1 .venv/bin/python -m unittest adapters.web.test_runner.NativeBrowserCapabilityFixtures.test_clipboard_read_and_missing_or_denied_api_feedback_and_native_fallback_block
```

The five actual-browser methods passed in **23.590 seconds**. After two missing negative cases were added, their affected method independently passed in **15.594 seconds**. Observed behavior includes:

- Five-minute automatic lock at the virtual-time boundary, with sensitive text removed and input values cleared. Broken lock and visible-lock-only/broken-sensitive-clear variants fail.
- Correct synthetic copy, content retained before thirty seconds and cleared at the boundary. A retained-clipboard variant fails. Broken copy and missing unavailable-message variants also fail their expected assertions.
- Deterministic unavailable/denied feedback and blocked legacy copy/cut/paste fallback.
- Memory shared across reloads and frames within one case. A fresh case/context resets memory while preserving application storage. Browser time is virtual; no five-minute wall-clock sleep or server-clock change occurs.

The final implementation installs context-wide controls before any candidate page, validates immutable clipboard/prototype/legacy-fallback guards in a browser-owned blank document, and stores text through a fixed bounded host-memory binding. Evidence labels this a **simulated clipboard API**; it does not establish native OS clipboard behavior, permissions or a security audit of the application.

The backend role additionally exercised the full protected outer runner over copied source: working timer/clipboard checks passed at desktop and narrow widths, while a broken thirty-second clear failed the desktop assertion and stopped before narrow execution. I inspected those machine observations, source/data equality and cleanup records. This outer-boundary result is backend-attributed: its report records unchanged original disposable source/local data, reaped owned workers/app children and closed listeners. It is not a second independent outer-run execution.

## Dashboard flow

A fresh isolated dashboard with no executor factory passed **26 assertions** at 1440 × 1000 and 320 × 844. It showed reviewed clock and simulated-clipboard steps/effects, the absolute ceiling without an extension action, and a current-source mismatch. Actor, reason and explicit confirmation controlled closure; reason text and focus survived polling. Closing led to a separately confirmed follow-up draft and the correct editable task. Closed work exposed no resume/acceptance action, and candidate, all attempts and QA reports remained unchanged. No page overflow or browser runtime error occurred. Actual desktop and narrow screenshots were inspected; no new visual defect required a correction pass.

The in-app browser client remained unavailable because its module initialization rejected `node:process`. With the coordinator's explicit instruction, UI verification used the existing managed Chromium test harness against the isolated app. It did not control a signed-in user browser. Owned GUI servers were stopped after verification.

## Development incident and limits

During intermediate backend development, an interrupted test may have written the literal fixture value `SECRET-VALUE` through native clipboard access before a missing initialization hook was identified. The user was informed. Final tests ran only after the fail-closed initialization path was independently reviewed and exercised. QA did not read or restore the OS clipboard. Passing final checks does not retroactively establish that the earlier test left it untouched.

These are disposable fixture results, not a replay or acceptance of the colleague's private application. Unsupported behavior still requires explicit uncovered reasons or separate observations. A passing reviewed case cannot waive another criterion. A closed run remains unaccepted; its linked task needs normal current-project profile review, planning and a new finite approved scope before delivery. No consumed calls, previous pass or historical source become fresh authority through follow-up creation.

## Coordinating-agent regression and preservation

All 66 local CI check/test commands passed after the adapter-test placement correction described above. Four containment-family checks failed initially because the three adapter-specific isolation contracts were under tools/; relocating them to adapters/web/test_runner.py restored the architecture boundary and all four targeted confirmations passed. Original failure logs are retained privately. The coordinating agent also checked that all 720 original real-product metadata files still match the existing SHA-256 baseline. These are separately attributed local results, not a hosted CI or colleague-machine claim.
