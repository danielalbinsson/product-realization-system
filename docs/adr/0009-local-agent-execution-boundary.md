# ADR-0009 — Local agent execution is a separate boundary

- **Status:** accepted for the user-authorized local coordinator slice; first real CLI pilot accepted locally; live Vklass pilot pending
- **Date:** 2026-11-18
- **Related:** ADR-0001, ADR-0002, ADR-0003, ADR-0005, ADR-0007, ADR-0008

## Context

The existing `delivery run` demonstrates lifecycle mechanics using sample artifacts and fake external dependencies. It does not execute a product lead, implement the requested product change and independently test it. The user authorized a local three-role coordinator with durable human scope/acceptance stops and a real Vklass calendar feature as its first pilot.

Model-process execution differs from work-item/human-decision storage through `OrchestrationPort` and CI lookup through `ForgePort`. The coordinator also needs observed project checks whose commands cannot be chosen by the model. Putting writable authority beside project source would let engineering or a changed test rewrite its own scope approval.

## Decision

Implement the local `delivery work` entry point separately from the canned lifecycle demonstration. Reuse role prompts/templates and the existing locally authenticated Codex CLI; no new API keys, Paperclip, scheduler or hosted agent platform are introduced.

Use a separate `ExecutionPort` with two related runtime operations:

- `execute(request)`: one bounded role context returning process observations and a schema-validated JSON report.
- `check_command(argv, target, started_marker, *, network_mode="none")`: construct a no-model sandbox wrapper around a frozen operator-approved project-check command.

Provider CLI syntax and adapter imports stay at the composition boundary. This is not a fifth `OrchestrationPort` operation and does not change `ForgePort`.

The coordinator runs lead → human scope approval → engineer → host-observed project checks → independent QA → bounded fixes → human acceptance. Lead `ready` means proposal-ready, with future access requirements recorded separately as `execution_prerequisites`. It does not assert that implementation can already access the source. Scope approval and future private-source access are not planning blockers when the lead can write a concrete proposal.

Engineer and QA are separate executions; QA has read-only target access and reports each exact approved acceptance condition. The process/context separation is useful independence, not a separate authenticated identity.

## Control and check integrity

Resolve the target's Git metadata directory through Git and store authoritative state at `<git-dir>/delivery-work/<id>` (normally `.git/delivery-work/<id>`). The host coordinator owns those writes; the Codex project sandbox keeps Git metadata read-only to roles/checks. An engineer-writable `.delivery/automation/` location is not suitable for approval/control authority. Reject symlinked control paths and validate saved run/target/definition identity. A target lock prevents concurrent mutating coordinator calls.

Freeze operator-provided check argv, request, network mode and limits at start. Never take authoritative check commands from an agent report. Execute checks through the no-model local sandbox and an allowlisted environment, not inherited API/GitHub credentials. Default checks have no network; the explicit loopback policy is described in the addendum below and is bound to the same definition/approval. A guest-created started marker distinguishes sandbox bootstrap failure from a test that genuinely began. Observe exits and output paths on the host; block missing executables, bootstrap errors, timeouts or check-induced source drift rather than manufacturing a normal test verdict.

Bind scope approval to the proposal and frozen definition, and QA/acceptance to the candidate fingerprint including relevant uncommitted content. Clean saved waits resume without repeating completed phases. Interrupted uncertain execution is not replayed automatically: explicit `recover` requires a reason and confirmation that old processes were inspected/stopped, refuses a known live recorded process, preserves limits and clears scope approval for a new review.

## Stops and evidence

The implemented human stops are `awaiting_scope` and `awaiting_acceptance`. `approve` records exact-scope authorization; `accept` records sponsor disposition and yields `accepted`. Neither command performs a push, merge, deployment, publication or source credential grant. Defaults are two fix rounds, seven role invocations and finite 900-second process timeouts; exhausted bounds produce a durable blocked reason, not another automatic round.

A process exit is observed execution evidence; its JSON is an agent report. Frozen host checks and independent QA add evidence but cannot establish untested live CI, device behavior or source correctness. Missing prerequisites remain blocked. Actor attribution records the local mechanism/user-supplied name, not authenticated human identity. Raw process logs remain private in metadata, outside source, and are not published automatically.

Offline fixtures do not establish Vklass guardian entitlement, actual feed content, full homework or school-message coverage. The first calendar lead attempt exposed a protocol error by blocking on future execution prerequisites; that attempt remains recorded. The corrected calendar proposal remains at its scope gate. Separately, the exact-port CLI feature reached human acceptance on 2026-11-24; its accepted result does not prove Vklass connectivity or the family MVP. See the [real-feature pilot report](../exact-port-pilot.md).

See [automation-coordinator.md](../automation-coordinator.md) for the CLI commands, JSON contracts, operational stops and acceptance plan.

## Alternatives and consequences

Manual coordination remains a fallback but does not satisfy the reusable durable workflow the user requested. Extending the orchestration port would mix capabilities. Updating all seven stage runners before one real pilot would broaden the change unnecessarily. A hosted scheduler would recreate identity, billing and operational surfaces the user is leaving. These alternatives are deferred or rejected for this slice.

The runtime depends on a working local Codex CLI and existing authentication. Role/check limits bound automated activity, not dollars; calls may consume the user's existing service allowance. Sandboxing protects metadata from the guest but not an unsandboxed same-account process or the operator. JSON validation cannot turn a model's claim into truth, and raw logs still require careful local handling. Live network/private-source checks are intentionally not smuggled through the sanitized project-check environment. Where required evidence is unavailable, the honest result is a blocked handoff and an explicit next action.


## Addendum: explicit loopback project checks (2026-11-24)

Real socket-verification preparation exposed that the default no-network sandbox rejects even loopback binds. Add an operator-selected `--check-network none|loopback` (default none), frozen with check argv in the work definition and exact scope approval. Old definitions without the option retain none and their original review-artifact rendering.

Only host project checks receive the loopback capability. The adapter uses the managed network proxy, local binding permission and an empty remote allowlist. An unsupported proxy/sandbox fails closed without unsandboxed or general-network fallback. Preserve metadata read restrictions, sanitized environment, start markers and candidate binding. Role execution policies remain unchanged. This is a bounded prerequisite for actual local test fixtures, not authorization for external source access.

## Addendum: diagnostic feedback and limit-only continuation (2026-11-25)

The exact-port pilot exposed a gap between host-observed integration failures and roles that cannot read protected logs. The next relevant role receives bounded, integrity-checked excerpts with check/candidate provenance. This does not permit the role to execute new host commands or access protected control records. Treat output as untrusted data. Interactive in-role host-check requests remain deferred.

Preserve the original definition and scope approval when extra capacity is explicitly approved. A limit-blocked run can generate a candidate/checkpoint-bound extension artifact, and an exact hash plus human actor records its approval. The extension chain determines effective cumulative limits within the existing ceilings; it does not reset counters or change scope, checks, network or timeout. Preparation and approval perform no execution; the operator resumes separately.

Persist the pending action at the limit stop so continuation neither skips a required fix nor consumes it twice. Refuse stale/replayed approvals, edited artifacts, ambiguous legacy stops and attempts to bypass other kinds of blocker. This is narrower than arbitrary scope amendments and retains the existing interruption recovery and candidate acceptance rules. Verification is recorded in [continuation QA](../work-continuation-qa.md).


## Addendum: organization-compatible Claude runtime (2026-12-01)

Managed Claude policy can override session-local hook settings. Subscription filtering and tool disabling therefore cannot establish a process boundary for Team/Enterprise accounts. On the first supported macOS path, run the entire model CLI and its descendants under one default-deny Seatbelt policy with a fixed-destination CONNECT proxy. Preserve the native organization policy sources and reject incompatible required capabilities; never fall back to unrestricted execution. Protected product checks remain on the existing Codex boundary.

The host reads only the selected native credential entry for the current OS account, validates its bounded format/scopes/expiry, and injects only its current access token in memory through the documented automation interface. No credential export, refresh-token use or general Keychain capability is granted to the guest. Managed hooks inherit that selected token capability; they are confined, not assumed absent. Original source/controller/Git state and unrelated home data remain inaccessible, with proposed edits validated/applied by the host. Native credential format compatibility is explicit and must fail closed on unsupported storage.

Detached descendants require kernel-backed ownership beyond a POSIX process group. The runtime tags its immutable inherited sandbox with random allow/deny lookup probes, checks OS capability/immutability, and identifies only matching same-user processes with stable identity before freezing, killing and rechecking them. Unsupported introspection or incomplete cleanup fails verification. Actual macOS child/grandchild, detached normal/timeout and unrelated-peer preservation observations must support that claim; a fixture or hosted Linux test cannot establish it.

Doctor and dashboard use the same sanitized, model-free startup diagnostics. Dashboard reads never probe or replay; actual roles revalidate their runtime. Setup readiness is distinct from live model compatibility and exact human scope/candidate decisions. See [scope](../claude-organization-scope.md), [usage](../claude-organization.md) and [independent QA](../claude-organization-qa.md).
