---
artifact: test-report
stage: verification
role: quality-security-reviewer
gate: verification
---

# Test report: Add the queue consumer and search index

- **Commit:** e8c2f91
- **Pull request:** #1 (demo, not opened against a real repository)

## The plan behind this report

Unit tests on the consumer's backpressure handling; an integration test running the consumer against a seeded queue and asserting p95 search latency.

## CI on the head commit

- Workflow run: demo-run-41100000001, concluded success, on e8c2f91
- Matches the head of the pull request: yes

## Acceptance condition coverage

| AC | Requirement | Test | Asserts it? | Result |
|---|---|---|---|---|
| AC-1 | R1 | test_search_latency_p95 | Yes | pass |

**Coverage:** 1 of 1 acceptance conditions — threshold
`acceptance_condition_coverage` is 1.0 for this project.

## Uncovered conditions

None.

## Defects found

| id | What | Severity | Status |
|---|---|---|---|


## What this report does not establish

Search behaviour under concurrent writes to the index was not exercised.
