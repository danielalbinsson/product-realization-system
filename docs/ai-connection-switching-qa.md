# AI connection switching: independent QA

Three independent launcher fixture tests passed in 1.148 seconds. The copied launcher ran from a foreign working directory against a checkout path containing spaces and a semicolon.

- `--ai codex`, `--ai claude` and `--ai openai-api` resolved their bundled profiles beside the launcher and passed the same path to doctor and dashboard. Omitting both selectors preserved the existing Codex default without adding a config argument.
- A relative custom profile resolved against the caller's directory. Its bytes remained unchanged; output showed its path and did not reveal the private test value inside it or the inherited test API-key value.
- Help explained aliases, existing login and bundled profile location. Invalid aliases, conflicting selectors and missing profiles failed before creating a virtual environment or default workspace.

All downstream setup processes were explicit fixtures. No actual provider, model, login or browser-server operation occurred; no credentials, existing products or running dashboard were changed. Evidence: `.git/operator-preflight/ai-switching-001/independent-launcher.log` and the independent private test script.
