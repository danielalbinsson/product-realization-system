# Accepted work to a GitHub pull request

## Purpose

Let a user finish an accepted task in the dashboard: review and create its local commit, then review a GitHub destination and explicitly publish a feature branch with a draft pull request. Keep acceptance, local save, publication and merge distinct.

## Proposed scope

- Keep the existing accepted-source commit review and receipt. Improve next-step guidance before and after the local commit.
- Add a GitHub handoff panel after a verified local commit, using the locally authenticated GitHub CLI. No model session or new credentials are required.
- Read and disclose the upstream repository, optional existing fork destination, base branch and exact current base SHA, new feature branch, accepted commit, proposed title/body and visibility. Read-only inspection may query GitHub; disclose that network use.
- Require an explicit publication confirmation bound to this review. Only then push the exact accepted commit to a new feature branch and open a draft PR. Never push the default/protected base branch, overwrite an existing remote branch, merge, or deploy. A creation-only Git lease with an explicitly empty expected ref is permitted to atomically reject a concurrently created branch; it can never force-update an existing ref.
- Support existing GitHub repositories with shared history and an existing writable fork for read-only contributors such as Daniel. No collaborator permission increase is needed. Refuse unrelated repositories and unsafe/ambiguous remote destinations.
- A project without a configured GitHub remote gets clear setup instructions and a blocked publication state. Creating a GitHub repository, publishing an initial baseline/default branch, adding collaborators, and creating forks remain separate reviewed setup actions. Never infer a destination from an app name or GitHub username.
- Save durable intent and receipts. Refresh/repeated clicks cannot create duplicate PRs; interrupted push/PR outcomes require read-only reconciliation before any further mutation. Report partial success honestly and show the actual PR link once verified.
- Preserve source, staging, local branches, coordinator acceptance and previous evidence. Pause publication if source/HEAD, local commit receipt, reviewed remote/base or another active project operation changes.
- Update README, tester quickstart, handoff docs and product feedback. Verify pure contracts, local Git scenarios, independent mocked GitHub/HTTP failure cases, and desktop/narrow dashboard browser behavior. Real remote publication requires its own explicit reviewed user action; no actual product publication is part of implementation testing.

## Observable acceptance

1. An accepted task can use the existing complete review to create exactly one local commit, then clearly offers a separate GitHub handoff.
2. A no-remote project explains what setup is missing without publishing to an inferred repository.
3. A valid existing repository/fork review shows the exact commit, repository visibility, branch destinations, base SHA and draft PR content; stale or unrelated destinations are rejected.
4. Without the explicit publication confirmation, no push, PR, fork or repository creation occurs.
5. An authorized publication targets only a new feature branch, creates one draft PR for the accepted commit, and records verified branch/PR identity. No default branch update or merge occurs.
6. Existing branches, authentication failures, remote changes, interruption and repeated clicks preserve user work and cannot duplicate or silently replay external effects.
7. A contributor using an existing writable fork can propose a PR while retaining read-only upstream access.
8. Tests and independent QA distinguish mocked/local evidence from real GitHub publication. Documentation covers local-only, missing setup, success and interrupted states.
