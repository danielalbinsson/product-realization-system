# PRO-38 S2 demo: discovery through release, for real, on one candidate commit

Regenerated 2026-11-05 (S2 continued, board direction) to close the staleness the previous
version of this README had to document against itself. This revision adds nothing new to the
*shape* of the demo — three kept targets, two genuine pauses — but every one of the six runner
calls now asserts the same candidate commit (`docs/adr/0008-candidate-commit-identity.md`), so
`release`'s `prior-gates-passed-on-commit` passes because the trail actually proves it, not
despite what the trail shows.

`delivery/runners/{discovery,requirements,architecture,implementation,verification,release}.py`
run end to end against three real, kept targets (not a `tempfile.TemporaryDirectory()`) — six of
the lifecycle's seven stages (`outcomes` is not exercised here; it has no bearing on
`prior-gates-passed-on-commit`, which only reads the five stages prior to `release`), each a real
runner call against the output of the one before it, all six asserting
`f7a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1` as the candidate commit.

## What is here

Because `requirements` and `release` both pause, a single final trail would only ever show the
*answered* half. Three targets instead, all produced by one script, sharing the same
`.delivery/config.yaml`:

- **`project-paused-requirements-snapshot/`** — the trail immediately after `requirements`
  opens `approve-measures` and pauses, resumed once more with no answer (proving a second call
  does not re-run the work or re-ask), captured *before* the decision is answered.
- **`project-paused-release-snapshot/`** — the same shape at the other decision point: `release`
  has opened `approve-release` and paused, captured before that decision is answered. Everything
  through `verification` has already exited by this point.
- **`project/`** — the final state: both decisions answered `approve`, both stages resumed and
  exited, and the full six-runner trail (32 events) clean under `delivery validate`, with
  `release`'s own gate re-evaluating to `pass` — including `prior-gates-passed-on-commit` — when
  read fresh off the trail rather than from the stored result.

`.delivery/config.yaml`'s `repository:` names a placeholder, `example-owner/
example-pro38-s2-demo`, the same disclaimer `demo-pro27/` and `demo-pro14-s1b/` carry (ADR-0004);
this is not a real pilot.

Every `gate.evaluated` event's `artifact.path` (the pointer to its gate-result file) is
project-root-relative, e.g. `.delivery/artifacts/gates/discovery-evidence-sufficiency-<digest>.json`
— consistent with `demo-pro27/` and `demo-pro14-s1b/`. The previous version of this evidence
recorded the machine-specific absolute path of whichever workstation generated it instead
(flagged in PRO-39's review of PR #20); regenerating fixed it along with the commit provenance,
per the board's continuation brief.

## The trail, start to finish (`project/.delivery/evidence/trail.jsonl`)

```
stage.entered        stage=discovery
artifact.produced    stage=discovery       artifact=problem-brief
artifact.produced    stage=discovery       artifact=evidence-log
gate.evaluated       stage=discovery       gate=evidence-sufficiency    outcome=pass commit=f7a1b2c3…
stage.exited         stage=discovery       outcome=pass

stage.entered        stage=requirements
artifact.produced    stage=requirements    artifact=requirements
artifact.produced    stage=requirements    artifact=success-measures
gate.evaluated       stage=requirements    gate=definition-of-ready    outcome=pass commit=f7a1b2c3…
human.decision_requested  stage=requirements   decision=approve-measures  <- PAUSES HERE
  ...                                                                      (project-paused-requirements-snapshot/)
human.decision_answered   stage=requirements   selected=approve
stage.exited         stage=requirements    outcome=pass

stage.entered        stage=architecture
artifact.produced    stage=architecture    artifact=adr
artifact.produced    stage=architecture    artifact=plan
gate.evaluated       stage=architecture    gate=decision-record        outcome=pass commit=f7a1b2c3…
stage.exited         stage=architecture    outcome=pass

stage.entered        stage=implementation
artifact.produced    stage=implementation  artifact=pull-request
gate.evaluated       stage=implementation  gate=change-scope           outcome=pass commit=f7a1b2c3…
stage.exited         stage=implementation  outcome=pass

stage.entered        stage=verification
artifact.produced    stage=verification    artifact=test-report
artifact.produced    stage=verification    artifact=security-review
gate.evaluated       stage=verification    gate=verification           outcome=pass commit=f7a1b2c3…
stage.exited         stage=verification    outcome=pass

stage.entered        stage=release
artifact.produced    stage=release         artifact=release-note
gate.evaluated       stage=release         gate=release-readiness      outcome=pass commit=f7a1b2c3…
human.decision_requested  stage=release        decision=approve-release   <- PAUSES HERE
  ...                                                                      (project-paused-release-snapshot/)
human.decision_answered   stage=release        selected=approve
stage.exited         stage=release         outcome=pass
```

`f7a1b2c3…` is the same 40-character candidate commit
(`f7a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1`) on every one of the six `gate.evaluated` events
above — asserted once by the generating script and threaded unchanged into every `run()` call,
per `docs/adr/0008-candidate-commit-identity.md`.

## What this establishes, beyond "it works"

- **`prior-gates-passed-on-commit` passes for real, not because it was never asked the hard
  question.** Re-evaluating `release.evaluate_gate` fresh against this trail — not reading the
  stored `gate-result` file, re-deriving it — reports `pass` on every criterion, including
  `prior-gates-passed-on-commit`, because `discovery` through `verification` all genuinely
  recorded this exact commit on their own `gate.evaluated` events. The previous version of this
  demo could not say that; its own README said so.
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
  of that contract directly against the port; `tools/test_seven_stage_candidate_commit.py` proves
  both directions of `prior-gates-passed-on-commit` the same way, end to end rather than seeded.
- **`release`'s "Gate results on this commit" table is generated, not typed in** — scanned from
  this project's own trail by `render_release_note` (see `demo-pro14-s2/project/.delivery/
  artifacts/release-note.md`), each row showing the commit that stage actually recorded.

## Reproducing this

The six stages were invoked directly — `delivery.runners.{discovery,requirements,architecture,
implementation,verification,release}.run(...)` — against `FakeAdapter` and `FakeForge`, each
asserting the same candidate commit, the same shape `tools/test_seven_stage_candidate_commit.py`
exercises against a temporary directory, pointed at a kept target here instead. The one-off
generating script is not committed (same as `demo-pro27/` and `demo-pro14-s1b/`); the committed
proof of this behaviour is `tools/test_seven_stage_candidate_commit.py`, run in CI.

```
python3 bin/delivery validate --target demo-pro14-s2/project                               # clean
python3 bin/delivery validate --target demo-pro14-s2/project-paused-requirements-snapshot   # clean
python3 bin/delivery validate --target demo-pro14-s2/project-paused-release-snapshot        # clean
python3 bin/delivery status   --target demo-pro14-s2/project                               # 7 stages declared, 6 runner-backed in this trail
```
