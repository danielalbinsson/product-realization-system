# Observed gap: local socket fixtures in protected project checks

Current status: **implemented and independently verified**. Initial observation: 2026-11-24; documentation refreshed 2026-11-25. Discovered while preparing the exact-port product pilot.

The existing check wrapper correctly denies network access and protects Git metadata. An actual Python TCP bind on 127.0.0.1 failed with EPERM through that wrapper. Seven existing terminal tests passed under the same wrapper, establishing that this is a local-socket prerequisite rather than an unavailable Rust toolchain.

Two direct sandbox policy probes were not adopted: network-disabled plus allow_local_binding still denied loopback; network-enabled plus domain configuration allowed loopback but an external-address connection timed out rather than being demonstrably denied. A timeout is not proof of external network isolation. During those initial diagnostic probes, no production check policy was changed and no unsandboxed fallback was used. Private operator probe evidence remains in the product Git metadata, outside its source.

## Acceptance conditions for the reusable fix

- Keep the existing no-network default intact. Any extra capability is explicit operator input, frozen in the work definition, approval identity and readable scope.
- Permit only the local socket activity needed by disposable loopback fixtures. Verify actual IPv4/IPv6 behavior, distinguishing supported, refused and unverified cases.
- Demonstrate external connection denial at the OS boundary; a timeout, missing service or proxy failure is insufficient proof. Do not enable unrestricted networking to get a test green.
- Preserve read-only Git/control metadata, sanitized environments, source/candidate binding and independent read-only QA.
- Resume preserves the approved policy. Changes require a new review rather than silently broadening an existing run.
- Regression tests cover default denial, explicit local-mode behavior, external denial and protected metadata. Record a real sandbox probe separately from executable-stub tests.

This gap is an execution prerequisite for real TCP fixture verification. It does not prevent a product lead from producing a concrete feature proposal, and must not be converted into repeated product-code fixes or weakened acceptance. Any implementation needs a bounded shared-framework scope and independent review.


## Verified implementation

An opt-in frozen `--check-network loopback` policy is now implemented. It uses the Codex managed network proxy; its enabling flag is essential to external denial. Default checks and legacy definitions retain no network, and role execution policies are unchanged. Independent review passed 30 coordinator tests, 21 adapter tests and 17 actual sandbox assertions; detailed OS behavior and limitations are recorded separately in [loopback QA](loopback-check-qa.md). The observation above remains the actual initial failure, not a retroactive passing test.
