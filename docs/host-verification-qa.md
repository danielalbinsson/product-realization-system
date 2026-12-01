# Host verification: independent QA

2026-11-27. Scope: [host-verification-scope.md](host-verification-scope.md). Independent QA follows the shared quality/security role and test/security report templates.

**Baseline commit:** `dbefd4bebef926d640999f993709a2647de1faaf`, branch `feat/local-control-room`, plus the tested uncommitted working tree. There is no PR, release commit or hosted CI result for this report. Protected source hashes identify the executable files reviewed; this is local component evidence.

All role reports, decisions and acceptance in QA fixtures are explicitly synthetic. No actual project was started, approved, resumed or accepted by this QA pass. Actual native application behavior remains unverified until the guided desktop observations are collected.

## Plan and observed results

The prewritten independent plan and scripts are under `.git/operator-preflight/verification-qa-001/`. QA exercised real disposable Git repositories, actual loopback HTTP, real local helper processes and owned TCP listeners. The fake host helper provides controlled report/error cases; it is not evidence about NoShitSherlock's native GUI.

The independent backend/CLI/HTTP suite passed **13 scenarios**, followed by **2 passing bounded follow-ups** for missing/replaced recipes (**15 distinct scenarios**):

| Scenario | Observed assertion |
| --- | --- |
| Exact successful continuation | A matching passed receipt supplies host evidence to the next QA prompt, consumes one additional role call, preserves the frozen definition/fix count and stops at human candidate acceptance. |
| False-pass refusal | Exit zero alone, missing/partial/false observations, missing artifacts and a nonzero exit paired with a pass report cannot create a usable pass receipt. |
| Source and artifact binding | Mutated candidate sources, blockers, recipe/helper bytes or captured artifacts refuse execution/continuation. Wrong recipe/candidate hashes are refused. |
| Safe evidence | Symlink/traversal artifacts and unsafe journal metadata are unavailable without exposing their target text. |
| Missing/replaced recipe follow-ups | Removing the required recipe does not restore text-resume authority. A reviewed replacement enables a new explicit attempt, preserves the old receipt, and cannot inherit its pass. |
| No replay after restart | A reserved request viewed through a restarted manager is interrupted/inspectable; reads leave JSON bytes unchanged and repeated reservation is refused. |
| Guided controls | Capture is a typed current-step operation; wrong steps and Next when disabled are refused. Cancel completes with no pass receipt. |
| Cleanup and timeout | Actual owned helper children are reaped after cancellation. The real ten-second timeout terminates its owned process group within the asserted bound. |
| HTTP boundary | Capability, Origin, Host and strict payload checks remain enforced. Reads and host verification instantiate no model executor; old text-resume cannot bypass configured verification. |
| Cross-client control | A CLI-style host session can be inspected/captured/cancelled from a dashboard without a local dashboard future. Live process identity is required. |
| Separate host/QA activity | Host verification progress does not label the canonical blocked QA role as running or add a QA call. |
| CLI parity | The actual CLI parser/handler registers, inspects and executes the same recipe contract, then continues through the exact receipt using a fixture role adapter. |
| Candidate change after a fix | A new source candidate invalidates old proof before the next QA dispatch; no phantom role attempt or inflight marker is created. |

The native-adapter independent suite passed **9 scenarios**: exact owner/port/control/footer matching; unchanged query/runtime/purpose/Port-control binding; PID/port numeric collisions; no Next or Capture declaration bypass; owned-listener cancellation preserving an unrelated listener; permission denial before child creation; cleanup failure downgrading a claimed pass; and refusal to use an existing binary without a reviewed fresh build.

An independent actual macOS `--preflight-only` run compiled the capture helper and observed **Screen Capture=true, Accessibility=false, event posting=false**. It created no GUI or listener fixtures and returned **blocked**, with all three native behavior observations still blocked. This is capability evidence, not a desktop behavior pass.

Commands executed from the framework directory:

```sh
.venv/bin/python .git/operator-preflight/verification-qa-001/independent_qa.py
.venv/bin/python .git/operator-preflight/verification-qa-001/native_independent_qa.py
.venv/bin/python .git/operator-preflight/verification-qa-001/independent_qa.py IndependentVerificationTests.test_missing_recipe_cannot_restore_free_text_bypass
.venv/bin/python .git/operator-preflight/verification-qa-001/independent_qa.py IndependentVerificationTests.test_reviewed_replacement_recipe_never_reuses_previous_pass
.venv/bin/python tools/test_host_verification.py
.venv/bin/python -W error::ResourceWarning -m unittest adapters.native.test_port_filter
.venv/bin/python tools/test_dashboard.py
.venv/bin/python tools/test_work_coordinator.py
```

The focused/regression suites passed **12 host verification tests**, **8 native adapter tests**, **21 dashboard tests** and **46 coordinator tests**. Raw local logs, capability results and source hashes remain private under the directory above. No full-framework or browser result is inferred from these focused commands.

## Acceptance condition coverage

| AC | Requirement | Asserts it? | Independent result |
| --- | --- | --- | --- |
| 1 | Concrete reviewed action, explicit start, no browser argv | Yes for CLI/HTTP; browser owned by coordinator | Backend/CLI pass; GUI coverage recorded separately |
| 2 | Frozen recipe and candidate/blocker/artifact identities | Yes | Pass |
| 3 | Bounded progress, cancellation, no replay, guarded worker | Yes with actual fixture processes and HTTP | Pass |
| 4 | Native owner/CLI/control/manual/Live observations | Predicates, owned listeners and cleanup only | Partial: actual guided native application observations remain outstanding |
| 5 | Actual capabilities, guided controls cannot force pass | Yes for actual preflight and negative predicates | Capability/contract pass; complete native interaction not claimed |
| 6 | Matching receipt to bounded QA, human acceptance retained | Yes | Pass |
| 7 | GUI and CLI/chat operation | CLI/HTTP asserted; browser owned by coordinator | CLI/backend pass; browser coverage recorded separately |
| 8 | Independent bindings/refusal/cleanup and honest evidence | Yes for the stated independent scope | Pass; root broad/browser evidence remains separate |

## Corrections verified

Source review found that query/runtime/purpose changes could hide an owner and masquerade as refresh. The native adapter now binds a short fixed query marker and unchanged visible controls. A second concern allowed an unanchored Port regex to match an empty-state mention rather than the actual input; the Port control is now anchored. Generic `no ` matching could treat “No process selected” as a successful empty result; the adapter now requires the candidate's actual “No matching TCP listeners on port N” phrase. Independent negative cases passed after these corrections.

The adapter also now requires a reviewed build even when a cached executable exists and checks the binary hash again before pass. The independent stale-binary case passed.

The backend now checks stale receipts before QA dispatch, separates host activity from actual coordinator/QA activity, and uses stable process start/UID identity across Python launcher exec transitions. Independent candidate-change and cross-client cases passed. The focused suite also checks artifact revalidation at QA/acceptance boundaries.

Initial QA harness assumptions were corrected: optional state `acceptance` is read with `get`; guided operations deliberately return HTTP 202; CLI code 2 denotes a review/human-wait state; live cross-client assertions wait for the persisted helper identity; and native automatic observation may occur during a Next attempt but cannot pass without predicates. A direct-path native test command lacked the package import root; the recorded module-form command passes. The missing-recipe test also initially inspected the internal configured property instead of the required marker/public configured view; correcting that assertion verified the intended guard. These were not remaining product defects.

## Security review

| Item | Verdict | Note |
| --- | --- | --- |
| Input handling | Pass | Recipe schema, exact hashes, typed operations and bounded structured reports are validated. Browser requests cannot provide command argv. |
| Output handling | Pass for reviewed backend | Typed bounded summaries are projected. Browser text rendering is covered separately by the coordinator. |
| Authentication | Pass | New HTTP operations retain per-launch capability and Origin/Host protections. |
| Authorization | Pass | Explicit reviewed recipe/candidate and current receipt bind execution and continuation. Free-text configured-prerequisite bypass is refused. |
| Secrets | Pass for reviewed artifacts | Independent fixtures/report contain no live launch token or private product prompts. This is not a repository-wide secret audit. |
| Dependencies | Pass | Existing Python infrastructure plus macOS system capture/Vision frameworks; no new downloaded service or credential is needed. |
| Data at rest/in transit | Pass | Receipts/helpers/artifacts are protected local metadata, with revalidated hashes and loopback HTTP. Native screenshots may contain local app paths and stay local. |
| Logging | Pass for reviewed artifacts | Private logs contain fixture outputs/capabilities. Raw actual product evidence was not published by QA. |
| Error handling | Pass | Malformed, unsafe, missing, false and stale evidence fail closed; a successful process exit alone is insufficient. |
| Bounded work | Pass for exercised limits | Real cancellation/timeout and owned-child cleanup passed; no automatic replay or unlimited retry was introduced. |
| Permissions/blast radius | Pass within reviewed scope | This intentionally adds reviewed host verification, separate from frozen project checks. Screenshots target only the owned app; cleanup targets only owned processes. Actual event posting is unavailable and not bypassed. |
| Reversibility | Pass | The code can be withdrawn without rewriting original blocked-run evidence; uncertain execution requires explicit inspection/recovery. |

## Limits and handoff

No blocking findings remain in the reviewed backend/native-contract scope. This report does **not** establish that the current NoShitSherlock GUI-port feature has passed its missing native checks. Its actual manual/Live interaction and window OCR calibration require the real guided session and user actions. The UI must retain the blocked product run until those observations pass and QA accepts the candidate.

Root owns browser layout, guide/cancel usability, input preservation, progress across tabs, actual recipe registration and real project handoff. Scale/load, hosted CI, native OS input automation, other operating systems, publication and deployment were not verified. A typed observation from a controlled test helper is not substituted for native desktop evidence.


## Coordinating agent browser, registration and broad regression pass

A disposable project with synthetic role reports and an actual local helper exercised the full GUI contract. The primary browser pass recorded **16 passing observations**: the configured blocker removes the prerequisite text field; reads dispatch no roles; attribution is suggested; exact candidate/effects are reviewable; the owning worker allows capture/cancel; cancellation preserves the QA pause and budget; retry supplies guided instructions in Activity; narrow layouts do not overflow; a passed receipt does not auto-resume; evidence appears in Changes & verification; explicit Continue invokes one additional QA role; acceptance stays human; and evidence survives continuation. These scripted helper observations are explicitly **synthetic**, not native NoShitSherlock proof.

Final desktop/narrow confirmation recorded **16 further passing observations** against the actual blocked NoShitSherlock task, using reads and unsent browser input only. Both sizes showed the three registered native checks, enabled Run verification, absent free-text resolution and absent premature Continue, a concrete action in Activity, attribution drafts preserved across tabs/polling, no horizontal page overflow and no runtime errors. An initial confirmation assertion raced the asynchronous task-detail load; waiting for the workspace/card resolved the harness timing issue. No actual verification or role was started by this confirmation.

One primary visual batch and one confirmation covered 1440×960 and 390×844. The correction removed a duplicated section rule and explains why Continue remains disabled briefly while the active worker finishes. A final API-copy correction replaces the generic idle blocked activity label with **Host verification needed** and points to Run verification; the affected **21 HTTP tests** passed afterward.

| Before | After | Why |
| --- | --- | --- |
| A generic prerequisite textbox required the user to invent a resolution statement | A registered check with Run verification and concrete guided controls | Provide an action that can actually collect the missing evidence |
| A typed reason could resume the configured missing check | Candidate/blocker/recipe/artifact-bound receipt required | Preserve the original QA requirement and evidence integrity |
| Activity stopped at a generic blocked message | Verification progress, exact instructions and capture/cancel actions | Make the next step visible from the task workspace |
| Passing verification immediately implied more work might start | Explicit Continue to QA with preserved budgets and human acceptance | Keep observations, role invocation and acceptance distinct |

All **44 framework validation/test scripts** passed in the broad local run, plus the native helper unit suite. Final focused results were **12 host-verification tests**, **21 HTTP tests**, **46 coordinator tests** and **8 portable native tests**. The late registered-recipe replacement regression and API-copy change were verified by their affected focused suites after the broad run. JavaScript syntax, Python compilation, CI coverage, whitespace and changed-document links were checked. Broad logs remain private at `/var/folders/r8/5lxb5qls3j70jf5jp40g08sr0000gn/T/host-verification-validation-veowwse9/`; browser logs/captures/scripts are in the existing private temporary browser QA directory and `.git/operator-preflight/verification-001/`.

The concrete native recipe was generated, inspected and registered under the user's requested implementation. Registration freezes the Python/Swift helper bytes, offline build and local effects for the existing blocked candidate; it is not a native-pass assertion or a new product approval. The live server was gracefully restarted while idle and the refreshed launch URL opened locally. At handoff the actual task is still blocked with **3 of 5 role calls consumed**, the recipe is **reviewable/runnable**, continuation is **unavailable**, and no actual native verification attempt has started. The source candidate and all **38 pre-existing run-evidence files** were unchanged. Supplemental registration metadata was added separately, including the required-recipe marker.

Actual safe preflight observed screen capture available and Accessibility/event input unavailable. The registered helper therefore guides real user actions in an owned native window and requires machine-checked captures. The current product's actual owner/manual/Live native observations remain unverified until the user runs those steps; no release bundle, publication, hosted CI or native pass is claimed by this implementation slice.


## Targeted guided-check feedback repair (2026-11-30)

The first real guided owner step exposed a usability defect. The saved owned-window image showed the correct query, listener PID and port, but the dedicated search OCR region also included the magnifier icon and returned an extra `Q`. Live remained enabled, so the first paused-owner step still correctly could not pass. The generic mismatch message did not distinguish those two facts.

Independent QA rebuilt the repaired Swift observer and ran it against that **original saved native-window PNG**, without launching or controlling an application. The narrowed query region returned the exact marker. Exact-query validation still refused a genuinely supplied `Q` prefix, a suffix and a different marker; the predicate was not relaxed to strip arbitrary input. Those wrong-query checks exercise predicate inputs, not newly typed native-window screenshots.

**16 targeted observations passed**: actual saved-image OCR and filter recognition; wrong-query refusals; specific Live-off feedback for the actual capture; manual-refresh and Live-enable instructions for their corresponding observed states; and a controlled replay that kept the paused-owner step blocked, retained no passing capture and created no passing observation. The actual feedback was: “Uncheck Live in the native app. Its footer must say Live refresh paused.” The portable native suite also passed **9 tests** with ResourceWarnings treated as errors.

```sh
/usr/bin/swiftc -module-cache-path .git/operator-preflight/verification-feedback-001/swift-cache adapters/native/macos_capture.swift -o .git/operator-preflight/verification-feedback-001/capture-fixed
.git/operator-preflight/verification-feedback-001/capture-fixed ocr .git/operator-preflight/verification-feedback-001/current-window.png
.venv/bin/python .git/operator-preflight/verification-feedback-001/feedback_qa.py
.venv/bin/python -W error::ResourceWarning -m unittest adapters.native.test_port_filter
```

Before/after checks confirmed identical original screenshot and coordinator-state bytes, and the product source fingerprint still matched the approved candidate. The actual run remained **blocked in QA with 3 of 5 role calls consumed**. No real native pass, QA continuation or product-source edit was performed by this repair's independent tests. Private captures, OCR outputs, results and source hashes remain under `.git/operator-preflight/verification-feedback-001/`. Root owns the prominent browser feedback verification and exact recipe re-registration; actual guided user actions are still required.
