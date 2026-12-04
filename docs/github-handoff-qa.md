# Independent QA: accepted GitHub handoff

The approved [scope](github-handoff-scope.md) was checked using disposable accepted Git projects, real loopback dashboard HTTP and an in-memory GitHub adapter. No real product was committed or published, and no GitHub repository, fork, branch or pull request was created by this QA.

## Independent contracts

`tools/test_github_handoff_independent.py` contains eleven independent tests. They cover network-free views, read-only review, an existing writable fork with read-only upstream access, no-remote setup, base/default/existing branch refusal, unrelated network and missing push rights, changed source/staging, changed account/repository/visibility/base, exact-once success, uncertain push, lost PR response, and rejection of an unverified PR URL. Disposable local commits are explicitly synthetic test fixtures. Successful publication preserves coordinator acceptance, staging, Git configuration and the original base branches.

An uncertain external outcome cannot be replayed by another publish click. Read-only reconciliation either verifies the exact completed PR or reports the already-published branch; the missing PR requires another explicit user action. A lost PR response can be reconciled without a duplicate creation.

## Actual browser observations

An owned headless Chromium session exercised the actual dashboard at **1440×1000** and **320×900**, backed by real disposable accepted local commits and the fake GitHub adapter. The browser recorded **27 passing observations**:

- Opening the accepted work and reviewing destinations caused no fake external effects. A base/default branch review was refused and preserved the entered draft.
- Draft text and input focus, expanded commit history, reviewer focus and checked publication consent survived polling.
- Clearing an explicitly reviewed target branch disabled publication; restoring it restored the reviewed confirmation.
- The full review displayed the actual local commit, existing fork, target/base identity, long feature branch and long title/body without horizontal page overflow.
- One explicit publication produced exactly one fake branch push and one fake draft PR. Only the verified exact PR URL was linked. Refresh reconstructed that receipt without republishing.
- A project with no configured GitHub remote displayed the missing setup and offered no inferred publication form.
- A simulated lost push response stopped before PR creation. Read-only inspection produced **Branch published; create its draft pull request next** with no new mutation. A further explicit action created the missing PR without another push.
- Narrow setup, review, partial-success and receipt states had no horizontal page overflow. No browser runtime errors occurred.

Six screenshots and the exact harness/results are retained privately under `.git/operator-preflight/github-handoff-qa-001/`. Desktop review and narrow partial-success screenshots were visually inspected. The first bounded browser attempt stopped on a harness wording mismatch before publication; only that exact assertion was corrected, then the complete flow passed. The Browser plugin bootstrap could not import `node:process` in this environment, so QA used the already-installed local Playwright/Chromium fallback after reading the Browser skill and current Playwright documentation. No browser installation or dependency download occurred.

The fixture's final ledger contained two fake pushes and two fake draft PR creations across the success and interrupted projects; the no-remote project had zero effects. All three original coordinator state hashes matched after QA. The owned dashboard and Chromium contexts were closed, and disposable repositories were cleaned up.

## Acceptance coverage and limits

The existing accepted local-commit flow remains coordinating-agent regression evidence. This independent pass establishes the new reviewed destination, existing-fork path, explicit publication consent, no-default-overwrite decisions, stale-state refusal, durable receipts/reconciliation and dashboard behavior against a fake GitHub service. The real Git transport's creation-only lease is separately covered by engineering local-Git tests; this QA did not claim a hosted GitHub execution result.

A live authenticated GitHub publication, hosted permission changes, GitHub-specific service races, a colleague's machine, initial repository/baseline publishing, automated fork creation, merge and deployment remain unverified or outside this scope. The original source candidate and historical acceptance are not reissued by a publication receipt.


## Final regression result

The coordinating agent's final affected-suite run passed **63 tests** across `test_github_handoff`, `test_github_handoff_independent`, `test_github_handoff_cli`, `test_github_handoff_http`, `test_accepted_handoff` and `test_dashboard`. Python compilation, JavaScript syntax checks and `git diff --check` also passed. Together with the 27 real browser observations, these verify the implementation within the stated fake-service/local-Git limits; they do not establish an actual hosted PR result.
