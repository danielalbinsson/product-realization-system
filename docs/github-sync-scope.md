# Review GitHub updates after a PR merges

## Purpose

Complete the accepted-work GitHub loop: inspect the recorded PR and repository, review newer upstream work, and explicitly update a clean local project without discarding changes or rewriting history.

## Proposed scope

- Add a project-level GitHub status/sync panel reachable after publication and after a PR merges. Use the existing GitHub CLI account and explicit configured app remote; no destination inference or credential entry.
- Opening the dashboard reads saved/local state only. Explicit **Check GitHub** queries the actual repository, current default branch SHA and recorded PR state. If needed, fetch remote Git data into protected isolated storage; do not change the working tree, index, checked-out branch or user Git configuration during inspection.
- Distinguish the saved draft-PR receipt from current draft/open/closed/merged observations. Report up-to-date, updates available, local commits ahead, diverged history, dirty files/staging, unsupported layout and blocked active project work honestly.
- Prepare an exact update review showing repository identity, local branch/HEAD, remote branch/SHA, complete changed-file summary/diffs and incoming commit range. Bound the fetched history/files and preserve user drafts/focus under polling.
- Require a separate explicit confirmation to fast-forward a clean local branch to the exact reviewed upstream commit. Recheck local source, staging, branch, remote identity/SHA and active project work immediately before applying. No automatic update follows PR merge or refresh.
- Never merge a PR, force-update, reset, rebase, stash, delete branches or discard local changes. If a squash merge or another history rewrite means fast-forward is impossible, stop with clear manual reconciliation guidance; do not pretend a pull succeeded.
- Preserve original scope, QA and acceptance history. Record an immutable local sync receipt mapping the actual old/new Git identities. Old tasks remain readable history; newly fetched changes do not acquire the previous feature's acceptance or QA status. New tasks plan from the explicitly updated local source.
- Make interrupted/ref/index transitions inspectable and idempotent. No blind mutation replay after a crash. Ordinary status reconciliation may be read-only; a further update still requires its exact review/confirmation.
- Add matching model-free CLI actions, README/tester/setup documentation and product-feedback evidence. Verify local bare-Git scenarios, scripted GitHub states, independent HTTP/contracts and desktop/narrow dashboard browser behavior. Actual syncing of the user's product requires its own exact update confirmation after implementation.

## Observable acceptance

1. A recorded PR can be checked for actual merged state without changing product files or replaying publication.
2. A newer same-history upstream commit yields a reviewable diff/commit range; only explicit confirmation applies the exact fast-forward.
3. Dirty staging/worktree, diverged or squashed history, stale branch/remote/source, active delivery work and unknown/interrupted outcomes cannot discard user work or silently update.
4. Local ref/index/worktree state and a durable sync receipt agree after success; refresh cannot apply an update twice.
5. Historical acceptance stays original and distinguishable from the newer remote source; the board explains why older tasks are historical rather than treating sync as a failed acceptance.
6. Existing missing-remote, fork publication, local commit and draft-PR paths retain their existing gates. Tests and QA distinguish fake/local evidence from actual hosted observations.
