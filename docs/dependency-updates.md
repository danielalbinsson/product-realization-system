# Review new JavaScript dependencies

Factory-created React/TypeScript/Vite, Next.js/TypeScript and Node.js/TypeScript API tasks can request **one to four new direct packages**. Each request names the package, an exact version, runtime or development category, and why the feature needs it. A lead suggestion is not installation permission.

This first increment is additive. Existing-package upgrades, removals or category changes, Rust dependencies, arbitrary package managers, private registries, global tools and package lifecycle scripts are unsupported. Existing projects without verifiable compatible protected starter metadata receive a concrete refusal rather than a silent upgrade.

## Follow the decisions

1. **Plan the task.** The product lead may declare new packages as part of its proposal. Old proposals without dependency declarations continue through their existing flow. Saving a task or opening this section performs no network, installation or model work.
2. **Prepare dependency review.** This explicit metadata-network action contacts `https://registry.npmjs.org` using fixed operations in isolated staging. It prepares the exact pinned manifest/lock graph without changing project source, installed packages or Git staging. Inspect the package purpose, proposed/selected version, direct and transitive changes, archive origins/integrities and stated effects. A different selected exact version requires a fresh review; changing the package or purpose requires new scope.
3. **Approve scope.** Read and approve the normal exact feature scope separately. You may prepare the graph before this decision, but installation is unavailable until the matching scope is approved. A dependency-bearing run pauses before its first engineer invocation.
4. **Approve and install dependencies.** The separate review hash binds the target/run, scope, source, HEAD/index, toolchain, protected recipe/metadata, current dependencies and exact new artifacts. Enter the local reviewer attribution and approve that graph. Changed facts make the review stale. The approved operation installs only those packages project-locally, with lifecycle scripts disabled and no new floating resolution, using an isolated cache/configuration and scrubbed account/API secrets.
5. **Resume engineering.** After installed bytes and protected metadata are verified, a durable receipt records the transition. Installation does not invoke an agent. Explicit Resume continues the original run within its existing check commands, network policy and role/fix budgets. Engineering, frozen checks, independent QA and exact candidate acceptance remain required.
6. **Try and save the accepted result.** The [accepted-version handoff](accepted-handoff.md) offers the applicable managed preview and exact local Git review. Dependency approval does not accept a feature, create a commit or authorize push/deployment.

## What stays protected

The original definition, proposal, reviewed scope artifacts, approval and consumed budgets remain intact. A verified receipt maps the old/new source fingerprint to the exact dependency review and refreshed installed-byte inventory; it is not permission to adopt unrelated source changes. The original starter snapshot, older acceptance evidence and Git receipts are historical records, not rewritten approvals for the new dependency tree.

The factory stages the new manifest/lock, dependency tree and protected records before publishing them under a project operation and durable journal. Multi-path publication is not a single filesystem-atomic change. Checks, previews and commit actions refuse an incomplete transition. Manual manifest/lock edits or changed installed files are refused; they do not automatically refresh the protected hashes. Stop a managed preview before preparing or installing dependencies.

Exact package versions and integrity verification establish the reviewed bytes and provenance. They do not establish that a package is safe, vulnerability-free or suitable for every project. Package code runs later through the separately authorized application/check boundary.

## Failure and interruption

Read the saved diagnostic and transaction state. A failed stage preserves the original state when safe rollback can be verified; uncertain publication exposes an inspection/recovery action with owned backups retained. The factory will not overwrite unexpected user edits to force recovery. Refreshing or restarting never installs, rolls back, replays a model or grants fresh authority automatically.

Use **Recover dependency transaction** only after inspecting the current review. It can discard owned untouched staging or restore the verified original state; a durable completed receipt is validated rather than rolled back and reinstalled. If installation completed but the coordinator has not yet recorded it, **Verify and record installed result** validates that existing result without another download. **Resume engineering** remains separate. Do not delete transaction directories, run a manual install or reset project files as an automatic repair.

## CLI parity

From the factory checkout, inspect the same saved run and prepare its review:

```sh
.venv/bin/python bin/delivery work dependencies-status --target /path/to/project --id feature-1
.venv/bin/python bin/delivery work dependencies-prepare --target /path/to/project --id feature-1 \
  --requests-file /path/outside/project/dependency-requests.json
```

The requests file is a JSON array of objects with `name`, `version`, `kind` and `reason`. Copy names, `runtime`/`dev` kinds and reasons exactly from the saved proposal shown by status; only the literal exact version is selectable. Keep this operator input outside the product source so it does not change the reviewed candidate. Inspect the returned graph/review hash and the normal scope artifacts before proceeding.

Approve the exact feature scope if it is still pending, then the separate dependency installation, and finally resume:

```sh
.venv/bin/python bin/delivery work approve --target /path/to/project --id feature-1 \
  --scope-hash <displayed-scope-hash> --actor <local-reviewer>
.venv/bin/python bin/delivery work dependencies-install --target /path/to/project --id feature-1 \
  --review-hash <displayed-dependency-review-hash> --actor <local-reviewer>
.venv/bin/python bin/delivery work resume --target /path/to/project --id feature-1
```

Use the run's usual `--execution-config` when required for Resume; that step can invoke engineering. Installation and receipt/recovery commands do not call a model. After inspection, `dependencies-record` takes `--target`, `--id` and `--review-hash`; `dependencies-recover` also requires `--actor`. Both operate on the existing exact transaction rather than starting an ad hoc install. Each command provides its own `--help`, for example `bin/delivery work dependencies-recover --help`.

## Evidence and limits

The [scope](dependency-updates-scope.md) defines observable criteria. Implementation and final independent verification are tracked in [current status](current-status.md). The disposable chart rehearsal uses synthetic role reports plus actual package installation, protected builds and browser observations; those must be reported separately and are not another live-model product delivery, real-product mutation or colleague-machine trial. The [independent QA report](dependency-updates-qa.md) records the completed local checks, actual chart and three-profile evidence, and remaining limitations. Those results are not inferred from this guide or from earlier starter checks.
