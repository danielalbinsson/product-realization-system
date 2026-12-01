# Start a project from the browser

This flow extends the local control room from steering saved work to creating a supported project and delivering its first feature. It uses the existing coordinator and exact human decisions. Supported starters are Python local web, Rust CLI, React/TypeScript/Vite, Next.js/TypeScript and Node.js/TypeScript API. The wizard recommends one from the saved idea, explains its rules-based suggestion, and lets the user override it. See [setup choices and prerequisites](project-profiles.md).

## Operator configuration

Choose an existing canonical workspace directory where new project folders may be created:

```sh
.venv/bin/python bin/delivery dashboard \
  --workspace '/path/to/projects' \
  --project 'Existing project=/path/to/existing/repository' \
  --port 8765
```

The existing-project flag is optional. Newly created projects register themselves and remain registered after restart. By default, durable intake/registry state is stored in the core repository's Git metadata, outside product source. `--state-dir` selects another operator-controlled location; keep it outside agent-writable projects. A state directory is bound to its workspace identity; use separate operator state for a different workspace rather than silently retargeting saved plans. Without a configured workspace, existing project controls remain available and new setup is disabled.

Open the per-launch link printed in the terminal. Its capability remains local and is removed from the visible address, just as in the existing dashboard.

## Browser flow

1. Choose **New project**. Describe the name, folder slug, problem, intended users and first useful feature. Select **Recommend from my idea** or choose a setup explicitly. Save the idea to preserve it across reloads/restarts. Choose **Check requirements**, follow official manual installation guidance for missing tools, and **Check again**. These checks are explicit, read-only and model-free; polling and saving never probe tools.
2. Choose **Review setup**. Inspect the exact destination, scaffold manifest, starter/recipe identity, frozen checks, network policy and finite execution limits. This review creates no project or model invocation.
3. Enter your actor label and explicitly confirm Git/scaffold creation and any displayed project dependency installation. Missing/incompatible tools prevent creation; setup rechecks tool facts and refuses stale approval. **Create project and plan first feature** approves the displayed setup hash. Setup creates the local directory and Git repository, installs the reviewed starter and protected check recipe, registers the project and runs the product lead. It does not commit or add a remote.
4. Choose **Open first feature**. Read the generated scope and acceptance criteria. Approving this exact scope starts engineering and the normal frozen checks/independent QA loop. Setup approval does not substitute for feature approval.
5. Review the final candidate and QA evidence. Candidate acceptance records that exact result; it does not publish or deploy it.

The handoff supplies a runnable project and observed checks. Persistent application hosting is separate; setup does not leave an unmanaged preview server running.

## Saved work and retries

Saved ideas, setup decisions, progress and project identities survive restart. Refreshing the dashboard never replays setup or starts a model automatically. New first-feature runs use a fixed identity so a retry cannot silently make a second run.

If setup stops, inspect the recorded step and error. An offered retry continues only the original approved plan in a provably owned, unchanged partial directory. Existing destinations—including empty directories—are refused. Changed files, symlinks, replaced roots or ambiguous partial state require inspection; the factory does not delete/adopt them or silently overwrite data. Choose a different folder for a genuinely new project.

If the first coordinator run already exists, open that saved work. An interrupted model invocation uses the existing inspection/recovery rules; repeating setup is not a way to reset its attempts or budget.

## Frozen checks

Each starter supplies known build, unit-test and CLI or local HTTP-smoke checks. Rust starts without third-party crates and checks offline. JavaScript dependencies are installed project-locally from the reviewed pinned lockfile, with lifecycle scripts disabled. Frozen checks call reviewed tools directly, verify dependency bytes, and reject changed dependency authority rather than executing mutable npm scripts. Setup automatically copies the reviewed self-contained recipe into protected project Git metadata and binds its identity. A later core update does not silently replace that snapshot. Browser input and model output cannot supply arbitrary commands.

Checks use the existing sandbox with explicit loopback access for the HTTP probe while external product traffic remains denied. The smoke check observes a newly started child server and checks bounded termination/reaping and port closure. Mutable application data belongs in ignored runtime storage; test execution must not change accepted source.

The exact implementation boundaries and proof conditions are in [project-intake-scope.md](project-intake-scope.md). Verification and live-pilot evidence must distinguish fixture roles from real model delivery; an installed starter alone is not a completed feature.

Current verification and the live-pilot gate are recorded in [project-intake-qa.md](project-intake-qa.md). Fixture success is not labelled as completed live-model delivery.
