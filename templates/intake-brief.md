---
artifact: intake.brief
stage: outcomes
role: product-analyst
gate: outcome-reported
---

# Intake: <short name for what is being asked>

<!--
  The entry point to the lifecycle, and also its exit: the outcomes stage produces the next
  iteration's intake. An intake whose conclusion is "stop" is a complete intake — it closes
  the loop rather than leaving it hanging.

  This is the one artifact that may arrive from outside the system, written by a human who
  has read none of this. Keep it short enough that they will.
  satisfies: outcome-reported/next-intake-produced
-->

## What prompted this

<!-- One paragraph. What happened, or what was observed, that led to someone asking. -->

## What is being asked for

<!--
  In the asker's words, including if those words name a solution. Do not clean it up: the
  discovery stage's first job is to tell a stated solution apart from an observed condition,
  and it needs the original to do that.
-->

## Who is asking, and who is affected

<!-- The requester, and the people whose situation would change. These are often not the same. -->

## Prior iteration

<!--
  Filled when this intake comes from an outcome report rather than from outside.

  - Previous iteration: <link or id>
  - What shipped:
  - What the measures showed:
  - Why this follows from that:

  Delete this section for an intake with no predecessor, rather than leaving it empty.
-->

## Constraints known at intake

<!--
  Dates, budgets, systems that must keep working, decisions already made elsewhere. Unknown
  is an acceptable entry. Silence is not — a constraint discovered at implementation is the
  most expensive kind.
-->

## Conclusion requested

<!--
  One of:
    - investigate   — run discovery on this
    - proceed       — the condition is already evidenced; start at requirements
    - stop          — and why. A stop intake needs the "why" and nothing else below it.
-->
