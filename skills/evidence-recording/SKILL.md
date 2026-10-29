---
name: evidence-recording
description: >-
  Append a well-formed event to the project's evidence trail. Use whenever a stage is
  entered or exited, a gate is evaluated, an artifact is produced, a human intervenes, or
  rework starts.
used_by: [discovery-analyst, product-analyst, architect, implementer, quality-security-reviewer, release-manager]
---

# Recording evidence

The evidence trail is the measurement system (ADR-0003). It is append-only JSONL at
`.delivery/evidence/trail.jsonl` in the target repository, and every line validates against
[`evidence/schema/event.schema.json`](../../evidence/schema/event.schema.json).

The schema is `additionalProperties: false` and fixed at M0, so a malformed event is
rejected rather than stored imperfectly — and because the failure is silent at the moment it
matters, the rules are here rather than in six role prompts.

## How to write

Prefer the port operation `recordEvidence` (ADR-0002). Where no adapter is wired, append the
line to the file directly: one JSON object per line, no trailing commas, never rewrite or
reorder an existing line. The trail is the one artifact in the system that is never edited.

## Every event carries

| Field | Value |
|---|---|
| `schema_version` | `1` |
| `event_id` | unique — ULID or UUID. A duplicate id fails validation; the trail is append-only and an id is a claim that this happened once. |
| `at` | RFC 3339 UTC. Every elapsed-time measure is derived from this field, so it is the real time the thing happened, not the time the event was written. |
| `project` | the `project.key` from `.delivery/config.yaml`. Never a repository URL or an owner (ADR-0004). |
| `run` | the id grouping events from this run or job |
| `type` | one of the nine event types below |
| `core_version` | the installed core version |

Add `stage` wherever the event happened inside one, and `actor` (`kind`, plus `role` for an
agent) wherever something acted.

## What to emit, and when

| Type | When | Also required |
|---|---|---|
| `stage.entered` | on starting a stage | `stage` |
| `stage.exited` | on leaving it, passed or not | `stage`, `outcome` |
| `gate.evaluated` | on every gate evaluation | `gate`, `outcome`, `stage` — see the gate-evaluation skill |
| `artifact.produced` | on writing a stage output | `artifact` with `kind` and repo-relative `path` |
| `human.intervened` | any time a human acted | `reason`, `stage` |
| `rework.started` | on redoing work already done | `reason`, `stage` |
| `cost.sampled` | when the adapter reports a cost | `cost` |
| `release.published` | on a release going out | — |
| `core.override_used` | emitted by `delivery apply`, not by a role | `override` |

`stage.exited` with `outcome: fail` is not a failure to report — it is the report. A stage
that silently restarts leaves the trail showing one long stage instead of two attempts, and
rework becomes invisible in exactly the measure built to find it.

**A stage execution is not one `run`.** `run` groups the events one agent run or CI job
produced; it says nothing about how long a stage takes to close. A CI job can resume a stage
under a new `run`, a human can review or intervene on a stage after the run that worked it has
ended, and the standard failure handoff — `stage.entered`, then `stage.exited` with
`outcome: fail`, then `rework.started` — records `rework.started` *after* the stage has
already closed, naming the stage being redone. None of that needs to share a `run` with the
`stage.entered` that opened the stage. `tools/validate.py` checks only that the stage a
`gate.evaluated`, `human.intervened` or `rework.started` names has been entered at some point
in the trail — not that it is still open, and not in the same run.

## The reason field

`human.intervened` and `rework.started` require `reason`, and it is the field that answers
what to automate next. For `human.intervened` it starts with a classification code
(ADR-0006, [`policies/human-decisions.yaml`](../../policies/human-decisions.yaml)):

```
decision:approve-release — approved; rollback exercised in staging first.
consult:architecture-approach — sponsor chose the managed option over self-hosting.
unplanned:gate-false-positive — verification passed, but AC-3's test asserted nothing.
```

Format is `<code> — <free text>`. The prefix is parsed; the text after the em dash is for a
human and never is. Use a `decision:` code only for the decision it names — an approval
filed under the wrong code is worse than an unclassified one. When nothing fits, use
`unplanned:uncategorised` and write what happened; a rising count there is a finding about
the taxonomy, which is the intended way for it to grow.

For `rework.started`, name the gate or finding that caused it and the stage the defect
actually came from. Recording rework against the stage that discovered it is the standard
way to conclude that verification is where the problems are.

## Never

- **A credential value**, in any field, including inside a reason or a note. Credentials
  arrive as environment bindings and stay there (`policies/guardrails.yaml`).
- **An absolute path, or a URL with an owner in it.** `artifact.path` is repo-relative
  (ADR-0004).
- **Personal data.** The trail is committed to the repository and read by people who were
  never part of the work.
- **A backfilled event.** If something went unrecorded, append it now with the real `at`
  timestamp and a `note` saying it was recorded late. Inserting it where it "should" have
  gone edits history.

## Checking yourself

`python tools/validate.py` validates every line of every trail against the schema. Run it
before pushing. An event the schema rejects is an event that was never recorded, and the
measure it would have fed is the thing that goes quietly wrong.
