# Improve the framework through real delivery

Real product work should improve both the product and this reusable delivery system. Use observed failures and repeated manual steps as input; do not invent gaps or claim automation because a checklist was added.

## At each completed delivery slice

1. Capture the observation in the product’s evidence or handoff: what happened, the actual command/behavior, and why it matters.
2. Decide whether it is product-specific or reusable. Keep domain, repository identity and platform-specific settings in the target product/configuration. A reusable fix belongs in the core rather than a permanent project override.
3. Apply a small relevant shared improvement when authorized by the task. Record the changed asset and validate it. For code, add an appropriate regression and have independent QA check the framework behavior. Documentation changes should describe the actual current behavior.
4. For larger missing automation, record a follow-up with an evidence link, an observable acceptance condition and the manual boundary that remains. Track it in the product handoff until it becomes a scoped framework change.
5. Report shared contributions alongside the product outcome, including checks and limitations. If no reusable change was warranted, say why; do not manufacture one to fill the report.

## Distinguish progress from completion

Use explicit statuses: **observed**, **implemented**, **verified**, or **deferred**. A recorded lesson is observed; edited guidance is implemented documentation. Only executed checks establish verified executable behavior. A framework fix is not verified merely because product tests passed. A successful lifecycle demonstration does not establish real-product automation or release readiness.

## Lessons to carry into verification

- Verify the packaged artifact people will actually open, not only its source or an intermediate executable. A successful build and an on-disk metadata/signature check do not establish native launch. Preserve the actual artifact identity and observed launch result.
- Renames affect package, executable, bundle/launcher, identifiers, examples, tests and on-disk paths. Verify the complete set while preserving the original names and hashes in historical evidence.
- Native visual checks should cover supported sizes/themes in a bounded batch. Keep framework-level interaction tests distinct from OS input/accessibility automation.
- Process fixtures need explicit child ownership, checked termination/wait outcomes, and bounded cleanup on failure or partial startup. Test context may include legitimate related processes; verify observed relationships rather than incidental array sizes.
- Manual handoffs and repeated harness setup are automation candidates. Record what remains manual and the condition that would prove it automated; do not label hand-driven delivery as an automated run.

Use the existing core/config seam, evidence and human-decision policies. This feedback loop adds no authority to publish, purchase, merge, deploy, start external orchestration, or fabricate approvals.


Observed during the first exact-port pilot: protected checks could run Rust terminal tests but could not bind a loopback TCP fixture. See [local socket verification gap](loopback-check-gap.md). That prerequisite was resolved by the implemented and independently verified opt-in loopback policy; see [QA evidence](loopback-check-qa.md). The original failed probes remain recorded separately.


## Project backlog and reusable planning

Observed: NoShitSherlock's single accepted exact-port feature left four coordinator attempts in the dashboard, including older blocked and unapproved attempts. Raw run statuses could therefore suggest work remained on an already accepted feature. Adding subsequent work also required a hand-written CLI invocation and repeated check configuration.

The reusable response is a durable task layer above immutable coordinator attempts: explicit priority and next actions, canonical acceptance evidence, reviewed reusable check profiles, and an explicit Plan task action. Task saves never invoke agents. A frozen task revision/profile starts the same coordinator and keeps its scope and acceptance gates. Grouping history must not rewrite failed attempts, conceal unlinked runs or inherit future execution authority from a previous single-run approval.

The [backlog scope](project-backlog-scope.md) defines the executable acceptance conditions; [QA evidence](project-backlog-qa.md) records verification and remaining limits. This improves recurring project intake and decision navigation; it does not establish autonomous prioritization, another live-model feature delivery or release automation.


Task-save follow-up: a real user saved a task, then planning refused it as unsaved. Reproduction identified a mismatch for surrounding whitespace and trailing line breaks. The API stored canonical trimmed strings while browser draft memory retained the original submission. Save acknowledgement now reconciles each unchanged field with the server's saved value, preserving text edited while the request was in flight. Delayed responses also check the original selected task and editor before rendering. Verification and limits are recorded in [task-save QA](task-save-qa.md). This is a reusable form-state correction; no product source or execution authority changes.


Run-activity follow-up: the operator could start planning from the backlog but could not see what the coordinator was doing without a terminal. The dashboard now opens the requested run with bounded observed role/command/check activity and saved coordinator transitions. Reads never create an executor or replay work; a local active future is required for a live-worker claim. Stage completion uses recorded checkpoints since the last correction round, rather than inferring success from a phase name. Backend and browser tests exercise partial writes, safe file reads, human gates, navigation, focused inputs and output scroll preservation. [Scope](run-activity-scope.md) and [QA](run-activity-qa.md). This adds reusable observability without changing scope, recovery, budgets or acceptance authority.


Readable-project follow-up: the operator reported difficulty understanding what had finished and what was currently happening despite the activity pane. The reusable response is a project-first overview with task titles, factual state/action/consequence summaries and a three-part task workspace. A pure read-only projection separates current-cycle candidate-bound check evidence, QA-reported results, human acceptance and engineer-reported paths. Original attempts remain accessible under History. This addresses cross-project navigation and evidence readability without changing execution, check recipes or human-decision authority. [Scope](readable-board-scope.md), [usage](readable-board.md) and [QA](readable-board-qa.md).


Verification-prerequisite follow-up: a real GUI-port run passed its three frozen checks but independent QA blocked on native owner/CLI comparison and actual manual/Live refresh. The dashboard asked the user to invent a prerequisite-resolution statement, with no action to collect evidence. The reusable fix is an operator-registered host-verification recipe, protected candidate/blocker/helper/artifact-bound receipt, guided progress/control, and explicit verified continuation to the existing QA budget. The native adapter supplies the concrete check without modifying product sources or pretending egui fixtures are native proof. Guided operation works with screenshot permission even when synthetic Accessibility input is unavailable. [Scope](host-verification-scope.md), [usage](host-verification.md), and [QA](host-verification-qa.md).


Next-action follow-up (2026-11-30): the operator completed native verification, independent QA and acceptance, yet still needed chat to explain what came next. The reusable improvement is persistent task guidance naming the recorded outcome, current state, next actor and action consequence, plus project recommendations grounded in pending attention and existing task priorities. Accepted locally leads back to the project queue; commit and release remain explicitly untracked rather than inferred. Navigation goes to existing exact controls and starts nothing. Saved edits point back to saving before planning. Independent fixture/HTTP and browser verification, including read-only inspection of the real accepted NoShitSherlock task, are recorded in [QA](next-action-qa.md); [scope](next-action-scope.md) and [usage](readable-board.md) describe the boundary. Commit/release evidence integration remains a separate possible slice.


Task-discovery follow-up (2026-11-30): even with a clear next action, the operator may not know what useful work to add. The reusable response is a durable project conversation that can shape an idea or explore options using curated saved records and the operator's draft. Suggestions identify evidence and assumptions; explicit application, editing, task saving, planning and scope approval remain distinct. One read-only product-lead call is reserved per message under a separate conversation budget; reads never start models and interrupted turns never replay. Task conversion uses deterministic provenance to recover a lost response or an interrupted write without duplicates. [Scope](task-discussion-scope.md), [usage](task-discussions.md) and [independent QA](task-discussion-qa.md) distinguish fixture verification from an actual two-turn CLI smoke on a disposable target. The real smoke used NoShitSherlock's read-only recorded context, produced suggestions then a draft, made no tool calls and created no product task. Global chat, automatic business prioritization and source-audited recommendations remain outside this slice.


Tester-alpha follow-up (2026-12-01): a colleague cannot reproduce a private development checkout's environment, credentials, operator metadata or browser session. The reusable additions are a single launcher, model-free readiness/protected-sandbox proof, immutable explicitly selected AI profiles, correct automatic launch links and actionable absent/stale-session UI. OpenRouter model routing is separate from the Codex harness/check runner and remains live-unverified. Independent clean-source verification exposed an adapter-boundary leak and test shebang assumptions about paths with spaces; both were fixed without weakening architectural checks. [Onboarding QA](alpha-onboarding-qa.md).

The actual first-app rehearsal surfaced two further facts. Frozen compile/unit/HTTP success does not prove browser behavior, and the generic verifier still needs a reviewed per-project browser helper/toolkit; making that self-service is an outstanding automation slice. Also, a helper that included `journal.json` made its passing evidence receipt invalidate itself when the host finalized the journal. Immutable machine observations were preserved and re-recorded through a hash-verifying recipe, retaining the original failed receipt. The shared host verifier now rejects top-level journal/receipt artifacts before granting a passing receipt, with targeted regression and independent review. [First-app QA](alpha-first-app-qa.md). No fixture, repaired receipt or local sandbox result is substituted for live-provider, independent-machine or release proof.


Self-service verification follow-up (2026-12-01): the Alpha Notes rehearsal showed that a fresh clone could reach QA but still need an operator-written browser helper and a personal browser cache. The reusable response is a managed browser toolkit plus strict declarative plans, explicit review and a fixed protected runner over disposable candidate copies. Plan generation consumes the existing coordinator role budget; failures may reach bounded QA/fix, but cannot become acceptance evidence. Code changes require explicit rebind and new observations. [Scope](browser-self-service-scope.md), [usage](browser-self-service.md) and [independent QA](browser-self-service-qa.md) record the current evidence and limits.

The colleague uses Claude Code. A separate bounded text adapter proposes validated transactional edits with tools/MCP disabled, while Codex continues to enforce protected checks. Managed policies can override CLI-local restrictions, so detected policies and native Team/Enterprise/unknown accounts are refused rather than advertised as isolated. Personal Pro/Max and explicit OpenRouter profiles require their own live account/model trials. Alpha Notes remains registered locally with its user data and pending acceptance; it is not distributed with core source.


Work-subscription follow-up (2026-12-01): a colleague's Claude Team/Enterprise license exposed that session-local settings cannot disable administrator hooks. A blanket license refusal was therefore replaced with an external whole-process macOS boundary, selected in-memory native authentication and preserved organization policy. Kernel-backed ownership handles detached descendants; fixed provider transport, unknown home/Keychain denial and unrelated-peer preservation are independently exercised. Shared diagnostics distinguish authentication, confinement and administrator incompatibility without starting models on reads. [Scope](claude-organization-scope.md), [usage](claude-organization.md), [QA](claude-organization-qa.md).

The [actual counter rehearsal](claude-organization-pilot.md) keeps real user setup/scope decisions and the original finite budget. Its recorded failures yielded precise native temp isolation, explicit completed pre-scope bootstrap recovery without resetting attempts, and fixed document-body assertions plus 320px geometry/focus evidence in the shared browser runner. Model output, frozen host results, observed browser measurements and human acceptance remain distinct. No original product or Alpha Notes data is used as writable rehearsal state.
