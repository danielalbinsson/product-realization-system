# Skills

Portable skill packages: a procedure that more than one role performs, written once.

There are two. That is not a placeholder count — it is the number that cleared the bar, and
an empty directory would have been a better answer than a skill invented to make the
inventory look complete.

## The bar

A skill earns its place when all three hold:

1. **More than one role performs it.** A procedure only the architect ever runs belongs in
   the architect's prompt.
2. **It is mechanical.** There is a right way to do it and a wrong way, and the difference
   is checkable. Judgement belongs in a role prompt; procedure belongs here.
3. **Getting it wrong is silent.** A malformed evidence event does not announce itself; it
   shows up a month later as a measure that is quietly wrong. Procedures whose failures are
   loud do not need to be centralised.

## What is here

| Skill | Why it qualifies |
|---|---|
| [`evidence-recording`](evidence-recording/SKILL.md) | Every role emits events. The schema is unforgiving, the failure mode is silent, and the measurement system is built on it. |
| [`gate-evaluation`](gate-evaluation/SKILL.md) | Every stage ends in one. The roll-up rule and the result artifact are identical across all seven gates. |

## What was considered and rejected

- **Writing an ADR** — one role, and the procedure is the template. `templates/adr.md`.
- **Running a security review** — one role, and the checklist is the artifact.
  `templates/security-review.md`.
- **Pull request conventions** — not a procedure, a policy. `policies/guardrails.yaml`, and
  the gate that enforces it is `gates/change-scope.yaml`.
- **Reading `.delivery/config.yaml`** — one line of YAML parsing dressed up as a capability.
- **"Requirements writing", "stakeholder interviewing"** — judgement, not procedure. A skill
  file for either would be a role prompt with a different filename, and it would then exist
  in two places and drift.

Each of those failed the bar in a different way, which is the useful part: the bar is doing
work rather than describing what happened to be written.

## Conventions

- **Plain markdown, no platform dependency.** A skill may name the four operations of the
  orchestration port (ADR-0002) — `createWorkItem`, `requestHumanDecision`, `recordEvidence`,
  `reportCost`. It may not name or call an orchestration platform.
- **One directory per skill**, containing `SKILL.md`. Supporting files live beside it.
- Overridable per project at `.delivery/overrides/skills/<name>/SKILL.md`, counted like any
  other override (ADR-0001).
