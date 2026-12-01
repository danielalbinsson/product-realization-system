# Browser intake to first working version

Date: 2026-11-25. Status: implementation authorized by the user's explicit instruction to build the previously specified complete browser flow. This document records its bounded implementation details; it does not claim a separate approval of this document or authorize a particular project setup/candidate. The existing Review desk dashboard, local runtime and human gates are reused.

## Outcome

From the browser, save a project idea, review exactly what setup will create, approve that setup, then follow the real lead → scope approval → engineer → frozen checks → independent QA → candidate acceptance workflow. Use one supported dependency-free local web-app starter. No coordinator rewrite is planned.

The existing coordinator accepts an unborn Git repository. Setup therefore needs explicit approval of a directory, `git init` and the known scaffold, but no baseline commit, remote or publication. A template is a starting point for the user's requested first feature, not evidence that that feature already works.

## Acceptance conditions

| ID | Observable condition |
| --- | --- |
| I1 | The browser saves project name, folder slug, problem, intended users and desired first feature. Saved intake/progress survives reload and server restart. The slug chooses a direct child of an operator-configured workspace, not an arbitrary browser-supplied filesystem path. |
| I2 | Setup review shows the exact destination, scaffold file manifest, starter/recipe hashes, frozen checks/network policy and role/fix limits. Edited input, template, root or limits invalidates the hash. Preparing review creates no project and launches no model. |
| I3 | Exact setup hash plus an actor explicitly authorizes the local directory, Git initialization and reviewed scaffold. Authority is recorded outside future agent-writable source. No baseline commit, remote, push, merge or deployment is performed. |
| I4 | Existing destinations, including empty directories, are refused. Traversal, absolute/dotted slugs, symlinks, root changes and conflicting reservations cannot overwrite or delete existing data. |
| I5 | A durable journal records reservation, scaffold, Git setup, protected recipe snapshot, registration and first-run creation. Retry never creates a second project/repository/run. Only provably owned, unchanged partial setup can resume; ambiguous partial state stops for inspection. |
| I6 | Project registration has durable stable identity and survives restart in operator-controlled state. Existing CLI registrations remain supported. Startup never replays setup or model execution automatically. |
| I7 | The reviewed Python standard-library web starter runs without dependency installation. Setup automatically snapshots its self-contained build/test/HTTP-smoke recipe into protected Git metadata. Snapshot identity is hash-bound, so later core updates cannot silently replace an approved recipe; no hand-written metadata helper is needed. |
| I8 | Setup invokes the real existing Coordinator.create once, with saved request and frozen checks. It stops at exact scope approval. Existing browser controls handle engineering, checks, independent QA, bounded fixes/extensions and exact candidate acceptance. Model text never selects authoritative commands. |
| I9 | Checks run through the existing sandbox with explicit loopback mode for local HTTP smoke. The smoke proves a server started and answered, then terminates/reaps it with bounded cleanup on success or failure. External product networking remains denied. |
| I10 | New endpoints preserve capability, Host/Origin, JSON validation and the single bounded worker. Raw prompts/logs, arbitrary commands and arbitrary file reads remain unavailable. |
| I11 | The wizard extends the selected Review desk design with keyboard access, clear review/progress/refusal states, preserved input, narrow layouts and reduced motion. Setup approval and feature scope approval are visibly distinct. |
| I12 | Independent unit/HTTP tests cover overwrite/symlink refusal, stale hashes, duplicate submission, faults at setup boundaries, ownership-safe retry, durable registry, recipe integrity and single-run creation. |
| I13 | A browser-driven live-model proof starts with an empty explicitly labelled pilot workspace and delivers a small local notes app. Genuine setup/scope/candidate decisions, observed checks, independent QA and limits are recorded. Fixture tests are reported separately from real roles. |

## Implementation boundaries

Add a protected intake/registry/setup service and a reviewed local-web starter. Extend existing dashboard HTTP/CLI composition and assets. Do not duplicate or weaken coordinator scope, candidate, budget or sandbox authority. Setup retries use exclusive creation and ownership/integrity checks; directory rename must not be described as a no-overwrite primitive.

Expected paths:

- `delivery/project_setup.py`, `starters/local-web/` or an equivalent narrowly scoped starter package.
- `delivery/dashboard.py`, `delivery/cli.py`, `delivery/dashboard_assets/`.
- `tools/test_project_setup.py`, expanded `tools/test_dashboard.py`, and CI registration.
- `PRODUCT.md`, the existing design/surface brief, README and setup/QA/pilot/current-status documentation.

The workspace root and protected durable state are operator configuration. Browser fields cannot grant access to unrelated destinations. No automatic adoption/deletion of ambiguous existing directories is allowed. Any unavoidable coordinator/runtime change must be identified as a prerequisite with its own evidence rather than hidden in a product-specific override.

## Verification and finite bounds

Use product lead, engineers and independent QA as in TEAM.md. Preserve all earlier uncommitted work and historical evidence. Run focused setup/HTTP/authority regressions, then the appropriate full framework suite. Verify the wizard in one batched desktop/narrow browser pass, with at most one visual correction/confirmation; allow up to two targeted implementation QA fix rounds.

The real pilot uses at most seven role calls, two fix rounds and 900-second role/check timeouts. Any extra budget still requires an exact existing extension approval. An explicit setup decision approves only that project setup and first lead invocation; it does not pre-approve the generated feature scope or final candidate.

The proof project is a clearly labelled disposable notes-app target, separate from existing actual products. Its first feature is adding/deleting local notes with preserved content after reload; exact criteria are generated by the lead and reviewed before implementation. No real user data or invented research is used.

## Deferred capabilities

Arbitrary templates/imported recipes, remote access, accounts, paid services, external product networking, automatic spending, recovery/replay, GUI process termination, persistent app hosting, deployment and Paperclip remain outside this slice. The handoff provides a runnable app, run command and actual passing checks; it does not leave an unmanaged preview server running.
