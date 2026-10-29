---
artifact: test-report
stage: verification
role: quality-security-reviewer
gate: verification
---

# Test report: <change>

- **Commit:** <head SHA the report applies to>
- **Pull request:** <id>

<!--
  The report is about one commit. A report carrying no commit cannot later be shown to
  apply to the thing that shipped, and the release gate checks exactly that.
-->

## The plan behind this report

<!--
  What was tested and how, written before the results below. Which levels (unit,
  integration, end to end), what was exercised manually and why, and what was deliberately
  not tested.

  Test commands come from `.delivery/config.yaml` (`ci.test`). Name the command, not the
  framework — a report that knows the framework has leaked a project assumption into an
  artifact the core templated.
-->

## CI on the head commit

<!--
  - Workflow run: <id>, concluded <success|failure>, on <SHA>
  - Matches the head of the pull request: yes | no

  Read workflow runs filtered by head SHA. The Checks API is not available to this system's
  credential; the constraint is recorded in policies/guardrails.yaml.
  satisfies: verification/ci-green-on-head
-->

## Acceptance condition coverage

<!--
  One row per acceptance condition from the requirements. Every condition appears, including
  the uncovered ones — the gate reads this table for its coverage verdict, and a condition
  omitted here reads as covered.

  `asserts it` is the honest column. A test that executes the code path for a condition
  without asserting the condition is uncovered, and the gate's criterion says so explicitly.
  satisfies: verification/acceptance-conditions-covered

  | AC | Requirement | Test | Asserts it? | Result |
  |---|---|---|---|---|
-->

| AC | Requirement | Test | Asserts it? | Result |
|---|---|---|---|---|

**Coverage:** <n of m acceptance conditions> — threshold `acceptance_condition_coverage`
is <value> for this project.

## Uncovered conditions

<!--
  Each uncovered acceptance condition, why, and what the exposure is. If coverage is below
  the threshold this is the list the gate failed on; if the project has lowered the
  threshold, this is the hole it agreed to carry.
-->

## Defects found

<!--
  | id | What | Severity | Status |

  Defects found here and fixed before release are the system working. Each one still gets a
  row, because defect-escape is measured against what reached verification, and a fixed
  defect deleted from the report is a measurement deleted with it.
-->

## What this report does not establish

<!--
  The limits. Load, concurrency, data volumes, environments not exercised, anything tested
  with a stand-in rather than the real dependency.
-->
