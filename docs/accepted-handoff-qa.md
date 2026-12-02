# Accepted-version handoff: independent verification

Verified locally on 2026-12-02 against base core commit `62f945a` plus the final uncommitted implementation. Exact tested source hashes are retained privately in `.git/operator-preflight/accepted-handoff-001/verified-source.json`. Scope: [accepted-handoff-scope.md](accepted-handoff-scope.md), H1–H15. Usage: [accepted-handoff.md](accepted-handoff.md).

**Result:** no blocking findings remain from the bounded independent pass. One narrow-layout defect was reported, corrected by the engineer and confirmed at both tested widths. All runtime launches and commits below operated on disposable QA repositories. Fixture lead/engineer/QA reports and local actor names are synthetic test inputs, not another model-delivered feature or real product acceptance. No model was invoked.

## Observed coverage

| Scope | Independent evidence |
| --- | --- |
| H1: distinct accepted/preview/commit states | Browser showed acceptance, stopped/running/failed preview, actual local commit receipt and separate publication status. Refresh reconstructed the existing receipt. Missing records remained not recorded. |
| H2: exact candidate/runtime before preview | All four supported profiles launched from accepted fixture snapshots. Changed source disabled start/review; a changed protected recipe was refused before a worker existed. Changed installed dependency bytes produced failed status with no URL. |
| H3: isolated data and environment | Actual sandboxed Python app observed no inherited account/API-key sentinel, no copied ignored data or `.env`, and denied reads of original user-data/account files. A write made by preview code did not appear in the original worktree. |
| H4: readiness and failure | Each supported runtime returned actual HTTP 200 from its owned loopback invocation; the Node API returned actual JSON. An accepted fixture whose application failed startup reached failed state and exposed no Open action. Readiness was not inferred from a build exit code. |
| H5: preview controls/output | GUI Start → Open rendered the actual accepted Python app. Stop closed its actual listener. Python Restart created a distinct invocation after checked shutdown; bounded local output and its disclosure appeared in the browser. |
| H6: ownership/cleanup/restart | All four independent runtime previews stopped and their listener ports closed. Closing the live parent control pipe stopped the supervisor and listener. A fresh manager refused an unowned stop. A manufactured saved record naming a separate live QA listener became interrupted with no URL and could not kill that listener. |
| H7: full readable delta | Existing-HEAD review covered additions, modifications, deletion, binary data and executable mode; a rename appeared as removal/addition. GUI displayed the actual README diff and added feature file. Ignored application data stayed outside the commit. |
| H8: exact review and drift | Actual review/receipt/HEAD tree OIDs matched. Source, staged-index, branch and separate HEAD-OID drift invalidated review without changing the then-current index/worktree. Wrong review hash/candidate/blank actor were refused. Editing the message disabled Create until it again matched the exact review. |
| H9: explicit commit/identity | Missing author fields were enterable in the GUI. A separate confirmation and actor created the commit. Git object inspection matched the reviewed author, message, parent and tree; local/global configuration was unchanged. Acceptance and reads did not commit. |
| H10: guarded Git and interruption | Real hook, filter, signing, external-diff/textconv/credential and fsmonitor sentinels never ran. A foreign index lock was preserved. An injected receipt-write failure after a real ref/index transition left inspectable intent and refused replay; actual HEAD contained one commit. Concurrent exact requests created only one commit. |
| H11: preserve existing work/refuse unsafe source | Staged changes and conflict entries were refused with identical before/after index bytes, HEAD and worktree hashes. Private/credential-bearing source paths, source symlinks and detached layout were refused. Successful commits preserved worktree bytes and ignored user data. |
| H12: exact immutable acceptance receipt | Both unborn and existing-HEAD commits were inspected as real Git objects. Receipt bound the historical accepted candidate and review to the actual new commit/tree/parent. Original acceptance-state bytes stayed unchanged; repeated requests and refresh did not duplicate the commit. |
| H13: conflicting actions | GUI commit review was disabled while an owned preview ran. The preview held the coordinator lock; foreign lock/current-work and concurrent exact-commit behavior were covered by the focused implementation checks and independent concurrency/refusal scenarios. |
| H14: HTTP/local authority | Actual loopback reads and new actions retained capability/Host/Origin checks and exact payload allowlists. Extra argv/path/force fields were refused. Read-only inspection did not construct an executor or alter accepted state. |
| H15: browser flow | One combined desktop/narrow pass covered actual preview/commit, missing identity, unsupported native runtime, changed source, staged-work refusal and startup failure. It recorded 28 passing observations with no page errors, preserved draft/focus/log disclosure during polling, and found no horizontal page overflow. The single correction confirmation passed at 1440×1000 and 390×844. |

## Actual runtimes and Git receipts

The independent run used existing local toolchains and copied previously installed local dependency bytes into new QA fixtures. It performed no download or package installation.

| Profile | Actual observation |
| --- | --- |
| Python local web | HTTP 200, actual browser rendering, distinct restart invocation, stop and port closure |
| React/TypeScript/Vite | Actual isolated compile/server, HTTP 200, stop and port closure |
| Next.js/TypeScript | Actual isolated build/server, HTTP 200, stop and port closure |
| Node.js/TypeScript API | Actual compile/server, HTTP 200 JSON endpoint, stop and port closure |

Every independent runtime case preserved its accepted source fingerprint, coordinator acceptance bytes and original ignored data. Native Rust and unproven legacy runtimes were treated as unsupported/manual; no runtime URL was fabricated for them.

The GUI-created disposable commit was `e790db7bb4e70ba5d80981ba07f3e7097f3b5d79`, parent `b91960fc110a8eda0b470c33b5e6ea01fe6dc4bf`, tree `6e06ce8fd8a95bb48a093824aa3e262fade9e26a`. The exact review tree, receipt tree and actual HEAD tree matched. The accepted candidate and original coordinator state were not rewritten. This object exists only in a temporary QA repository; it is not a real product or core publication.

The independent Git suite passed **8 scenario groups**. A final targeted no-hooks case passed again after the common source-fingerprint hardening. Separate boundary scripts verified **11 isolation/EOF/HTTP facts** and **4 recipe/dependency/saved-PID/HEAD-drift refusals**. The browser recorded **28 passing observations**, followed by the single desktop/narrow correction confirmation.

## Correction and harness notes

| Before | After | Why |
| --- | --- | --- |
| Narrow disabled New project help overlapped its button | Narrow help has an 8px gap below the button | Keep unavailable-state guidance readable |
| Common source-fingerprint Git reads could honor configured fsmonitor | Those identity reads disable fsmonitor; the final independent sentinel case passed | Keep accepted-source review/authorization inert even outside commit plumbing |

The first issue was an independent browser finding; the second was identified and corrected by the coordinating engineer. QA did not edit implementation.

Harness corrections did not change product behavior: an expired temporary Node package path was replaced with the existing bundled Playwright runtime, project selection used the current visible overview rather than its hidden queue, selectors adopted the actual manual-guidance/back-control copy, and the commit test waited for the review job to finish before asserting the enabled state. The first preview fixture also explicitly ignored its fake `.env` before testing exclusion; an unignored `.env` was correctly refused. These are recorded separately from implementation findings.

The integrated browser helper could not initialize because this environment disallowed its `node:process` import. The existing local Playwright/Chromium runtime was used as the documented fallback. Final confirmation inspected actual screenshots and geometry; the inactive skip link remained outside the viewport. No visual polishing loop followed the one correction.

## Commands and preserved evidence

Independent commands, from the core directory:

```sh
.venv/bin/python .git/operator-preflight/accepted-handoff-001/independent_git.py
.venv/bin/python .git/operator-preflight/accepted-handoff-001/independent_previews.py
.venv/bin/python .git/operator-preflight/accepted-handoff-001/independent_boundaries.py
.venv/bin/python .git/operator-preflight/accepted-handoff-001/independent_refusals.py
node .git/operator-preflight/accepted-handoff-001/browser_qa.mjs
node .git/operator-preflight/accepted-handoff-001/browser_continue.mjs
node .git/operator-preflight/accepted-handoff-001/browser_narrow_finish.mjs
node .git/operator-preflight/accepted-handoff-001/browser_confirm.mjs
```

The interrupted initial browser script was continued from its last completed state rather than recreating an already committed candidate. The final targeted no-hooks invocation and raw outputs are retained with the private scripts. Exact screenshots, runtime facts, real Git receipt and verified source hashes remain under `.git/operator-preflight/accepted-handoff-001/`; launch capabilities and private paths are not publication artifacts.

All **720 original real-product metadata files** matched their prior SHA-256 baseline before and after independent verification. QA used its own isolated registry and disposable accepted projects; it never selected a real product for preview, stopping or commit mutation.

## Practical limits

This establishes observed local handoff on the current macOS machine and available toolchains. It does not establish a colleague's fresh-machine experience, every filesystem failure window, multi-user isolation, every symlink/submodule/Git layout, exhaustive large-file limits, a full real 180-second build-timeout wait, Linux/Windows runtime behavior, application feature correctness, comprehensive secret detection or release readiness. Unknown/unsafe layouts remain manual/refused rather than silently narrowed.

No dependency download, global tool/configuration change, live model call, real product commit, push, merge, hosted CI result, deployment, package signing or publication is claimed by this independent pass. Broad framework checks and the separate CLI smoke are coordinating-agent evidence and must be reported with their own exact results.
