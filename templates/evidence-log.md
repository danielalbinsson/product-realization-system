---
artifact: evidence-log
stage: discovery
role: discovery-analyst
gate: evidence-sufficiency
---

# Evidence log: <short name>

<!--
  The sources behind every claim in the problem brief. Separate from the brief so that a
  reader can audit the basis without re-reading the argument, and so a later iteration can
  check whether a source has gone stale.

  Not the same thing as the evidence *trail* (.delivery/evidence/*.jsonl), which is the
  system measuring itself. This is the project's evidence about its problem.
  satisfies: evidence-sufficiency/evidence-per-claim
-->

## Sources

<!--
  One row per piece of evidence. `id` is what the problem brief's Claims table cites.

  strength:
    direct      — measured or observed first hand (a query result, a log, a recording)
    reported    — someone told us (an interview, a ticket, a survey)
    inferred    — derived from something else, with the derivation stated
    anecdotal   — a single instance, included because it is illustrative, not because it is
                  representative. Say so.

  `reachable by` matters more than it looks. A source only the author can get to is not
  evidence a reviewer can check, and in six months it is not evidence at all.
-->

| id | What it shows | Source | Date | Strength | Reachable by |
|---|---|---|---|---|---|
| E1 | | | | | |

## Gaps

<!--
  What was looked for and not found, and what was not looked for because it would have cost
  too much. Both belong here: absence of evidence recorded as a gap is a finding; absence
  recorded nowhere is a hole that later reads as confidence.
-->

## Contradictions

<!--
  Where two sources disagree, and how the brief resolved it. Resolution may be "unresolved,
  carried as assumption A<n>". Quietly picking the convenient source is the failure this
  section exists to prevent.
-->
