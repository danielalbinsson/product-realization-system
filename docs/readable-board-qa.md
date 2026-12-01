# Test report: readable project progress and task workspace

Date: 2026-11-27. Independent QA followed the three-role responsibilities in `TEAM.md`, the quality/security reviewer guidance and the test/security report templates. Scope: [readable-board-scope.md](readable-board-scope.md).

The repository baseline HEAD was `dbefd4bebef926d640999f993709a2647de1faaf`; the reviewed implementation is an **uncommitted working tree**, not that baseline commit alone. Exact backend/test SHA-256 identities are recorded privately in `.git/operator-preflight/readable-board-qa-001/verified-source-hashes.json`. No PR, hosted CI, publication or release result is inferred.

## The plan behind this report

Independently exercise actual local HTTP routes over disposable Git repositories and fixture roles. Assert project isolation, read-only snapshots, accepted canonical completion, candidate-bound current-round check/QA facts, actionable human gates, inactive saved execution, malformed/missing evidence and existing HTTP boundaries. Use a genuinely active guarded fixture worker and a paused real host-check subprocess path to distinguish live observations from saved statuses. Root verifies the frontend in a separate bounded browser pass; this backend report does not substitute for that pass.

## Observed verification

The independent filesystem/HTTP suite passed **11 of 11 scenarios**:

| Scenario | What was asserted | Result |
| --- | --- | --- |
| Project overview and isolation | Four overview groups exist; another project's task is absent; reads preserve JSON metadata bytes and invoke no roles. | Pass |
| Scope-review gate | Planning has no completed implementation/check/QA claim; an approval consequence exists; unlinked original run stays accessible. | Pass |
| Accepted canonical task | Human task title replaces the run ID as primary title; one actual host check and QA acceptance are recorded; completion requires accepted canonical evidence; changed paths are explicitly engineer-reported and have limitations. | Pass |
| Candidate review | A checked/QA-reviewed candidate awaiting acceptance remains a decision, with acceptance unrecorded. | Pass |
| Failed check | A real nonzero subprocess check is failed; QA and acceptance are not reported as successful. | Pass |
| Correction round and candidate drift | Prior-round results lose their green status after a fix request; mismatched candidate evidence cannot make checks or QA green. | Pass |
| Inactive inflight and missing evidence | Saved inflight data without an active server future needs inspection; a missing canonical state remains visible and is not completed. | Pass |
| HTTP and unsafe evidence | Wrong capability, Host and Origin are refused; symlinked state is not read and the unavailable original run remains visible under Needs you. | Pass |
| Genuine active planning | The guarded dashboard worker appears under Working now, then moves to scope review after the lead completes; reads add no role dispatch. | Pass |
| Malformed report fields | Invalid report field shapes do not become raw objects/commands or invented proof; valid reported paths and limitations remain available. | Pass |
| Active check before result append | A currently executing check row is Running before a finished result exists; it becomes Passed only after observed completion. | Pass |

Commands, run from the framework directory:

```sh
.venv/bin/python .git/operator-preflight/readable-board-qa-001/independent_qa.py
.venv/bin/python tools/test_project_overview.py
.venv/bin/python tools/test_dashboard.py
```

The focused project-overview suite passed **7 tests**. The final dashboard HTTP regression suite passed **19 tests**. Scripts and raw logs remain private in `.git/operator-preflight/readable-board-qa-001/`. These tests used synthetic role reports and synthetic operator decisions; the project check commands were real local subprocesses. No actual product task was started, approved or accepted by independent QA.

## Acceptance condition coverage

| AC | Independent coverage | Asserts it? | Result / remaining work |
| --- | --- | --- | --- |
| 1 | Overview groups, task titles, completed/current/decision/queued classification | Yes, API | Pass; visual opening/defaults verified separately by root |
| 2 | Factual outcome/status, next action/consequence, observed update fields | Yes, API facts | Pass; user-facing wording/readability belongs to root browser pass |
| 3 | Changes/check/QA/acceptance data and provenance | Yes, API | Pass for data; three-tab interaction is root browser coverage |
| 4 | Canonical acceptance, candidate/round check binding, reported file limitations | Yes | Pass |
| 5 | Canonical original-state bytes unchanged; unlinked/unavailable attempts retained | Yes | Pass |
| 6 | Existing dashboard profile/task/scope/extension/acceptance HTTP regressions | Yes | Pass; intake/UI regressions are recorded separately by root |
| 7 | Backend snapshots do not mutate inputs/state or dispatch work | Yes, backend only | UI tab/focus/draft/polling behavior remains root browser coverage |
| 8 | Project separation, malformed/missing evidence, capability/Host/Origin, symlink refusal | Yes | Pass for backend boundary; text rendering belongs to browser coverage |

## Security review

| Item | Verdict | Evidence and limit |
| --- | --- | --- |
| Input handling | Pass | Pure projection guards report field shapes; unsafe evidence is unavailable; commands are not generated from these fields. |
| Output handling | Pass for backend | Bounded typed JSON/provenance is projected; malformed report objects do not become changed paths. HTML text rendering remains a browser assertion. |
| Authentication | Pass | Missing/wrong capability remains refused on existing routes. |
| Authorization and object separation | Pass | Registered-project routes remain isolated; no mutation operation was added by the projection. |
| Secrets | Pass for reviewed artifacts | Independent scripts/reports contain no live capability or private product data; raw production logs were not published. |
| Dependencies | Pass | The reviewed projection uses existing Python infrastructure and standard-library code; no new runtime dependency is required. |
| Data at rest/in transit | Pass | Reads leave coordinator/backlog JSON bytes unchanged; protected state remains local and existing authenticated loopback HTTP serves summaries. |
| Logging | Pass for reviewed artifacts | Private test logs record fixture outcomes; no actual project prompts or raw execution output appear in this report. |
| Error handling | Pass | Missing/symlinked state stays inspectable without reading its target or marking completion. |
| Bounded work | Pass for focused projection | Check/report lists and text are bounded by projection limits; no retries or executor creation were introduced by reads. Large-volume project load was not benchmarked. |
| Permissions/blast radius | Pass | No scope, check, network, budget, recovery or acceptance authority was broadened. |
| Reversibility | Pass | Projection/UI changes can be withdrawn without rewriting original task/run evidence. |

## Review corrections and test corrections

Before independent execution, source review raised a candidate-binding concern for QA success. The engineer bound checks/QA/acceptance to actual candidate/checkpoint evidence; the correction-round and mismatched-candidate scenarios passed afterward. The engineer also completed active-check row identification before the finished result is appended and retained unavailable unlinked-run presentation; the independent live-check and unsafe-evidence cases passed on that source.

An independent test helper initially used the reserved `unittest.TestCase.run` name and was renamed; that was a QA harness error. The existing dashboard suite then flagged its old static “Work queue” HTML expectation after the intended heading changed to “Tasks”. The engineer aligned the assertion to the actual Tasks heading and project overview control, and all 19 HTTP tests passed. Neither issue is recorded as a remaining runtime defect.

## Uncovered conditions and limits

Root owns desktop/narrow browser verification of the approved layout, keyboard tabs, task/attempt navigation, unsaved field reconciliation, active output scrolling/disclosures and approval-field focus. No claim about those interactions is made by this independent backend-only pass until root records their observed result. Real project inspection is read-only and belongs to the coordinating agent.

No another live-model feature delivery, full hosted CI, native OS input automation, load benchmark, other-platform runtime, publication, merge or deployment is established. Reported changed paths are **role reports**, not a reconstructed historical Git diff. Project-check counts are counts of observed configured commands, not test counts extracted from model prose.


## Outcome-source correction: bounded independent follow-up

The coordinating agent observed a real accepted run whose engineer-time summary still said “checks/QA pending”. That was historically accurate at engineering time but contradicted the now accepted outcome when used as the primary task summary. The backend now prefers the **current candidate-bound accepted QA summary** for accepted/candidate-review presentation, exposes `summary_source: qa_report`, and retains the original engineer summary in the reported Changes section.

Independent QA ran only three affected disposable-fixture cases after that correction; **3 of 3 passed**. The cases asserted (1) accepted canonical task summary uses fresh QA while preserving the original engineer report, (2) awaiting-candidate-review summary uses fresh QA without marking the task complete, and (3) a new correction round excludes stale QA summary/green checks. These are real HTTP reads of fixture-backed coordinator state, not actual product mutations or another broad audit.

```sh
.venv/bin/python .git/operator-preflight/readable-board-qa-001/outcome_followup.py
```

The private follow-up script/log and exact corrected backend/test hashes are saved beneath `.git/operator-preflight/readable-board-qa-001/`. Root separately records frontend stale-summary fallback checks, browser observations and the broad framework run. No blocking finding remains from this bounded recheck.


## Coordinating agent browser and integration verification

The primary browser flow passed **25 observations**, followed by **5 supplemental observations**, **19 final confirmation observations**, and **2 targeted stale-report observations**: **51 passing observations** in total. Mutations used two disposable Git projects and fixture executors; actual Calendar/NoShitSherlock interactions were read-only.

Coverage included the four project questions, human task titles, default Overview, engineer-reported paths, actual QA criterion verdicts, Arrow/End tab navigation, original History access, approval text/focus preservation across tabs/polling, project isolation, per-project drafts, canonical whitespace saves, exactly one explicit planning call, automatic Activity selection, preservation of a reader-selected tab during live work, correct Working now membership, project intake/return, hidden-tab output scroll preservation, accurate not-started checks, and desktop/narrow layouts without page overflow. A delayed genuine fixture planning response did not switch the reader back from another project.

The targeted browser test supplied a current empty verification report alongside sentinel prior-round handoff summaries. The verification tab displayed the missing-current-report state and excluded both stale QA and engineer success text. This corrected a frontend fallback that could otherwise bypass the backend's current-cycle evidence projection. Original reports were not changed.

Harness corrections used the actual labels “Changes reported by the engineer” and “Read the acceptance evidence”, and waited for save/project-loading acknowledgements before asserting. Earlier premature assertions were harness timing/label errors; the observed post-acknowledgement behavior passed. No remaining product defect was inferred from those timeouts.

A single batched visual inspection covered desktop 1440×960 and narrow 390×844. One correction batch removed repeated state/unstarted-verification boilerplate from overview rows, kept completed/candidate verification summaries, corrected singular check wording and added inline report-source prefixes. Final confirmation inspected the actual NoShitSherlock overview/task at both sizes. Current API reads separately verified the later QA-outcome preference correction without another visual-polish cycle.

| Before | After | Why |
| --- | --- | --- |
| A technical run list and empty detail pane greeted each project | A full-width overview answers four progress questions | Make project state understandable immediately |
| Run IDs and detailed evidence dominated task reading | Human titles and Overview, Activity, Changes & verification tabs | Keep purpose, live work and recorded evidence findable |
| Repeated status and unstarted-check prose lengthened every overview row | A concise state, summary and next action/consequence | Improve scanning on desktop and narrow windows |
| Earlier engineer “QA pending” prose appeared on an accepted outcome | Current candidate-bound QA summary is preferred; old report remains under Changes | Keep the overview current while preserving evidence |

All **43** local framework validation/test scripts passed in the broad run. Final outcome/copy changes were followed by **8 projection tests** and **19 dashboard HTTP tests** passing; independent outcome follow-up passed **3** cases. JavaScript syntax, Python compilation, whitespace, CI coverage and changed-document local links were verified separately. Broad logs remain private at `/var/folders/r8/5lxb5qls3j70jf5jp40g08sr0000gn/T/readable-board-validation-rgc_sanj/`. Browser scripts/logs/captures remain in the existing private temporary browser QA directory and `.git/operator-preflight/readable-board-001/`.

The existing dashboard was idle before graceful restart with its durable registry. Final authenticated reads show the GUI-port task still at scope review and the completed CLI task using its current accepted QA summary. All **272 original task/run evidence files** had identical before/after SHA-256 digests. No real task was started, approved or accepted by this slice, and startup replayed no work. The refreshed per-launch URL was opened locally. This establishes local UI/projection behavior; it does not establish another live-model delivery, hosted CI, publication, other-platform runtime or scale performance.
