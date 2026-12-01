# Self-service browser verification and Claude Code support

Requested and authorized on 2026-12-01: publish the existing alpha first, close the first-app browser-verification gap, add Claude Code support for a colleague, then commit and push the verified changes. Existing branch publication is recorded in the alpha release checklist. Merge, tag and deployment are separate actions.

## Observable acceptance conditions

1. A fresh supported macOS checkout can install a managed browser with `./start`; no personal Node/Chromium cache is required. Explicit `--no-browser` remains available for CLI/API-only use. Readiness reports missing tools without claiming live model compatibility.
2. A supported Python starter blocked on QA browser evidence offers an explicit **Prepare browser check** action. It consumes one product-lead call in the same approved coordinator budget. Polling, review, execution and rebind never silently call a model.
3. The dashboard displays declarative cases, effects and candidate identity before explicit review/run. Plans cannot contain executable JavaScript, arbitrary commands or external navigation. Stale candidates require explicit review and new observations.
4. A trusted runner checks only a disposable app copy in protected local sandboxes. Original source, runtime data, credentials and controller metadata remain inaccessible; owned children are stopped. Actual browser observations and immutable artifacts produce normal candidate-bound host evidence.
5. Failed assertions can be explicitly sent to QA/fix within the approved budget. Neither a failed result nor a QA acceptance response can bypass the requirement for current passing verification before handoff. Infrastructure and integrity errors never count as passes.
6. Explicit Claude Code login/OpenRouter profiles retain the same coordinator schemas and independent protected Codex checks. Model tools/MCP/hooks and session persistence are disabled, source snapshots are bounded, all edits are validated before transactional application, and API keys are withheld from check processes. Unsupported managed runtimes fail closed.
7. Usage, practical limits and independent QA distinguish fixture tests, real local sandbox/browser observations, and live account trials. No product acceptance is invented.

Original products, Alpha Notes user data and its pending acceptance remain outside implementation/test mutation scope. Independent QA uses disposable targets. Native and unsupported project verification retain their existing paths. This slice does not promise arbitrary project languages, enterprise-managed Claude environments, remote hosting or unattended delivery.
