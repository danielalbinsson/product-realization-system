# Build a first local app

This is a local tester alpha for macOS. The supported first-project starter is a dependency-free Python web app. You review setup, scope and the finished candidate; acceptance does not commit or deploy it. Linux execution remains experimental and Windows is not supported by this Unix implementation.

Use the tester branch `feat/local-control-room`, as in the clone command below. See [release readiness](alpha-release-checklist.md) for the verified paths and remaining limits; this is an experimental alpha rather than a tagged stable release.

## First launch

Install Git, Python **3.11+** and the [Codex CLI](https://github.com/openai/codex). A CLI with the tested protected-execution capabilities is required; the launcher checks them. The local verification used Codex 0.172.0 on macOS, not a guarantee about every older/newer version. Codex remains the coding harness and protected check runner even if you select OpenRouter for the model.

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

| Profile | Authentication | Current evidence |
| --- | --- | --- |
| Codex login (default) | Your existing CLI login | Real feature deliveries, conversation calls and local sandbox checks observed on the development Mac |
| OpenAI API | An explicitly named API-key environment variable | Configuration/subprocess isolation tested; a separate live account/model trial remains required |
| OpenRouter | An explicitly named OpenRouter key and model ID | Responses routing configured and fixture-tested; live account/model/tool/schema compatibility remains unverified |

OpenRouter is a model provider, not a replacement for the coding harness. Another harness needs its own tested adapter. Knowing the colleague's harness will determine that next adapter; the current OpenRouter option still requires Codex CLI. OpenRouter API usage is billed separately from ChatGPT/Claude subscriptions.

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

**Current browser-evidence boundary:** the standard starter freezes compile, unit and HTTP-smoke checks. If QA requires browser interaction evidence, the generic host-verification mechanism can bind a reviewed recipe to that candidate, but it does not yet author/install a browser recipe and toolkit automatically for a new project. The Alpha Notes rehearsal uses an operator-prepared helper and existing independent QA browser tooling. A colleague may need that setup before completing a strict browser-feature review; see [first-app QA](alpha-first-app-qa.md). This remains a gap before claiming unassisted first-project delivery from every fresh clone.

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
