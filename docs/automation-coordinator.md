# Local agent coordinator: first slice

Status: implemented contract, 2026-11-18; live pilot verification is still in progress. This document does not claim a completed pilot, working Vklass integration or sponsor acceptance. Architecture: [ADR-0009](adr/0009-local-agent-execution-boundary.md).

## Purpose and boundaries

`delivery work` takes a user request and an existing, separate target Git repository through a real product lead, human scope approval, engineer, operator-defined project checks, independent QA, bounded fixes and human acceptance. It runs the existing local Codex CLI with the user's existing CLI authentication; no new API key or paid API service is required. Invocations may consume the user's existing Codex allowance. Process limits are not a dollar-denominated spending guarantee.

The coordinator belongs to the framework; product documents and code belong to the target. `delivery run` remains the separate sample-producing demonstration and must not run over actual product documents. No Paperclip, cloud scheduler, automatic push, merge, deployment or publication is included.

## Protected control state

The default run directory is `<git-dir>/delivery-work/<id>`, where the target's Git directory is resolved by Git using its absolute metadata path. For an ordinary checkout this is `.git/delivery-work/<id>`; do not assume `.git` is always a directory. The coordinator validates saved target/run identity and definition integrity and rejects symlinked control paths.

Do not put authoritative state, scope approvals, checks or acceptance records in an engineer-writable `.delivery/automation/` directory. Codex project-write sandboxing keeps Git metadata read-only to the guest roles/checks; the host coordinator writes their results outside the guest. This separation protects approval metadata from project changes, including modified tests. It is not protection against the human operator or another unsandboxed process with the same account.

Control files include the atomic `state.json`, event history, frozen definition, lead proposal, scope approval, process/check records and handoff. Raw outputs are private local operational material, not product source: do not copy them into Git, publish them or expose credentials in them.

## Roles and JSON handoffs

The execution boundary is distinct from orchestration and forge access. `ExecutionPort.execute(request)` launches one bounded role invocation and returns process observations plus its structured report. `ExecutionPort.check_command(argv, target, started_marker)` builds a no-model local sandbox wrapper for an operator-approved check. Core coordination does not depend on provider CLI syntax.

The coordinator supplies actual request/target context, existing role prompts/templates, frozen scope and relevant prior reports. Reports are schema-validated objects with no extra fields:

| Role | Report content |
|---|---|
| Product lead | `status` (`ready`/`blocked`), `summary`, `brief`, `scope`, `implementation_plan`, `acceptance_criteria`, `execution_prerequisites`, `blockers` |
| Engineer | `status` (`implemented`/`blocked`), `summary`, `changed_files`, `blockers` |
| Independent QA | `verdict` (`accept`/`changes_requested`/`blocked`), `summary`, `findings` with severity/description/path, per-criterion `acceptance` with criterion/verdict/evidence, `blockers` |

Lead `ready` means **proposal ready for human review**, not implementation or integration complete. Future credentials or scope approval belong in `execution_prerequisites`; they are not planning blockers if a concrete scope can still be proposed. Lead `blocked`/`blockers` are for an inability to produce that proposal at all.

The engineer writes only the approved change and preserves unrelated work. QA is a separate invocation with a fresh role context and read-only target access. Both use the same user's credential; separate invocations provide process/context independence, not separate authenticated identities.

QA must evaluate each exact approved acceptance-criterion string once. Missing, duplicate or unknown criteria cannot yield acceptance. Each required criterion needs `pass` and concrete evidence; `blocked` is not `fail`, and neither is a pass. An overall positive summary cannot hide a blocker or unresolved finding.

## Lifecycle and human gates

1. `start` freezes the request, target, operator checks and limits and runs the real product lead.
2. `awaiting_scope` saves the proposal and exposes its scope hash. Stop. No engineer starts until `approve` names this exact hash and a nonempty human actor.
3. `approve` records the human scope decision and advances through engineer → project checks → independent QA. `resume` continues eligible saved work without repeating cleanly completed phases.
4. Concrete in-scope check failures or QA findings can route to an engineer fix, followed by checks and targeted independent QA. Missing prerequisites produce a durable `blocked` state instead of fabricated passes or unrelated rework.
5. `awaiting_acceptance` saves the handoff and exact candidate fingerprint. This means the local coordination checks and QA accepted the candidate; it does not imply untested live integration, device behavior or CI.
6. `accept` requires that exact candidate and actor, then records `accepted`. It is sponsor disposition only. It does not push, merge, deploy, publish or grant those permissions.

`ready`/`running` describe internal active progression. `blocked` carries a reason/kind, including exhausted bounds; `interrupted` means an attempt began without recorded completion. There is no implemented reject/release/automatic-completion command. Holding a proposal or handoff is a real saved pause.

Definition/check changes invalidate integrity. Scope approval is bound to the proposal and frozen definition. Candidate fingerprinting includes relevant uncommitted target content; source drift prevents stale QA/acceptance reuse. A single target lock prevents competing mutating coordinator calls.

## Host-observed project checks

Checks are JSON argument arrays supplied by the operator at `start`, not shell strings or commands selected from agent reports. They are frozen in the run definition and its digest. A model cannot silently replace them with an easier command.

The host coordinator observes the actual check process, candidate, return code and private stdout/stderr paths. Checks execute through the no-model sandbox wrapper: project tests cannot write approval metadata or use network access. Check environments are allowlisted/sanitized rather than inheriting API keys or GitHub credentials. This first slice intentionally cannot verify credentialed/network-dependent checks by secretly forwarding secrets.

A guest-created started marker distinguishes a test that actually began from sandbox/bootstrap failure. An unavailable executable, failed sandbox launch or timeout blocks the run; it must not become an assertion failure sent repeatedly to the engineer. A normal nonzero exit from a started check can request a bounded fix. If a check changes tracked/relevant source, integrity blocks QA attachment to the changed candidate.

## Evidence and limitations

Record role/check attempt identity, working directory, start/end, exit/timeout state, output locations, validated reports, source fingerprints and human decisions. Keep these distinctions clear:

- Process evidence: the host launched a subprocess and observed its output/exit.
- Agent report: a role asserts a check or behavior.
- Host project check: the frozen operator command actually started and its result was observed.
- Independent QA: a separate role reviewed the candidate and recorded checks against approved conditions.
- Live source evidence: authorized real data was retrieved and compared with the source of record.

Schema-valid JSON or a successful process exit alone cannot establish green CI, correct iPhone behavior or a working live connector. Preserve blocked/unverified conditions in the handoff. Coordinator records do not manufacture lifecycle-demo events, approvals or gate passes to make a ledger look complete. Local actor attribution is not authenticated proof of a person's identity.

## Bounds, prerequisites and interruption

Defaults are two engineer fix rounds, seven total role invocations and a 900-second timeout for each role/check process. Limits are saved before execution; no automatic expansion occurs. Tighten them at start when useful.

A missing prerequisite can be retried with `resume --unblock-reason` after the operator actually resolves it. This does not reset bounds or authorize secret access automatically. Other block kinds require their stated remediation rather than blind retry.

An in-flight attempt found on resume becomes `interrupted`; it is not automatically replayed. Inspect/stop old processes and partial changes before `recover --reason ... --confirm-stopped`. Recovery refuses a known still-live recorded execution, preserves limits, reconciles the candidate and clears scope approval. Review and approve the proposal again before mutation resumes. The flag records an operator confirmation, not a claim that the runtime can prove every possible descendant process is gone.

## Generic CLI examples

From the framework root, using an environment with its dependencies and existing Codex CLI authentication:

```sh
python3 bin/delivery work start --target /path/to/product --id calendar-feature \
  --request-file /path/to/request.txt \
  --check '["python3", "-m", "unittest", "discover"]' \
  --fix-limit 2 --max-invocations 7 --timeout-seconds 900
python3 bin/delivery work status --target /path/to/product --id calendar-feature
python3 bin/delivery work approve --target /path/to/product --id calendar-feature \
  --scope-hash '<displayed-scope-hash>' --actor '<your-name>'
python3 bin/delivery work resume --target /path/to/product --id calendar-feature
python3 bin/delivery work accept --target /path/to/product --id calendar-feature \
  --candidate '<displayed-candidate-fingerprint>' --actor '<your-name>'
```

Choose a real existing test command for that target; the example is not a claim that every product uses Python. Multiple `--check` options are supported. An interrupted attempt requires explicit recovery, for example:

```sh
python3 bin/delivery work recover --target /path/to/product --id calendar-feature \
  --reason 'Inspected partial changes and confirmed previous processes stopped' --confirm-stopped
```

Run this only after that inspection is true. Re-approve the resulting scope as instructed; do not use recovery to bypass an old process or a limit.

## First pilot: Vklass calendar feature

The separate family-calendar target is the real pilot. Use its actual documents, not example-owner data. Guardian authorization, the actual feed, homework coverage and school-message access remain unproven. Offline parser/reconciliation tests cannot satisfy live guardian-integration conditions.

The first live lead attempt was preserved as blocked after incorrectly treating future source URL/access and scope approval as planning blockers. The phase protocol was corrected to distinguish a ready proposal from execution prerequisites; a new attempt is running. This records an observed runtime issue and its correction, not completed pilot acceptance.

Stop when execution or acceptance needs unavailable authorized access. Never print private subscription URLs or passwords in reports/logs. A calendar feature alone is not the whole family MVP.

## Acceptance plan and deferred scope

Verify target isolation; a real CLI invocation separately from fake tests; exact scope/acceptance binding; frozen host checks; sandbox bootstrap versus genuine test failure; read-only independent QA; bounded fixes; durable clean resume; explicit interrupted recovery; candidate-drift rejection; and absence of automatic external actions. Report which checks actually ran and what remains unverified.

Parallel scheduling, cloud operation, automatic uncertain-write recovery, provider discovery, dollar-budget enforcement, automatic PR management and a seven-runner rewrite are outside this slice.
