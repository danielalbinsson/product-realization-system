# Build a first local app

This is a local tester alpha for macOS. The supported first-project starter is a dependency-free Python web app. You review setup, scope and the finished candidate; acceptance does not commit or deploy it. Linux execution remains experimental and Windows is not supported by this Unix implementation.

Use the tester branch `feat/local-control-room`, as in the clone command below. See [release readiness](alpha-release-checklist.md) for the verified paths and remaining limits; this is an experimental alpha rather than a tagged stable release.

## First launch

Install Git, Python **3.11+** and the [Codex CLI](https://github.com/openai/codex). A CLI with the tested protected-execution capabilities is required; the launcher checks them. The local verification used Codex 0.172.0 on macOS, not a guarantee about every older/newer version. Codex remains required as the protected check runner. Claude Code is an optional bounded text execution harness; see the account restrictions below.

With a supported existing Codex/ChatGPT account, sign in using `codex login` and confirm `codex login status`. API alternatives are below. The factory does not install Codex, obtain credentials or sign in for you.

```sh
git clone --branch feat/local-control-room https://github.com/noshitsherlock/product-realization-system.git
cd product-realization-system
./start
```

The launcher creates this checkout's `.venv`, installs its two Python dependencies, creates `~/DeliveryProjects` if needed, runs readiness checks plus a disposable model-free sandbox probe, then opens the authenticated dashboard launch link. Keep the terminal open. The probe verifies local loopback binding and denied Git-metadata writes; it makes no model call. Initial dependency installation needs package-index access.

To use your own existing workspace or another/free port:

```sh
./start --workspace "$HOME/MyProjects" --port 0
```

An explicit workspace must already exist and must be a canonical regular directory. Quote paths containing spaces. The launcher preserves an existing environment; if it is broken, inspect/move it aside explicitly. `DELIVERY_PYTHON` can name a particular installed Python 3.11+ interpreter. `./start --help` makes no setup changes.

## Choose your AI connection

The factory uses the official CLI for model work. A profile chooses the CLI/provider and model; it does **not** create a separate factory login and never contains a credential value. Codex is an OpenAI tool. Its existing-login route is different from the separately billed OpenAI API-key route.

### Switch between existing CLI accounts

Wait for active work to finish, stop the current dashboard with Ctrl-C in the terminal running it, then start one of these from the repository root:

```sh
./start --ai codex
./start --ai claude
```

Choose one command. With no AI option, `./start` defaults to the existing Codex CLI login. If you have not signed in, run `codex login` or `claude auth login` in your own terminal first, then rerun the launcher. The factory checks your selected setup and uses that existing account; it does not open a new login automatically or ask you to paste CLI credentials into the dashboard.

The dashboard's **AI connection** shows the route in use. Changing connection requires a restart; the running worker does not change just because you edit a file. Keep the same `--workspace` and `--state-dir` options if you supplied custom ones previously. Saved projects, tasks and decisions remain in that state directory; startup does not replay them. If a dashboard was started by an agent in the background, have that agent stop its owned idle server before relaunching. Use `--port 0` only when you intentionally want a separate session.

### API keys and advanced profiles

For OpenAI API usage, make `OPENAI_API_KEY` available in your terminal through your usual credential manager, then run:

```sh
./start --ai openai-api
```

This selects separately billed API usage, not your ChatGPT subscription. Never put the key in the command's profile file or paste it into chat.

No JSON file is needed for those three named choices. Their bundled files are under `examples/execution/`, relative to the repository containing `./start`:

| Named choice | Bundled profile |
| --- | --- |
| `--ai codex` | `examples/execution/codex-login.json` |
| `--ai claude` | `examples/execution/claude-login.example.json` |
| `--ai openai-api` | `examples/execution/openai-api.json` |

The launcher prints the selected profile path without its contents. For a custom model or provider route, use `--execution-config /absolute/path/to/your-profile.json` instead of `--ai`. The two options cannot be combined. OpenRouter still requires an explicitly selected compatible model and its own key; see below.

### Supported routes and evidence

| Profile | Authentication | Current evidence |
| --- | --- | --- |
| Codex login (default) | Your existing CLI login | Real feature deliveries, conversation calls and local sandbox checks observed on the development Mac |
| OpenAI API | An explicitly named API-key environment variable | Configuration/subprocess isolation tested; a separate live account/model trial remains required |
| OpenRouter with Codex | An explicitly named OpenRouter key and model ID | Responses routing configured and fixture-tested; live account/model/tool/schema compatibility remains unverified |
| Claude Code login | Existing supported native macOS personal/work login | Whole-process confinement; consult [work-account evidence](claude-organization-qa.md) for actual account trials |
| Claude Code with OpenRouter | Explicit OpenRouter key and model ID | Anthropic-compatible routing fixtures; live account/model trial remains required |

OpenRouter is a model provider. Choose its Codex Responses route or Claude Code Anthropic-compatible route explicitly. Both retain Codex for protected checks. OpenRouter API usage is billed separately from ChatGPT/Claude subscriptions. See [Claude profile setup and limitations](browser-self-service.md#select-claude-code).

The route follows the current [OpenRouter Codex configuration guide](https://openrouter.ai/docs/cookbook/coding-agents/codex-desktop) and its Responses API. This documentation describes supported configuration, not a live test of your selected account/model.

For OpenAI API, make `OPENAI_API_KEY` available in the terminal environment using your normal credential-management method, then:

```sh
./start --execution-config examples/execution/openai-api.json
```

For OpenRouter, copy [the example](../examples/execution/openrouter.example.json) to an operator-owned file, replace `provider/model-id` with your chosen current model ID, and make `OPENROUTER_API_KEY` available in the terminal environment. Select a model/route supporting the Responses API, coding tools and strict structured output; not every available model necessarily qualifies.

```sh
./start --execution-config "$HOME/.config/delivery/openrouter.json"
```

Profile files contain provider/model and **environment-variable names only**. Never paste a key value into them. The launcher does not load `.env` files automatically. Keys must exist in the process environment; only the selected key is passed to model execution, and protected host checks receive none. `--ignore-user-config` remains in effect, so custom settings in your ordinary Codex configuration do not silently select a provider. The dashboard's **AI connection** disclosure shows the selected route. Settings are snapshotted at startup; restart with a new launch session to change them.

Readiness proves local prerequisites and credential presence/login status, not paid API access or model compatibility. First exercise a small explicit conversation before spending a complete delivery budget on an unverified provider. A failed reply is retained and never retried automatically. Do not send sensitive project data to a new provider before deciding it is appropriate.

## Build a first version

1. Choose **New project**. Try a small local note pad: “I want to save short notes and list them after reopening the app.” Add the intended user and first useful feature; avoid external APIs, accounts and dependency-heavy stacks for this trial.
2. Save the idea and choose **Review setup**. Read the folder, scaffold, frozen compile/unit/HTTP checks and finite limits.
3. Explicitly approve **Create project and plan first feature**. This creates a separate project Git repository and asks the product lead for scope; it creates no commit or remote.
4. Open the first feature, review the exact criteria and choose **Approve scope and run**. Activity shows observed engineering, checks and independent QA. A blocker stays explicit; do not approve missing prerequisites by guesswork.
5. Review the candidate, recorded checks, QA and limitations. **Record acceptance** when satisfied.
6. Open the project folder shown by the dashboard and use its generated README's launch command. The first starter preserves `app.py --port NUMBER`; the verified HTTP smoke starts and stops its own child, so acceptance does not leave a preview server running. Confirm the requested behavior in your own browser. Follow any reported limits in the handoff.

**Browser evidence:** the default launcher installs a managed browser. When supported Python starter QA needs browser observations, choose **Prepare browser check**, review the cases/effects, then **Run reviewed browser check**. Preparation consumes one approved role call; running does not call a model. Failed checks can be explicitly sent to QA, while code changes require review and fresh observations. See [the full flow](browser-self-service.md). Native/other projects retain their existing verification paths.

For later work, use **Add task** to discuss ideas or ask what could be built next, explicitly save a draft, then Plan task separately. Adopt the project's reviewed check profile when prompted.

## Troubleshooting and feedback

- **Address already in use:** an existing dashboard may still be running. Use its valid launch session or start a separate instance with `--port 0`. Never stop a running build just to free the port.
- **Launch session required:** use the link printed by that running terminal or rerun `./start` after closing the old server. A bare localhost URL does not carry its launch capability. The page now explains this instead of retaining Connecting placeholders.
- **Missing login/key/capability:** follow the doctor's specific remediation. A key being present is not evidence that the remote account/model works.
- **Blocked/interrupted run:** inspect its recorded next action. Refreshing/restarting never replays execution or resets consumed limits.
- **Different platform:** report OS, Python/Codex versions and the failed check. Passing contract tests is not a claim that the runtime sandbox is supported there.

You can run readiness without starting the server:

```sh
.venv/bin/python bin/delivery doctor --workspace "$HOME/DeliveryProjects" --port 0 --check-sandbox
```

When reporting a problem, include the project step, safe error/check text and versions. Do not share launch links, keys, `.git` operator state, private prompts or raw logs. The tester's independent-machine result and an actual complete new-project delivery must be recorded separately from fixtures and an isolated snapshot rehearsal. See [QA evidence](alpha-onboarding-qa.md).
