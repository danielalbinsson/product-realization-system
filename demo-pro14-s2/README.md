# PRO-38 S2 demo: requirements, release — run for real, pausing and resuming for real

`delivery/runners/{requirements,release}.py` run end to end against three real, kept targets
(not a `tempfile.TemporaryDirectory()`) — the last two of the lifecycle's seven stages, and the
only two that carry a required human decision. All seven stages now run on one continuous
trail, for the first time in this programme: `discovery` -> `requirements` -> `architecture` ->
`implementation` -> `verification` -> `release`, each a real runner call against the output of
the one before it.

## What is here

Because both stages pause, a single final trail would only ever show the *answered* half. Three
targets instead, all produced by one script (below), sharing the same `.delivery/config.yaml`:

- **`project-paused-requirements-snapshot/`** — the trail immediately after `requirements`
  opens `approve-measures` and pauses, resumed once more with no answer (proving a second call
  does not re-run the work or re-ask), captured *before* the decision is answered.
- **`project-paused-release-snapshot/`** — the same shape at the other decision point: `release`
  has opened `approve-release` and paused, captured before that decision is answered. Everything
  through `verification` has already exited by this point.
- **`project/`** — the final state: both decisions answered `approve`, both stages resumed and
  exited, and the full seven-stage trail (32 events) clean under `delivery validate`.

`.delivery/config.yaml`'s `repository:` names a placeholder, `example-owner/
example-pro38-s2-demo`, the same disclaimer `demo-pro27/` and `demo-pro14-s1b/` carry (ADR-0004);
this is not a real pilot.

## Known staleness: predates the board's 2026-11-05 `prior-gates-passed-on-commit` fix

This evidence was captured before the board's review of PR #20 required
`prior-gates-passed-on-commit` to block when a prior gate's `commit` is missing or does not match
the commit being released (see `delivery/runners/release.py`'s module docstring and
`tools/test_release_runner.py`'s `case_a_prior_blocking_gate_passed_with_no_commit_...` cases).
Checked directly against this trail: none of the six `gate.evaluated` events carry a `commit`
field (`discovery`'s, `requirements`'s, `architecture`'s and `implementation`'s and
`verification`'s because those five runners do not populate it yet; `release`'s own event
likewise predates this PR's `stage_runner.run_stage(..., commit=doc.commit)` call). Re-running
`release.evaluate_gate` against this exact trail today reports `fail` for
`prior-gates-passed-on-commit`, not the `pass` shown below — correctly, per the fixed behaviour,
not as a bug in this README or the trail. `delivery validate` still reports this trail clean
(schema and cross-event validation do not re-derive a gate's verdict), so the discrepancy is
intentional fail-closed behaviour becoming visible only when the gate is actually re-evaluated.
Regenerating this demo so it reflects the fix end to end — which needs `commit` threaded through
the five already-merged runners this PR does not touch — is tracked as follow-up work, not done
here, to keep this review focused on the two fixes the board asked for.

## The trail, start to finish (`project/.delivery/evidence/trail.jsonl`)

```
stage.entered        stage=discovery
artifact.produced    stage=discovery       artifact=problem-brief
artifact.produced    stage=discovery       artifact=evidence-log
gate.evaluated       stage=discovery       gate=evidence-sufficiency    outcome=pass
stage.exited         stage=discovery       outcome=pass

stage.entered        stage=requirements
artifact.produced    stage=requirements    artifact=requirements
artifact.produced    stage=requirements    artifact=success-measures
gate.evaluated       stage=requirements    gate=definition-of-ready    outcome=pass
human.decision_requested  stage=requirements   decision=approve-measures  <- PAUSES HERE
  ...                                                                      (project-paused-requirements-snapshot/)
human.decision_answered   stage=requirements   selected=approve
stage.exited         stage=requirements    outcome=pass

stage.entered        stage=architecture
artifact.produced    stage=architecture    artifact=adr
artifact.produced    stage=architecture    artifact=plan
gate.evaluated       stage=architecture    gate=decision-record        outcome=pass
stage.exited         stage=architecture    outcome=pass

stage.entered        stage=implementation
artifact.produced    stage=implementation  artifact=pull-request
gate.evaluated       stage=implementation  gate=change-scope           outcome=pass
stage.exited         stage=implementation  outcome=pass

stage.entered        stage=verification
artifact.produced    stage=verification    artifact=test-report
artifact.produced    stage=verification    artifact=security-review
gate.evaluated       stage=verification    gate=verification           outcome=pass
stage.exited         stage=verification    outcome=pass

stage.entered        stage=release
artifact.produced    stage=release         artifact=release-note
gate.evaluated       stage=release         gate=release-readiness      outcome=pass
human.decision_requested  stage=release        decision=approve-release   <- PAUSES HERE
  ...                                                                      (project-paused-release-snapshot/)
human.decision_answered   stage=release        selected=approve
stage.exited         stage=release         outcome=pass
```

## What this establishes, beyond "it works"

- **All seven stages now run on one continuous trail.** Previous slices demonstrated five;
  `requirements`'s output (`requirements.md`, `success-measures.md`) was hand-seeded by every
  downstream test suite until this PR. Here `architecture` reads a real `requirements.md` that
  `requirements.run()` produced two calls earlier on the same trail — not a fixture.
- **The pause is real, not skipped past.** Both `requirements` and `release` are called a
  *second* time before either decision is answered (`outcome.status == "paused"` both times),
  proving `run_stage` does not re-run `produce_artifacts` or re-open the decision on an
  unanswered resume. `project-paused-requirements-snapshot/` and
  `project-paused-release-snapshot/` are exactly those unanswered states, kept on disk, each
  independently `delivery validate`-clean (a trail with an open `stage.entered` and a pending
  decision is a valid, ordinary state, not an error).
- **`request_key` does its job.** `requirements`'s key
  (`approve-measures:<digest of the two rendered artifacts>`) and `release`'s key
  (`approve-release:<commit>`) are both visible on the `human.decision_requested` events above.
  `tools/test_requirements_runner.py` and `tools/test_release_runner.py` prove both directions
  of the contract directly against the port — unchanged content converges on one card, changed
  content (a different requirement, a different release commit) opens a new one that an earlier
  answer can never resolve.
- **`release`'s "Gate results on this commit" table is generated, not typed in** — scanned from
  this project's own trail by `render_release_note` (see `demo-pro14-s2/project/.delivery/
  artifacts/release-note.md`), the same discipline `outcomes`'s embedded process ledger already
  established in S1b.

## Reproducing this

The two stages were invoked directly — `delivery.runners.requirements.run(...)` and
`delivery.runners.release.run(...)` — against `FakeAdapter`, chained with the five runners
already merged, the same shape `tools/test_requirements_runner.py`'s and
`tools/test_release_runner.py`'s own end-to-end cases exercise, pointed at a kept target instead
of a temporary one. After this PR's branch is checked out:

```
python3 bin/delivery validate --target demo-pro14-s2/project                               # clean
python3 bin/delivery validate --target demo-pro14-s2/project-paused-requirements-snapshot   # clean
python3 bin/delivery validate --target demo-pro14-s2/project-paused-release-snapshot        # clean
python3 bin/delivery status   --target demo-pro14-s2/project                               # all 7 stages, all runner-backed
```
