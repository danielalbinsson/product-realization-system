# Browser checks and Claude Code

The default `./start` installs Playwright and its own Chromium under the checkout's virtual environment. This is separate from personal browser or Node caches. Installation needs network access and browser download space. Use `./start --no-browser` for CLI/API-only work; that mode cannot run browser verification. Run `bin/delivery doctor --check-browser` with the checkout environment to check a real browser launch.

## Complete a browser-feature review

For supported Python (`app.py --port NUMBER`), React/Vite and Next.js starters, a task blocked on missing browser observations offers **Prepare browser check**. This explicitly requests one product-lead call from the task's approved role budget. If that budget is exhausted, review the coordinator's extension request before preparing again.

Read the proposed cases and effects, enter your name, then choose **Run reviewed browser check**. The trusted runner exercises an isolated copy using declarative browser actions, records observations/screenshots and cleans up its own children. It does not use or change your real app's saved data. Preparation and verification are visible background jobs; opening or refreshing a page never starts them.

React/Vite and Next.js checks use the frozen starter serving interface, verify and copy the approved installed dependencies, then build each isolated candidate copy without installing or fetching packages. Missing or changed dependencies must be repaired through the reviewed setup; browser verification cannot authorize a new installation. Rust CLI and Node API starters use CLI/HTTP checks rather than browser plans. See [project profiles](project-profiles.md).

A successful current receipt allows the normal QA continuation. On a genuine assertion failure, **Send failed check to QA** submits that exact failure for a bounded fix review. A failed result cannot authorize candidate acceptance. After code changes, **Review for this candidate** explicitly rebinds the plan, and a fresh run must produce new passing evidence. **Prepare another plan** makes another explicit model call if the plan needs to change. Native/other project types keep their existing host-verification paths.

## Select Claude Code

For the existing native CLI login, use `./start --ai claude`; switch to an existing Codex login with `./start --ai codex` after stopping the idle dashboard. Common choices need no JSON file. The examples below are for custom model/provider profiles; the [colleague guide](tester-quickstart.md) walks through initial installation and sign-in.

Codex CLI is still required for protected compile/test/HTTP checks. Claude Code can provide the model work for small text repositories. It receives a bounded source snapshot and returns structured reports plus proposed edits; built-in tools and MCP are disabled. The host validates every edit and applies them transactionally. This mode does not support arbitrary binary assets, large repositories or tool-driven shell work.

Copy the [login example](../examples/execution/claude-login.example.json) or [OpenRouter example](../examples/execution/claude-openrouter.example.json) to an operator-owned file. A schema-version 1 execution config selects one profile:

```json
{"schema_version": 1, "provider": "claude-login", "model": "sonnet"}
```

```json
{"schema_version": 1, "provider": "claude-openrouter", "model": "provider/model-id", "api_key_env": "OPENROUTER_API_KEY"}
```

The model identifiers above are examples; choose an available model supporting structured output for your account. Pass the operator-owned file with `./start --execution-config /absolute/path/to/execution.json`. Keep credential values in your terminal environment, never in the JSON file or repository. The Claude OpenRouter route uses the Anthropic-compatible endpoint; the existing `openrouter` profile uses the Codex Responses route.

The native macOS runtime now supports work accounts through whole-process confinement; subscription category alone is no longer a rejection. It preserves company policy and limits the CLI and managed hooks together. Unsupported authentication, unavailable confinement and incompatible mandatory company integrations remain explicit stops. See [Claude work accounts](claude-organization.md) and its independent QA for the credential, platform and administrator boundaries. Missing keys or a successful readiness check do not prove model compatibility; live account observations remain separate from fixture tests.

## Alpha Notes

Alpha Notes is the real first-app onboarding rehearsal. It is registered in the normal dashboard as **Alpha Notes**, with its first-feature candidate awaiting your acceptance. Refresh Projects to see it; open the first feature and its next-step review to record acceptance. Its test location and existing notes are preserved. Registration is local dashboard state and is not included in the public source checkout.
