---
artifact: test-report
stage: verification
role: quality-security-reviewer
gate: verification
---

# Test report: invoice lookup

- **Commit:** a1b2c3d4e5f60718293a4b5c6d7e8f9012345678
- **Pull request:** #42

## The plan behind this report

Unit and integration tests against the queue consumer and the search index.

## CI on the head commit

- Workflow run: 41000000001, concluded success, on a1b2c3d4e5f60718293a4b5c6d7e8f9012345678
- Matches the head of the pull request: yes

## Acceptance condition coverage

| AC | Requirement | Test | Asserts it? | Result |
|---|---|---|---|---|
| AC-1 | R1 | test_search_p95_latency | Yes | pass |
| AC-2 | R2 | test_search_reflects_recent_lookups | Yes | pass |

**Coverage:** 2 of 2 acceptance conditions — threshold
`acceptance_condition_coverage` is 1.0 for this project.

## Uncovered conditions

None.

## Defects found

| id | What | Severity | Status |
|---|---|---|---|


## What this report does not establish

Load and concurrency beyond the simulated burst were not exercised.
