# ADR-0003 — The evidence trail is the measurement system

- **Status:** accepted
- **Date:** 2026-10-28
- **Milestone:** M0

## Context

The sponsor asked for both delivery outcomes and *process* to be measured: quality, elapsed
time, cost, rework, and human interventions. Product analytics vary per project; process
measurement must ship inside the system.

A process metric that depends on someone remembering to record it is not a metric, it is a
chore that decays. The only measurements that survive contact with real delivery are the
ones that are a by-product of the work happening.

## Decision

**One append-only event log is the single source of truth for process measurement.** It
lives in the target repository at `.delivery/evidence/*.jsonl` — newline-delimited JSON,
one event per line, never rewritten. Every event validates against
[`evidence/schema/event.schema.json`](../../evidence/schema/event.schema.json), which is
fixed at M0 precisely so that project A and project B produce comparable data.

Events are emitted by the system as a side effect of stage transitions, gate results,
decisions and runs — not by agents choosing to report. The emitting paths are:
`stage.entered`, `stage.exited`, `gate.evaluated`, `human.intervened`, `rework.started`,
`cost.sampled`, `artifact.produced`, `release.published`, `core.override_used`.

**A derived ledger, never a hand-written one.** `delivery ledger` (`delivery/ledger.py`),
alongside `delivery validate | apply | status` rather than a separate `evidence/` entry
point, reads the trail and renders lead time per stage, rework rate, defect escape,
human-intervention count *and location*, cost per shipped change, and elapsed time. The same
generator runs against both validation projects, so the comparison in M2 is mechanical.

**Why JSONL in the repo rather than the platform.** The trail is evidence about a project
and belongs with that project: it survives leaving Paperclip, it diffs in a pull request,
it needs no API to read in three years, and it is reviewable by a human who does not have
an account anywhere. This is also why the GitHub credential does not request `Issues` —
there is no second place evidence is written.

## Consequences

The schema is a compatibility surface from today. Fields may be added; existing field
meanings may not change without a schema version bump and a superseding ADR. CI validates
every line of every trail in this repository's fixtures against the schema.

`human.intervened` carries `stage` and `reason`, because *where* a human was needed is the
finding that tells us what to automate next — a bare count would answer nothing.

Cost is sampled, not totalled, by the system: cost attribution belongs to the orchestration
platform (`reportCost`, ADR-0002), and the ledger aggregates whatever samples arrive. If a
platform reports no cost, that column is empty rather than wrong.

Measured process data from disposable validation projects is real but **synthetic**: it
shows the shape of the loop and where humans get pulled in, not what a client engagement
costs. That caveat travels with every ledger the system prints.

## Alternatives rejected

**Metrics in the orchestration platform.** Already instrumented and free. Rejected because
it makes the most valuable asset the most rented one, and because it cannot be reviewed
alongside the code it describes.

**Reconstruct metrics from git and CI history afterwards.** No new machinery, but it cannot
see human interventions, rework intent, or stage boundaries — exactly the things worth
measuring.
