# Check feedback and limit continuation: verification

Date: 2026-11-25. Scope: [approved core slice](work-continuation-scope.md).

Independent QA found **no blocking findings in this slice**. The 12 independent scenarios and all 46 coordinator tests passed. The broader framework run passed 37 of 38 scripts; an unchanged adapter timeout fixture failed, including when tested from exact baseline files. This report does not claim a fully green framework suite.

## Candidate and independence

Independent QA reviewed working-tree changes on `feat/check-feedback-continuation`, based on `e131cb8`, before Git publication. The hashes below identify the reviewed executable candidate. Executable changes are limited to the following files. Independent QA checked these exact identities, exercised its own temporary harness, and did not edit the implementation or its tests. Documentation was finalized by the coordinating agent afterward.

| File | SHA256 |
| --- | --- |
| `delivery/work.py` | `cdd3ac8018bd4d9d79419b051056d7cf310e25769c2fd327068d6ec16329e2f9` |
| `delivery/work_cli.py` | `75102f7a42ec60813fb546933fc85e046839a1956815b8635fa5a840cbf2c3d3` |
| `tools/test_work_coordinator.py` | `2df571a71ad08a9d364b89f5cfb3e09c11dca30837ad5a96a1df45a1cfa25538` |

## Executed checks

From the framework root:

```sh
.venv/bin/python tools/test_work_coordinator.py
.venv/bin/python /tmp/work-continuation-independent-qa.py
.venv/bin/python bin/delivery work --help
.venv/bin/python bin/delivery work extend --help
.venv/bin/python bin/delivery work approve-extension --help
git diff --check
```

The temporary independent harness is private local evidence, not an installed or portable repository command. It passed 12 scenarios, exit 0. Independent QA repeated all 46 coordinator tests in 12.012 seconds, exit 0. The engineer's final focused run also passed all 46 tests in 12.199 seconds. Help commands returned 0; whitespace checks were clean.

Independent scenarios used real local check processes and public CLI subprocesses with synthetic disposable Git targets. Model roles were explicitly fixtures. Preparing and approving an extension each returned 2 without executing a role/check; a wrong hash returned 3. A separate resume advanced the pending work. Ready status still returns 1 under the existing status-exit convention; it is not evidence that a role failed.

## Acceptance coverage

| AC | Observed evidence |
| --- | --- |
| 1 | A real failed subprocess assertion reached the next fixture engineer's prompt. Later QA received actual passing output. |
| 2 | Tested integrity-bound excerpts, missing legacy identity, changed output, symlinked parent/file, traversal refusal, FIFO, invalid UTF-8, oversized files, maximum four recent checks, per-stream and total excerpt limits. Raw logs remained private. |
| 3 | Preparing an extension did not change role/check execution counts. JSON/Markdown artifacts expose scope/definition, candidate/checkpoint, consumed/current/proposed limits and next action. |
| 4 | Wrong hash, empty actor, edited artifact, changed event checkpoint, source drift, replay and concurrent target mutation were refused. |
| 5 | Two approved extensions reached seven calls/two fixes without resetting counts or changing original definitions/history. Ceilings, reductions and unchanged budgets were refused. |
| 6 | Original definition, scope approval and scope/brief/plan artifacts remained unchanged through ordinary continuation. No adapter, dependency or permission changes are part of this slice. |
| 7 | QA-only continuation did not rerun checks. Exhausted fixes scheduled one repair; an already-counted fix was not counted twice. Reload/resume preserved the action. |
| 8 | Accepted work, non-limit blocks, inflight execution and ambiguous legacy stops could not use continuation. |
| 9 | Legacy scope/network, recovery and acceptance regressions passed. Explicit recovery retained approved cumulative budgets while requiring scope reapproval. A still-pending extension is refused across recovery; a separately reviewed run is required. |
| 10 | Actual CLI help/status/approval and handoff distinguish original/effective/consumed limits. Documentation distinguishes later-invocation excerpts from deferred interactive checks. Numeric limits match the source. |

## Full framework run and baseline failure

Executed the existing framework checks sequentially: `tools/check_identity.py`, `tools/check_containment.py`, `tools/check_ci_coverage.py`, `tools/validate.py`, and every `tools/test_*.py`. All 38 scripts completed. Thirty-seven passed, including the 46-test coordinator suite; `tools/test_codex_executor.py` failed one of its 21 tests.

The failure was `CodexExecutorTests.test_timeout_preserves_logs_and_kills_descendant`: it expected thread ID `fixture-thread` after a 0.2-second timeout, but observed `None`. An isolated repeat of the adapter suite failed the same assertion. A separate disposable directory containing exact `e131cb8` copies of `adapters/codex/executor.py`, `delivery/execution/port.py` and `tools/test_codex_executor.py` reproduced the same failure in 0.208 seconds, without loading the new coordinator modules. These three repository files are unchanged by this slice.

The fixture emits its thread ID after Python startup/imports and reading the request, so the deadline can expire before that output exists. The failed assertion prevents the later descendant assertion from being reached in those runs. This is an observed baseline timing weakness, not a passing termination result. Repairing the fixture's readiness/timeout assumptions while retaining non-vacuous descendant coverage is a separate follow-up; adapter/test changes are outside this approved scope. No assertions were weakened to make the run green.

Full-run, isolated-repeat and baseline-reproduction stdout/stderr and summaries are retained privately in the local `work-continuation-validation-2026-11-25-*` temporary log directory. They are not copied into this repository. The first full-suite failure has not been overwritten or reported as a clean pass.

## Boundaries and remaining work

Output is untrusted diagnostic data; path reads use validated coordinator-owned paths and no-follow file descriptors. Human actor attribution remains local and unauthenticated. Original frozen scope/check/network authority remains separate from explicitly approved budget extensions. No automatic publication, merge, deployment, credentials, new dependencies or Paperclip activity was added. Independent QA required zero fix rounds.

This verifies coordinator behavior with fixture roles and actual subprocesses. It does not establish a new live-model product delivery, hosted CI, another platform's sandbox, configuration-only second-product reuse, Vklass integration or device behavior. Existing sandbox policies were not changed, and the earlier macOS sandbox probes were not repeated here. The independently verified slice and the pre-existing broad-suite failure are separate results. A second-product feature scope is prepared for later approval; no product implementation or saved product-run extension is included.
