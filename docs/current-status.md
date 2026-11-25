# Software automation: current status

Updated 2026-11-25 after the first accepted real-feature pilot (2026-11-24). Current claim: **a local coordinator has delivered an accepted real product feature through observed checks and independent QA, with explicit human gates and recorded operator intervention**. Full unattended delivery and cross-product reuse are not yet proven.

## Implemented

Reusable lifecycle/configuration assets, roles, templates, gates and evidence machinery; the sample-driven delivery run demonstration; and the real delivery work coordinator (lead → exact scope approval → engineer → frozen host checks → independent read-only QA → bounded fixes → exact candidate acceptance). Control state, locks, source binding, interruption recovery and finite bounds are implemented.

Host project checks default to no network. Explicit --check-network loopback is frozen into the definition/approval and permits local fixtures through managed proxy enforcement while denying external traffic. Role command permissions remain unchanged. No Paperclip requirement or automatic external release actions.

## Observed verification

Independent focused framework suites passed 30 coordinator tests and 21 execution-adapter tests. Seventeen real macOS sandbox assertions passed, including IPv4/IPv6 loopback connectivity, direct external IPv4 denial, proxy-denied external requests and Git metadata protection. These are distinct from full CI or other-platform verification. [Loopback QA](loopback-check-qa.md).

NoShitSherlock exact-port filtering reached human acceptance at candidate c9a8cc706b0f3e909c5191a40e1a3462481246f2b97c8ee5e9921ac784bdcc6e. Final frozen formatting, Clippy and test checks passed; 38 active tests passed and independent QA passed all 10 criteria. The local CLI/app bundle was rebuilt without source drift. [Pilot evidence](exact-port-pilot.md).

The pilot required 15 real role invocations across an initial unapproved proposal, the original blocked feature run, one blocked cleanup follow-up, and the accepted context-repair run. The user separately authorized follow-ups and exact scopes. No old failure was overwritten or budget silently reset. Manual setup, shared framework repair and packaging are recorded; this was not wholly unattended delivery.

## Other pilot and remaining proof

The calendar pilot vklass-calendar-002 remains at its scope-approval gate. No engineering/QA or live Vklass coverage is established by that run. This accepted CLI feature does not establish school integration, the family MVP or every lifecycle milestone.

Next priorities: trusted in-role feedback from frozen host checks; a reviewable scope/budget amendment path that retains history; reusable source manifests and optional packaging checks; and a configuration-driven second-product run with measured core changes. Keep live/private-source access and release actions separately authorized.

The original milestone plan is historical. Formal milestone completion is not inferred just from this accepted feature. Existing Git-metadata evidence remains private, and hosted CI, Linux runtime, OS Accessibility automation, product release, merge or deployment are not inferred from local checks. User-authorized Git publication of this framework branch is an operator action, not automatic coordinator behavior.

## Framework publication checks

On 2026-11-25, all 38 local framework validation/test scripts passed: `tools/check_identity.py`, `tools/check_containment.py`, `tools/check_ci_coverage.py`, `tools/validate.py`, and every `tools/test_*.py`. Changed documentation passed local-link and whitespace checks. These are local results; hosted CI is not claimed. The earlier 17 sandbox assertions in the loopback QA report are separate runtime evidence, not probes repeated during publication. Raw local logs remain unpublished.
