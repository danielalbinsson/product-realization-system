# Browser intake and project setup: verification

Date: 2026-11-25. Scope: [browser intake to first working version](project-intake-scope.md), authorized by the user's explicit instruction to build the previously described complete flow. This report does not claim a separate approval of the detailed document or substitute broad development authorization for an actual setup/scope/candidate decision.

## Current result

The implementation and fixture-based complete flow are verified. All **40 framework validation/test scripts passed**. Independent setup/HTTP/production-sandbox checks and **15 parent browser observations** passed. The real live-model notes pilot is prepared at its exact setup-review gate; **I13 is pending user approval and real execution**, not passed by these fixtures.

## Independent execution

From the framework root, independent QA ran:

```sh
.venv/bin/python /tmp/intake-independent-qa.py
.venv/bin/python tools/test_project_setup.py
.venv/bin/python tools/test_dashboard.py
git diff --check
```

The private independent harness initially passed 10 cases in 3.577 seconds. The repository setup suite passed 16 cases in 3.376 seconds and the then-current dashboard suite passed 15 cases in 4.749 seconds. Role invocations in those cases were explicit fixtures; filesystem operations, Git initialization, HTTP and check subprocesses were real.

The independent recipe case also used the production Codex sandbox wrapper, with explicit loopback mode and genuine guest-start markers. Compile, unit and smoke checks passed; the smoke reported a newly started server, HTTP 200 and stopped server. Source fingerprints remained unchanged. No model was invoked in that sandbox check, and no fresh external-egress probe is claimed; the runtime policy itself was unchanged.

## Concurrency defect and correction

The first browser startup exposed a real defect not covered by the serial HTTP audit: concurrent project/intake/configuration GETs could compete for the store's nonblocking exclusive mutation lock. An initial reproduction produced **30 HTTP 200 and 6 HTTP 409 responses across 36 normal bootstrap requests**, leaving New project disabled in the browser.

Correction round 1 moved validated read-only atomic snapshots out of the mutation lock. Approval, write and setup locks remain exclusive. No sequential-fetch workaround hid the problem. A deterministic actual-HTTP regression now holds the global mutation lock while concurrent startup/saved-intake GETs return 200 and a competing write remains refused.

Independent QA passed six targeted correction checks in 0.566 seconds, including parallel reads, write exclusion, exact authority, draft invalidation, snapshot/restart and interrupted-run behavior. The new HTTP regression independently passed in 0.028 seconds. The corrected repository suites passed **16 setup and 16 dashboard tests**. Historical first-pass results are retained above rather than described as a clean initial browser pass.

## Acceptance coverage

| ID | Evidence |
| --- | --- |
| I1 | Saved draft/review survived store reload. Browser reload/reopen preserved the five entered fields. |
| I2 | Preview created no project and invoked no role. Input/template changes invalidated hashes; exact destination/manifest/recipe/checks/bounds were visible. |
| I3 | Wrong hash/empty actor refused. Exact setup approval was recorded before creation; fixture setup produced an unborn Git repository without commit or remote. |
| I4 | Traversal/absolute/dotted slugs, symlinks, replaced roots, existing empty/nonempty paths and approval-time collisions were refused without altering existing bytes. Browser refusal preserved input. |
| I5 | Independent faults after six durable setup checkpoints resumed only provably owned state, retaining one project and one lead. Ambiguous or modified partial data was preserved and blocked. |
| I6 | Project identities survived restart. Restart rotated the capability and created no job/role; an interrupted first lead was not replayed even through explicit setup retry. |
| I7 | Changed starter bytes invalidated pre-approval authority. The approved protected recipe snapshot survived later core-template changes. No hand-written project helper or dependency installation was needed. |
| I8 | Actual HTTP fixture setup reached the existing `first-feature` scope gate once. Browser controls then exercised scope approval, real recipe checks, fixture QA and candidate acceptance. |
| I9 | Production-sandbox compile/unit/nonce-bound HTTP smoke passed, with observed startup/answer/checked cleanup and unchanged source fingerprint. |
| I10 | Capability/origin/strict-field checks passed. Progress GET stayed responsive during a held fixture lead, duplicate setup was refused, and private snapshots/ownership/raw logs were withheld. |
| I11 | Batched desktop/narrow captures and browser interaction checks below passed. This is not a comprehensive accessibility certification. |
| I12 | Independent real filesystem, HTTP, interruption/retry, recipe and concurrent-read regressions passed. |
| I13 | Pending. Actual notes-pilot intake and exact setup preview exist; no project directory, Git repository or real role invocation has yet been authorized for that pilot. |

## Browser evidence

Browser QA used the existing transient Playwright/Chromium installation outside the repository after the integrated browser bootstrap had failed in the prior dashboard slice. No browser automation runtime dependency was added to the factory or starter.

Desktop **1440 × 960** and narrow **390 × 844** setup reviews both matched their viewport widths, without page overflow or uncaught script errors. The selected Review desk world was preserved. Inherited 10–11px functional metadata was raised to 12px during this new surface extension; the active design hook reported no remaining deterministic quality issue and no suppression rules were added.

Ten primary browser observations passed:

- Saving an intake creates no project directory.
- Saved fields survive reload and reopen.
- The exact setup hash is visible.
- Review creates no project directory.
- Desktop and narrow reviews have no horizontal overflow.
- Polling preserves unsaved idea text and field focus.
- Explicit fixture setup approval creates its Git repository.
- Open first feature hands off to the existing scope/check/QA/acceptance controls.
- No uncaught browser errors occur.

Five additional functional observations passed: Tab reaches all five idea fields; the New project control has zero transition duration under reduced motion; an existing-destination refusal is visible; it preserves the entered slug; and the existing app bytes remain unchanged.

The early private harness attempted to edit a review-screen field without first choosing Edit project idea; that locator failure was corrected in the harness, not counted as a product defect. Screenshots were captured in one desktop/narrow batch; no open-ended visual-polish loop followed. Private scripts/results/screenshots remain in the local `delivery-browser-qa-*` temporary directory rather than committed evidence containing local paths or capabilities.

## Final reviewed identities and full suite

| File | SHA256 |
| --- | --- |
| `delivery/project_setup.py` | `a501f644174a2097c25c89435dec61c89067dc7c408356c9131e803fc323e92c` |
| `delivery/dashboard.py` | `b226140b7a9b8e52b3d31c0b6cf2de178879ff2492411d6f327bdac1e6c74eca` |
| `starters/local-web/recipe.py` | `6a2acd310aacf28bce6d326878321b1094d68b4ae616843ca7378e6e0b8f89c3` |
| `tools/test_project_setup.py` | `3ba221cf2e090225ed5ce7e853b894c7bf858d559b572ca2146b8e63c5c2a8e7` |
| `tools/test_dashboard.py` | `5dcbf18f9fadbc3de355360eadb6999afa7d64540dcda8de83d55d1ce7196a5b` |

The coordinator ran `tools/check_identity.py`, `tools/check_containment.py`, `tools/check_ci_coverage.py`, `tools/validate.py` and every `tools/test_*.py`. All **40 scripts passed**, exit 0. Private per-script output and summary remain under the local `project-intake-validation-*` temporary log directory. No hosted CI, release, remote access or deployment is inferred.

The existing coordinator/adapter authority was reused. Actor labels remain local attribution, not authenticated identity proof. No new runtime dependencies or Paperclip activity were introduced. Actual setup, feature scope and candidate acceptance remain distinct exact decisions, including during the pending live pilot.
