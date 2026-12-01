# Organization-aware Claude execution: independent QA

This report separates verified diagnostic fixtures from operating-system confinement and live-account evidence. Independent diagnostic and actual macOS confinement checks passed. The separate real Team-account counter pilot also reached acceptance after its exact user reviews. Model-free readiness remains distinct from that observed model trial and does not establish arbitrary organization-policy compatibility.

## Completed checks

Three independent diagnostic/HTTP tests passed in 1.103 seconds:

- Supported account labels require ready authentication and verified confinement before startup readiness can be reported. Unknown identity, expired auth, missing confinement and malformed/control-character diagnostics fail closed. Private extra fields are discarded and startup `model_verified` is forced false.
- Doctor invokes the injected runtime probe exactly once. A guard refused any raw Claude subprocess invocation; ready and blocked diagnostic states produced consistent doctor checks without model calls.
- Repeated authenticated dashboard reads did not construct an executor. A blocked runtime action returned HTTP 409, never constructed the executor and preserved the original run-state bytes.

One independent browser test passed in 1.823 seconds. Ready and blocked Team-account startup snapshots were rendered on a disposable dashboard at desktop and 390px narrow widths. Blocked readiness opened the AI connection panel automatically and displayed the administrator action; ready status used the distinct “setup checked” label. Screenshots were inspected, narrow scroll width equalled viewport width and no page errors occurred. The UI explicitly says startup checks and refreshing do not start a model, and that model access requires a live trial.

Private scripts, screenshots and logs are under `.git/operator-preflight/team-integration-001/`. No existing products, Alpha Notes state, actual admin policy or credentials were modified by these tests.

## Security boundary under review

The complete Claude process and descendants must be externally confined; native managed hooks cannot be disabled by user-level hook flags. Actual OS denials, descendant cleanup and narrowly selected authentication are recorded below. The bounded real work-account delivery is recorded separately below; diagnostic fixture success alone did not establish these properties.

## Operating-system and credential observations

The first independent actual Seatbelt test passed filesystem, Keychain and transport checks using a fake token: original fixture source/controller Git, an unrelated private home file and its existing APFS Data alias denied reads and writes; direct external IP and unrelated loopback connections were denied; unauthorized CONNECT domains/ports were rejected; approved `api.anthropic.com:443` CONNECT and real TLS completed without an API/model request. Known native Claude Keychain lookup produced no secret output in both child and grandchild processes. Original fixture bytes were preserved.

Two independent credential-bridge fixture tests passed in 0.005 seconds. They verified the exact selected service and operating-system account, bounded lookup timeout, returning only the fake access token/account label, and refusal of expired, nonfinite, boolean-expiry and missing-scope records. No real credential was printed or used by these fixtures.

A cleanup defect was independently reproduced: a hook-equivalent child calling `setsid()` survived normal role-parent completion. QA immediately killed that owned disposable child. The implementation then added kernel sandbox-identity ownership checks and cleanup rather than relying only on the original process group. Independent confirmation passed both normal exit and timeout with double-forked, detached children; an unrelated unsandboxed peer remained alive. The final two-test actual OS harness passed in 1.722 seconds, including the filesystem/Keychain/network/TLS checks above. No existing product was used as the adversarial target.

Independent model-free native readiness was also invoked through the packaged `.venv` interpreter and the public adapter callback. It returned `ready`, account `team`, auth `ready`, confinement `verified`, and `model_verified: false`. Only those sanitized labels were retained; no native credential or raw Keychain output was written to evidence.

## Remaining evidence and limits

The runtime's model-free status remains distinct from a successful model call. The native Team pilot and its real user scope/acceptance decisions are detailed in [the pilot report](claude-organization-pilot.md). No claim is made for Linux/Windows, every organization policy, arbitrary OAuth token identities or gateways outside this implementation's fixed endpoints. Managed hooks inherit the selected token capability inside the boundary; the sandbox restricts their resource access and does not make that credential invisible to them.

## Shared recovery feedback

The first real pilot stopped during Claude startup, before a proposal, on an incompatible temporary-directory location. The coordinator preserved the failed attempt. Its narrow recovery fix was independently reviewed and three fixture tests passed: a genuinely reaped child permits explicit recovery with reason and stopped-process confirmation; recovery preserves the original attempts, finite limit and missing scope/approval, invokes no role, and requires a separate resume that spends the next original-budget call and returns to scope review. Missing/incomplete/live/bool-PID completion evidence, unconfirmed/blank recovery, wrong role/source/attempt-directory bindings and symlink completion metadata were refused without granting authority. These were disposable synthetic states; QA did not alter the actual pilot state or its budget.

## Real Team-account pilot: final read-only verification

Independent QA read the completed Work Account Counter run after the coordinator recorded the user's candidate acceptance. The source fingerprint matched candidate `4336ec890024e1dbecc6b5463fd32f8ddf23dc2f2cbf55d6481c64e041cfcb06`. All seven original role slots were retained; there was no budget reset. The final actual Claude QA report accepted all 12 criteria. Frozen compile, unit and smoke checks each returned zero with guest-start evidence.

The browser receipt `19054f8dd58f73d3102a10139f10f9aed1ad027f952ec10aa402526ec83bf3ae` matched its canonical hash, journal, candidate, recipe and definition. All 19 recorded artifact hashes and byte counts were independently recomputed. Twelve semantic cases passed at both 1440px and 320px. UI cases had no horizontal overflow; Increment measured 116.97×44px and Reset 85.13×44px. All nine recorded keyboard-focus observations in each viewport showed visible 2px solid focus outlines. The initial and keyboard-completion screenshots were inspected at both sizes: content and controls remained readable and the Reset focus outline was visibly present. Endpoint/static-asset cases appropriately recorded no page buttons.

Machine evidence recorded unchanged original pilot source and cleanup of six owned children. QA independently checked those recorded PIDs were gone and their app ports were closed. All 720 originally snapshotted NoShitSherlock/family-calendar metadata files still matched their hashes. QA did not change Alpha Notes, existing products, the pilot source, run authority or acceptance. User acceptance was performed by the coordinator from the explicit user decision, not inferred or recorded by QA.

The live pilot exposed reusable gaps in runtime temporary-directory selection, pre-scope stopped-attempt recovery, body-text browser assertions and machine-readable narrow-layout/focus evidence. Their targeted implementation checks and the independent evidence above are separate from synthetic fixture reports. No further independent blocker remained for this bounded macOS release slice.
