---
artifact: adr
stage: architecture
role: architect
gate: decision-record
---

# ADR-<nnnn> — <the decision, as a statement>

<!--
  Title the decision, not the topic. "Use a queue between intake and processing" tells a
  reader what was decided; "Queueing" makes them read the whole file to find out.

  Numbered sequentially within the target project, in its own docs/adr/. This core
  repository's ADRs are a separate series and are not the project's.
-->

- **Status:** proposed | accepted | superseded by ADR-<nnnn>
- **Date:** <YYYY-MM-DD>
- **Decides:** <which requirement ids or constraints this resolves>

## Context

<!--
  What is true that forces a decision. The forces, the constraints, and the failure mode
  being designed against. Written so that someone who was not here can tell whether the
  context still holds — because the question they will have in a year is not "what did you
  decide" but "does the reason still apply".
-->

## Decision

<!--
  What will be done, in the present tense and specifically enough to be contradicted. If
  the decision has parts, bold the claim and explain underneath; a reader skimming the bold
  text should get the whole decision.
-->

## Consequences

<!--
  What follows, including the parts that are worse. An ADR with only benefits in this
  section is a pitch.

  Name what becomes harder, what this commits the project to, and what it would cost to
  reverse after release. That last one is the input to whether the architecture
  consultation becomes a required human decision (ADR-0006).
-->

## Alternatives rejected

<!--
  Each real alternative, one short paragraph: what it was, what was attractive about it,
  and the specific reason it lost.

  An alternative with nothing attractive about it is a straw one and does not count. If
  only one option was ever considered, say so and say why — that is a decision about
  process worth recording, not something to disguise with invented options.
  satisfies: decision-record/alternatives-rejected-with-reason
-->
