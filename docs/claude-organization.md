# Claude work accounts

The factory's Claude adapter uses bounded source snapshots and validated host-applied edits. Organization-compatible execution confines the entire Claude process and its descendants, including administrator customizations. Your company policy retains its precedence; selecting Team or Enterprise is not itself a reason to reject the account.

## Setup

For the complete clone-to-first-app walkthrough, start with the [colleague guide](tester-quickstart.md). This page explains the work-account runtime and its limits.

The initial organization-compatible runtime targets macOS and the default native Claude login. Install Claude Code and sign in to your permitted work account with `claude auth login`. The factory does not sign in, create credentials or change organization settings for you.

Select the existing login profile; no JSON file is needed:

```sh
./start --ai claude
```

To select your existing OpenAI/Codex login for new work, stop the idle dashboard and run `./start --ai codex`. Newly created runs keep a credential-free binding to their selected harness, provider, model and credential environment-variable name. Changing the dashboard selection does not switch an existing run. The advanced Claude profile remains at `examples/execution/claude-login.example.json` if you want to inspect or customize it. [Connection guidance](tester-quickstart.md#switch-between-existing-cli-accounts) explains both routes.

Codex CLI must also be installed for the factory's protected compile/test/HTTP checks. Selecting Claude controls model execution; it does not change frozen project checks or their network permissions.

Read **AI connection** in the dashboard. It shows the account category, runtime readiness and any action needed. If setup is blocked, the disclosure opens automatically. The displayed result is a startup snapshot. Refreshing the page never probes authentication, starts a model or retries setup. Run doctor after changing your environment, then use Resume on a runtime-blocked run to perform a fresh readiness check with its pinned profile. Every role and host-check dispatch validates its selected runtime before reserving work.

```sh
.venv/bin/python bin/delivery doctor --execution-config examples/execution/claude-login.example.json --workspace /absolute/path/to/projects --port 0
```

A successful readiness check proves local authentication/runtime prerequisites, not that a model has completed a request. Live role and project evidence are recorded separately in the [real Team-account rehearsal](claude-organization-pilot.md).

## Model-free startup and saved routing

Doctor and new role dispatch run the installed Claude CLI's `--version`, required help-capability check and local authentication status inside the existing whole-process Seatbelt boundary. The factory also verifies the protected Codex check runner. These checks request no model completion; a ready result does not verify provider transport or model access.

Known Bun startup crashes, denied TLS configuration and aborted proxy connections receive specific sanitized messages. Their raw stderr remains private. The deny-by-default policy and fixed provider boundary are unchanged. A runtime incompatibility stops before a role attempt is reserved; correcting it allows a separate Resume, using the same profile and limits.

A different saved harness/provider/model/credential-variable name is refused before probing or dispatch. Profile switching for a saved run is unsupported. Older definitions without a binding retain their original bytes and digest; CLI continuation requires the intended `--execution-config` explicitly. The dashboard identifies its selected route and displays the legacy binding limitation. No previous provider is inferred from incomplete history.

## Credential and policy boundary

The host selects only the current native Claude Keychain entry for the current macOS user, validates its bounded format and expiry, and passes only its selected access token in memory through Claude's documented automation-token interface. It does not expose a refresh token, export credentials into a file, search other Keychain entries or grant Claude's descendants general Keychain access. Unsupported storage or expired credentials stop with a concrete next action.

Managed hooks inherit the selected token capability, as does the model CLI. It is not hidden from those hooks. The external runtime limits their filesystem and network authority: only necessary runtime/policy/authentication inputs, owned scratch and fixed provider destinations are available. Original project/controller files and unrelated home data remain inaccessible. Proposed project edits still pass host validation before application.

The native HOME and organization-policy sources remain in use. The factory does not create a clean native profile to avoid company controls, remove a managed policy, or retry outside confinement. This integration is a bounded adapter, not a way to administer Claude.

## Administrator requirements

A mandatory hook, plugin, policy helper, gateway or other company integration may require capabilities outside the factory boundary. Such a failure must be reviewed with your administrator. Do not remove company policies to make a run pass. The adapter does not automatically grant arbitrary file paths, hosts or unsandboxed execution.

Unknown authentication, unavailable confinement and policy incompatibility are different setup failures. Their public diagnostics contain the action needed rather than raw account or policy data. Private attempt logs remain local; they are not published with the repository.

The native credential layout is an adapter compatibility boundary, not a public Claude API. A changed native format must fail closed rather than select a different credential. Other operating systems, custom credential directories, arbitrary OAuth tokens and enterprise integrations need their own verified compatibility paths; the current evidence and practical limits are in [independent QA](claude-organization-qa.md).

## Startup failures before scope

A failed model-free readiness check reserves no role attempt. Its blocked state can be resumed after setup is corrected. A model CLI that already started and then failed keeps its attempt record and consumed slot; an ambiguous failure is not automatically refunded. After inspecting the saved process/source and correcting setup, `work recover --reason ... --confirm-stopped` can prepare an unchanged-source pre-scope retry only when completion evidence proves the recorded process is gone. Recovery makes no model call. Resume separately, within the original cumulative limit; a generated proposal still needs exact scope approval. This is not a way to retry completed engineering/QA or bypass exhausted budgets.
