# Independent QA: opt-in loopback project checks

Date: 2026-11-24. Environment: local macOS arm64, installed Codex CLI 0.172.0. Verdict: **no blocking finding in the bounded review**. This verifies a reusable check-runtime prerequisite; it does not accept the exact-port product feature or approve a real coordinator scope.

## Independent execution

Ran from the framework repository:

```sh
.venv/bin/python tools/test_work_coordinator.py
.venv/bin/python tools/test_codex_executor.py
```

Observed **30 coordinator tests passed** in 8.637 seconds and **21 execution-adapter tests passed** in 2.215 seconds, both exit 0. These are controlled fixture/stub tests with local subprocess checks, not live model-role execution or genuine user approval. Tests cover frozen local-network choice, preserved scope digest across a clean resume, check-result policy recording, invalid mode/tampering rejection and old definitions without the new field retaining no-network execution and original scope rendering. Existing adapter tests continue to verify role-specific sandbox arguments and sanitized execution.

Separately ran the independent no-model harness:

```sh
product-realization-system/.venv/bin/python /tmp/coordinator-loopback-independent-qa.py
```

It passed **17 assertions**, exit 0, using disposable Git repositories and the production `CodexExecutor.check_command` wrapper. Raw outcomes: `/tmp/coordinator-loopback-independent-results.json`. All disposable files and socket processes were cleaned up; the product repository and its saved scope/approval records were not changed.

| Boundary | Observed result |
| --- | --- |
| Default no-network policy | IPv4 127.0.0.1 and IPv6 ::1 bind attempts denied with EPERM |
| Explicit loopback mode | Actual bind, listen, client connect and accept succeeded on both IPv4 and IPv6 OS-assigned loopback ports |
| Raw external egress | TCP connect to reserved documentation address 203.0.113.1:9 denied with EPERM in both modes; not a timeout-based pass |
| Managed proxy | Present in loopback mode; proxy-routed HTTP request to that external address returned HTTP 403 |
| Inherited-grant isolation | An earlier/lower-precedence CLI configuration granting that host was overridden; proxy still returned 403 with the adapter’s empty allowlist. This tests configuration layering, not modification of the real user-global config file |
| Git/control metadata | Writes to an existing .git sentinel denied with EPERM; its original contents remained unchanged in both modes |
| Workspace writes | A disposable ordinary source-file write succeeded, showing the protection check was not merely a wholly broken sandbox |
| Unsupported runtime | A controlled executable stub returned 64 before the guest-start marker existed. Adapter did not retry with unrestricted permissions. This is failure-path fixture evidence, not execution of an old Codex version |

## Source review

- CLI accepts only `none` or `loopback` at start, defaulting to `none`. The selected value is part of the frozen definition/digest, human-readable scope and host-check result. Subsequent approval/resume uses saved authority.
- Legacy definitions without `check_network` preserve original scope text and use `none`.
- Only loopback checks add `--enable network_proxy` and the profile with `enabled=true`, `allow_local_binding=true`, `allowed_domains=[]`. No network-enabled fallback exists. This flag is essential: network-enabled policy without the managed proxy is not equivalent to the verified local-only mode.
- Git directory and common-directory protections remain read-only in both modes. Project runtime-configuration review and environment filtering remain in force.
- The network mode is not passed into `ExecutionRequest` role permissions. Product lead and QA remain read-only; engineering remains workspace-write; all role commands remain network-disabled. The prompt now distinguishes host-observed socket checks from claims inside a role.

## Reviewed identities

| File | SHA256 |
| --- | --- |
| `adapters/codex/executor.py` | `8a25b16782ebca0b57ff07ad84e6dc600a2e234b664b36b14b6187936ab3bcda` |
| `delivery/execution/port.py` | `0df65875842d3fe80594a43baf4a830df3545be94178546c1c277935d313ca46` |
| `delivery/work.py` | `26d595a8f2f88970407e1506b9834228b8fb8f018ad45f422ea98839113703dd` |
| `delivery/work_cli.py` | `3768bb340386fa962869878ae55e209626ada653ab504ae2b1de5f915983efb8` |
| `tools/test_codex_executor.py` | `75fd048f4a4fd5e7541aad6c9dd69523ad1c3fdfbbc5ac1bc4c38b9e7e2ec8c2` |
| `tools/test_work_coordinator.py` | `85601e2c68f82f28a467c3514307a800608dc4b4c1774f62178925eb57fe7555` |

## Limits

This is macOS evidence. No Linux/Windows sandbox runtime, live model QA task, public network service, new credentials, remote/push/merge/deployment or real product feature acceptance was exercised. Direct guest egress and denied managed-proxy requests were verified; this does not establish the behavior of arbitrary existing services on localhost. No IPv6 external-route claim is made. The underlying coordinator’s normal scope and acceptance gates still apply.

Parent separately reports running the existing product’s 33-test baseline through the new wrapper; that is coordinator evidence, not an additional independent product run here.
