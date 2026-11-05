---
artifact: release-note
stage: release
role: release-manager
gate: release-readiness
decision: approve-release
---

# Release: 2026-11-05 — invoice lookup

- **Commit:** a1b2c3d4e5f60718293a4b5c6d7e8f9012345678
- **Pull request:** #42

## What changed for users

Support can now search invoices by customer or invoice number and get results within a second, instead of checking a shared spreadsheet by hand.

## Gate results on this commit

| Stage | Gate | Outcome | Evaluated on |
|---|---|---|---|
| discovery | evidence-sufficiency | pass | a1b2c3d4e5f60718293a4b5c6d7e8f9012345678 |
| requirements | definition-of-ready | pass | a1b2c3d4e5f60718293a4b5c6d7e8f9012345678 |
| architecture | decision-record | pass | a1b2c3d4e5f60718293a4b5c6d7e8f9012345678 |
| implementation | change-scope | pass | a1b2c3d4e5f60718293a4b5c6d7e8f9012345678 |
| verification | verification | pass | a1b2c3d4e5f60718293a4b5c6d7e8f9012345678 |

## Rollback

Disable the queue consumer feature flag and fall back to the existing spreadsheet process; this path has not been exercised in production yet.

## Open security findings

None.

## Deployment

Deploys automatically on merge to main; the consumer is enabled behind a feature flag turned on immediately after deploy.

## What to watch after release

Consumer lag and the p95 search-latency dashboard for 48 hours after release.
