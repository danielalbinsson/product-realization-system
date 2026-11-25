# Software automation: current status

Updated 2026-11-25 after the first accepted real-feature pilot (2026-11-24). Current claim: **a local coordinator has delivered an accepted real product feature through observed checks and independent QA, with explicit human gates and recorded operator intervention**. Full unattended delivery and cross-product reuse are not yet proven.

## Implemented

Reusable lifecycle/configuration assets, roles, templates, gates and evidence machinery; the sample-driven delivery run demonstration; and the real delivery work coordinator (lead → exact scope approval → engineer → frozen host checks → independent read-only QA → bounded fixes → exact candidate acceptance). Control state, locks, source binding, interruption recovery and finite bounds are implemented.

Host project checks default to no network. Explicit --check-network loopback is frozen into the definition/approval and permits local fixtures through managed proxy enforcement while denying external traffic. Role command permissions remain unchanged. No Paperclip requirement or automatic external release actions.

## Observed verification

Earlier loopback verification passed 30 coordinator tests and 21 execution-adapter tests. Seventeen real macOS sandbox assertions passed, including IPv4/IPv6 loopback connectivity, direct external IPv4 denial, proxy-denied external requests and Git metadata protection. These dated results are distinct from the current slice, full CI and other-platform verification. [Loopback QA](loopback-check-qa.md).

NoShitSherlock exact-port filtering reached human acceptance at candidate c9a8cc706b0f3e909c5191a40e1a3462481246f2b97c8ee5e9921ac784bdcc6e. Final frozen formatting, Clippy and test checks passed; 38 active tests passed and independent QA passed all 10 criteria. The local CLI/app bundle was rebuilt without source drift. [Pilot evidence](exact-port-pilot.md).

The pilot required 15 real role invocations across an initial unapproved proposal, the original blocked feature run, one blocked cleanup follow-up, and the accepted context-repair run. The user separately authorized follow-ups and exact scopes. No old failure was overwritten or budget silently reset. Manual setup, shared framework repair and packaging are recorded; this was not wholly unattended delivery.

## Feedback and continuation slice (2026-11-25)

Implemented next-invocation host-check excerpts and exact human-approved, limit-only extensions. Original scope/check/network authority remains fixed; consumed totals remain cumulative. `work extend` prepares review, `work approve-extension` records the exact decision, and a separate `work resume` executes. This is not interactive check execution inside an active role.

Independent QA passed all 12 subprocess/CLI scenarios and repeated all 46 coordinator tests with no blocking slice findings. The full local framework run passed 37 of 38 scripts. An unchanged adapter fixture's 0.2-second timeout assertion failed again in isolation and against exact `e131cb8` baseline files; the complete suite is not green. Repair that fixture's startup/descendant verification without weakening its guarantees before claiming a green broad regression run. [Detailed evidence and limits](work-continuation-qa.md).

The [approved core scope](work-continuation-scope.md) also contains a separately pending second-product proposal: offline exact-text duplicate warnings for family-calendar shared drafts. No product changes or existing run-budget extensions were made by this slice.

## Other pilot and remaining proof

The calendar pilot vklass-calendar-002 remains at its scope-approval gate. No engineering/QA or live Vklass coverage is established by that run. This accepted CLI feature does not establish school integration, the family MVP or every lifecycle milestone.

Next priorities: repair the observed baseline timeout fixture, approve and execute a second-product feature, then assess a small local dashboard over the proven workflow. Interactive in-role host-check feedback, arbitrary scope amendments, reusable source manifests and optional packaging checks remain deferred. Keep live/private-source access and release actions separately authorized.

The original milestone plan is historical. Formal milestone completion is not inferred just from this accepted feature. Existing Git-metadata evidence remains private, and hosted CI, Linux runtime, OS Accessibility automation, product release, merge or deployment are not inferred from local checks. User-authorized Git publication of this framework branch is an operator action, not automatic coordinator behavior.

## Earlier framework publication checks (before this slice)

On 2026-11-25, all 38 local framework validation/test scripts passed: `tools/check_identity.py`, `tools/check_containment.py`, `tools/check_ci_coverage.py`, `tools/validate.py`, and every `tools/test_*.py`. Changed documentation passed local-link and whitespace checks. These are local results; hosted CI is not claimed. The earlier 17 sandbox assertions in the loopback QA report are separate runtime evidence, not probes repeated during publication. Raw local logs remain unpublished.

The earlier green 38-script publication run above predates the feedback/continuation work. The newer 37/38 result and reproduced baseline failure are recorded separately; the earlier result has not been substituted for current verification.
