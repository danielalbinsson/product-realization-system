---
artifact: test-report
stage: verification
role: quality-security-reviewer
gate: verification
---

# Test report: invoice lookup

- **Commit:** f7a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1
- **Pull request:** #42

## The plan behind this report

Unit and integration tests against the queue consumer and index writer.

## CI on the head commit

- Workflow run: 99000000001, concluded success, on f7a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1
- Matches the head of the pull request: yes

## Acceptance condition coverage

| AC | Requirement | Test | Asserts it? | Result |
|---|---|---|---|---|
| AC-1 | R1 | test_lookup_by_order_id_latency | Yes | pass |
| AC-2 | R2 | test_lookup_by_email_latency | Yes | pass |

**Coverage:** 2 of 2 acceptance conditions — threshold
`acceptance_condition_coverage` is 1.0 for this project.

## Uncovered conditions

None.

## Defects found

| id | What | Severity | Status |
|---|---|---|---|


## What this report does not establish

Load and concurrency were not exercised beyond the committed test plan.
