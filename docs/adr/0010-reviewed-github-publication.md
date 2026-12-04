# ADR-0010: Reviewed GitHub publication after local acceptance

Status: accepted for the approved dashboard handoff scope.

The existing forge port resolves live PR head/CI facts and deliberately has one read-only operation (ADR-0007). Accepted local commits use a separate receipt to preserve historical candidate identity after HEAD changes (ADR-0008). Neither contract grants remote write authority.

Add a separate accepted-work GitHub handoff and publication adapter. A publication review binds the verified local commit, accepted candidate, GitHub account, configured repository identities, fork relationship, exact base commit, new branch, commit range and PR content. Read-only inspection requires an explicit action; polling reads saved/local state only. The operator separately confirms publication of this exact review.

Use a new feature branch only. An explicitly empty expected-ref lease implements atomic creation, never a force-update of an existing ref. Transfer uses isolated trusted Git transport, avoiding target-controlled hooks, helpers and URL rewrites. The publication adapter cannot create repositories/forks, grant permissions, merge or deploy. A fork contributor keeps read-only upstream access.

Persist intent before each uncertain external effect. Repeated actions do not duplicate known outcomes; interruption requires read-only reconciliation before a new explicit mutation can be authorized. A branch-only outcome is distinct from a recorded draft PR. Verify actual returned repo/base/head/URL facts before recording a successful PR receipt.

No existing port is widened. The original delivery acceptance and evidence are not rewritten to imply publication or release. New-repository baseline publication remains a separately reviewed setup capability.
