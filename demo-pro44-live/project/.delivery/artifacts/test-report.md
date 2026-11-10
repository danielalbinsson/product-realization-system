---
artifact: test-report
stage: verification
role: quality-security-reviewer
gate: verification
---

# Test report: paperclip adapter wiring demo v2

- **Commit:** 123f5d1b06f947aa423ffb2d8e19c69d0af12698
- **Pull request:** #1

## The plan behind this report

Unit test against the acceptance condition.

## CI on the head commit

- Workflow run: 1, concluded success, on 123f5d1b06f947aa423ffb2d8e19c69d0af12698
- Matches the head of the pull request: yes

## Acceptance condition coverage

| AC | Requirement | Test | Asserts it? | Result |
|---|---|---|---|---|
| AC-1 | R1 | test_ac1 | Yes | pass |

**Coverage:** 1 of 1 acceptance conditions — threshold
`acceptance_condition_coverage` is 1.0 for this project.

## Uncovered conditions

None.

## Defects found

| id | What | Severity | Status |
|---|---|---|---|


## What this report does not establish

Load behaviour was not exercised.
