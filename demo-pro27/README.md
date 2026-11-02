# PRO-27 demo: discovery, architecture, implementation — run for real

`delivery/runners/{discovery,architecture,implementation}.py` run end to end against
`project/`, a real on-disk target repository kept in this PR (not a
`tempfile.TemporaryDirectory()`), following the `demo-pro25/` pattern from PRO-25. Open
`project/` directly — nothing here needs to be rebuilt to be read.

`project/` is not a real pilot repository (`.delivery/config.yaml`'s `repository:` names a
placeholder, `example-owner/example-pro27-demo` — ADR-0004 keeps a core file from naming one
of the programme's actual three repositories, and this demo is not under `fixtures/` either).

## What is here

- **`project/.delivery/config.yaml`** — a minimal valid target config (`pro27-demo`).
- **`project/.delivery/evidence/trail.jsonl`** — the full evidence trail for one run through
  all three stages.
- **`project/.delivery/artifacts/`** — every declared artifact: `problem-brief.md`,
  `evidence-log.md`, `adr.md`, `plan.md`, `pull-request.md`, and each stage's gate-result JSON
  under `gates/`.
- **`transcript.txt`** — the run's own log, ending with a line-by-line reading of the trail.

`delivery validate --target demo-pro27/project` reports clean against this trail and these
gate results.

## The trail

```
stage.entered        stage=discovery
artifact.produced    stage=discovery      artifact=problem-brief
artifact.produced    stage=discovery      artifact=evidence-log
gate.evaluated       stage=discovery      gate=evidence-sufficiency  outcome=pass
stage.exited         stage=discovery      outcome=pass
stage.entered        stage=architecture
artifact.produced    stage=architecture   artifact=adr
artifact.produced    stage=architecture   artifact=plan
gate.evaluated       stage=architecture   gate=decision-record       outcome=pass
stage.exited         stage=architecture   outcome=pass
stage.entered        stage=implementation
artifact.produced    stage=implementation artifact=pull-request
gate.evaluated       stage=implementation gate=change-scope          outcome=pass
stage.exited         stage=implementation outcome=pass
```

All three stages declare `human_decision: none` (`lifecycle/stages.yaml`), so — unlike the
merged `requirements` runner, which pauses on `approve-measures` — each one runs straight
through in a single `run_stage` call. That is the correct behaviour for these three stages,
not a gap in the demonstration: PRO-27's scope is specifically the no-decision runners, and
`verification`/`outcomes` (S1b) and `release` (S2, the human-decision stage held back
deliberately) are not built here.

## What this establishes, beyond "it works"

- **The gates are real checks, not a roll-up that always passes.** Each stage's
  `evaluate_gate` reads the artifact back from disk and checks the concrete half of its
  criteria's `fails_when` (`gates/evidence-sufficiency.yaml`, `gates/decision-record.yaml`,
  `gates/change-scope.yaml`) — see `tools/test_{discovery,architecture,implementation}
  _runner.py` for the planted-violation / confirmed-fail / removed / confirmed-pass pairs
  behind every criterion.
- **`implementation` genuinely depends on `architecture`'s output.** It reads
  `plan.md`'s declared paths back from disk and checks the diff against them with `fnmatch`
  — not a value threaded through in memory. Run independently of architecture, it raises
  rather than silently having nothing to gate against.
- **The evidence survives.** Every `gate.evaluated` event carries an `artifact.digest`, and
  the sha256 of the gate-result file on disk still equals it.
- **The write path is the validated one (PRO-26).** Every event in this trail went through
  `OrchestrationPort.record_evidence`, which now checks against
  `evidence/schema/event.schema.json` before it ever reaches the file — nothing here
  bypassed it to assemble a trail by hand.

## A defect this demonstration found, not fixed

Building this surfaced a real bug in the merged ledger generator
(`delivery/ledger.py`, PR #5), unrelated to the three runners above: all three stages in this
run completed inside the same wall-clock second (`stage_runner._now()` has second-level
resolution), so every event shares one `at` value. `read_trail`'s sort key is
`(parse_at(e["at"]), event_id)` — the comment above it says this is "so a trail written out
of timestamp order ... must still pair and measure correctly", but when every timestamp ties,
the tiebreaker is a random UUID, not file order: whichever of a stage's `stage.entered` /
`stage.exited` pair happens to have the lexicographically smaller `event_id` sorts first,
regardless of which one was actually written first. When that UUID comparison lands the wrong
way for a stage, its pairing comes out scrambled — reported as "incomplete (never exited)"
even though the trail shows a clean enter-then-exit.

**This specific trail does not trigger it.** PRO-28's review checked: with
`.delivery/generated/` removed, `delivery ledger --target demo-pro27/project` reports `0
problem(s)` and all three stages `Completed: 1`, repeatably. The event_ids this run happened to
generate sort in causal order for all three stages, so the tiebreak never fires here — this
demo's own trail is not a reproduction of the bug, only evidence that the *precondition*
(same-second timestamps) is real. `ledger.md`/`ledger.json` are still deliberately **not**
included in this PR's evidence, both because they add nothing a reader can't already see in
the trail above and to avoid implying this trail is the repro. A minimal, deterministic repro
is two hand-built events — a stage's `stage.exited` whose `event_id` happens to sort before its
own `stage.entered`'s `event_id`, both with the same `at` — which reliably reproduces
`orphan_stage_exits: 1` regardless of which real run's UUIDs land how.

This is the same shape of finding PRO-26 was for the `requirements` demo (PRO-25): a real
problem the attempt to produce honest, inspectable evidence turned up, reported rather than
quietly worked around, and left for the Lead to decide whether it becomes its own tracked
fix — out of scope for PRO-27's three runners, and not touched here.
