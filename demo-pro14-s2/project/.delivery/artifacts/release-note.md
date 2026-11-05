---
artifact: release-note
stage: release
role: release-manager
gate: release-readiness
decision: approve-release
---

# Release: 2026-11-05 — invoice lookup

- **Commit:** f7a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1
- **Pull request:** #42

## What changed for users

Invoice search now returns in under a second for order-id and email lookups.

## Gate results on this commit

| Stage | Gate | Outcome | Evaluated on |
|---|---|---|---|
| discovery | evidence-sufficiency | pass | f7a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1 |
| requirements | definition-of-ready | pass | f7a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1 |
| architecture | decision-record | pass | f7a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1 |
| implementation | change-scope | pass | f7a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1 |
| verification | verification | pass | f7a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1 |

## Rollback

Disable the consumer and revert to the shared spreadsheet; exercised in staging 2026-11-04.

## Open security findings

None.

## Deployment

Deploys automatically on merge to main.

## What to watch after release

p95 lookup latency and queue depth for 48 hours after release.
