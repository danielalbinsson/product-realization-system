# Project backlog: independent QA

Date: 2026-11-25. Scope: [project-backlog-scope.md](project-backlog-scope.md). Independent QA exercised the task store and a real loopback HTTP server using disposable Git repositories. Role outputs and operator actors were explicitly synthetic fixtures; no real model, real product scope approval or reusable profile adoption was inferred.

## Observed result

The independent filesystem/HTTP suite passed **11 scenarios** after one implementation correction:

| Scenario | Observed result |
| --- | --- |
| Save/edit/restart/order | Saved fields and default Normal priority survive restart; explicit priority ordering is stable; no executor call occurs. |
| Exact reusable profile | Proposal exposes exact checks and remains unadopted; stale hashes and planning without adoption are refused; proposal/adoption invoke no roles. |
| Frozen planning | Task revision and adopted checks freeze into one deterministic run; edits and duplicate planning are refused; the lead stops at exact scope approval. |
| Interrupted planning | A failed role is not replayed after restart, and the task surfaces a recovery decision. |
| Changed protected recipe | Changed helper bytes invalidate the profile and prevent planning. |
| Immutable history | An unaccepted canonical run is refused; accepted canonical history completes the task; every original run-file digest remains unchanged; duplicate grouping is refused. |
| HTTP boundary | Missing capability, missing Origin, invalid Host and extra command fields are refused; repeated Plan does not duplicate dispatch; unlinked runs remain visible. |
| Concurrent reservation | Exactly one reservation succeeds, with no role dispatch from reservation itself. |
| Post-reservation change | A protected helper changed after reservation is refused before an executor is instantiated. |
| Symlink recipe | Replacing a protected helper with a symlink invalidates review and prevents adoption. |
| Reviewed project setup | A genuinely reviewed fixture setup provides a reusable recipe before first candidate acceptance; separate profile adoption is required and adds no role invocation. |

Commands, from the framework directory:

```sh
.venv/bin/python .git/operator-preflight/project-backlog-qa-001/independent_qa.py
.venv/bin/python tools/test_dashboard.py
.venv/bin/python tools/test_project_setup.py
```

The existing dashboard HTTP suite passed **17 tests**, and the project setup suite passed **16 tests**. Local scripts and raw logs remain in protected Git metadata beneath `.git/operator-preflight/project-backlog-qa-001/`; they contain disposable fixture paths and are not publication artifacts.

## Correction verified

The first independent pass found that a failed planning worker retained a coordinator inflight marker and the board displayed “In progress” indefinitely. The engineer changed projection to distinguish a genuinely active local job from a failed or abandoned planning journal. The repeated interruption test passed with the task in “Needs your decision” and no second role call. Coordinator state and recovery authority were not rewritten by this correction.

Two added-test setup assumptions were corrected in QA itself: fixture paths must be canonical on macOS, and the setup provenance kind is `reviewed_setup`. These were not implementation defects.

## Limits

This report verifies task/profile persistence, planning authority and HTTP behavior. Browser layout, keyboard behavior, reduced motion, actual NoShitSherlock grouping, the broad framework run and live dashboard restart are recorded separately by the coordinating agent. A synthetic executor does not prove another live-model delivery. No commit, push, merge, deployment, hosted CI or non-macOS runtime result is claimed.


## Coordinating agent browser and integration verification

The parent browser pass recorded 12 successful primary observations and 16 final confirmation observations using Chromium at 1440×960 and 390×844 with reduced motion. It observed Add task without dispatch, default priority, unsaved draft preservation during polling/navigation, profile proposal/adoption without dispatch, one explicit planning invocation, engineering paused at exact scope approval, refresh without replay, keyboard field order, evidence-preserving browser history grouping and no horizontal page overflow or browser exceptions. Profile adoption and role calls were confined to a disposable fixture. Real project views were inspected without adopting their proposed profile or starting work.

An initial browser startup failure exposed missing Add task/profile buttons in the HTML shell; the engineer added them and checked all static element references. The single visual correction aligned queue buttons and empty-state copy with row insets. Desktop/narrow screenshots were inspected before that correction and confirmed afterward. Test-harness corrections used the actual “Approve scope and run” label, fresh fixture state and the mobile “Back to work queue” navigation; their earlier timeouts were not app failures.

| Before | After | Why |
| --- | --- | --- |
| Raw attempts mixed into the work queue | Four task sections with next actions and original attempt history | Show the current decision without losing evidence |
| New queue controls and empty text flush against the pane edge | Shared heading/row insets at each breakpoint | Preserve the existing Review desk alignment |
| Task text lost its context when moving to profile review | Saved draft restored when returning | Allow deliberate profile review without retyping |

The actual NoShitSherlock migration used the authenticated local HTTP API: four exact-port attempts are grouped beneath **Exact port filter**, canonical `exact-port-context-001`. All **195 original evidence files** had identical before/after SHA-256 digests; the product source fingerprint was unchanged. A reusable check profile was proposed from that accepted run and remains **unadopted**, ready for the user's exact review. No agent was invoked by this migration. Protected migration evidence is in `.git/operator-preflight/project-backlog-baseline-001/`.

All **41** local framework validation/test scripts passed after the final backend changes: every `tools/check_*.py`, every `tools/test_*.py` and `tools/validate.py`. The focused task suite has **7 tests**, HTTP suite **17**, setup suite **16**. Changed source passed Python compilation, JavaScript syntax and whitespace checks; the new task suite is included in CI. Raw broad-run logs are private under `/var/folders/r8/5lxb5qls3j70jf5jp40g08sr0000gn/T/project-backlog-validation-aaipeo28/`. This is local verification, not a hosted CI result.

The live dashboard was restarted on loopback port 8765 with its durable registry and a new capability; startup did not replay a job. Browser logs/screenshots remain in the private temporary browser QA directory. The earlier notes-app live intake pilot remains at its separate exact setup approval gate; this slice does not establish another live-model delivery or approve that pilot.
