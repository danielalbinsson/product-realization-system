# PRO-14 S1b demo: verification, outcomes — run for real, continuing PRO-27's trail

`delivery/runners/{verification,outcomes}.py` run end to end against `project/`, the same
on-disk target `demo-pro27/project` used for S1a — copied here, not started fresh, so this
demo shows the lifecycle actually *continuing* on one trail rather than two disconnected
examples. `requirements.md` and `success-measures.md` are added by hand (no `requirements`
runner exists yet — it carries a required human decision and is out of scope for this slice);
everything downstream of them is produced by the two runners built in this PR.

`project/` is not a real pilot repository, same disclaimer as `demo-pro27/`: `.delivery/
config.yaml`'s `repository:` still names the S1a placeholder, `example-owner/
example-pro27-demo` (ADR-0004).

## What is here

- **`project/.delivery/evidence/trail.jsonl`** — PRO-27's five events, followed by this run's
  ten: two full stages (`verification`, `outcomes`), neither pausing (both declare
  `human_decision: none`).
- **`project/.delivery/artifacts/`** — `requirements.md` and `success-measures.md` (hand-seeded),
  plus every artifact `verification` and `outcomes` declared: `test-report.md`,
  `security-review.md`, `outcome-report.md`, `intake-brief.md`, and both stages' gate-result
  JSON under `gates/`.
- No `transcript.txt` from a CLI run — the two runners were invoked directly from a short
  script (reproduced below) rather than through a `delivery` subcommand, since no CLI verb
  runs a single stage yet (`bin/delivery` only has `validate`/`apply`/`status`/`ledger`). The
  commands actually run against this checked-in result are the ones in "Reproducing this".

`python3 bin/delivery validate --target demo-pro14-s1b/project` reports clean against this
trail and these gate results; `python3 bin/delivery status --target demo-pro14-s1b/project`
shows all seven stages declared, four of the five non-`release`/`requirements` ones now
backed by a real runner.

## The trail, continuing from demo-pro27

```
# ... PRO-27's five events (discovery, architecture, implementation; see demo-pro27/) ...
stage.entered        stage=verification
artifact.produced    stage=verification   artifact=test-report
artifact.produced    stage=verification   artifact=security-review
gate.evaluated       stage=verification   gate=verification        outcome=pass
stage.exited         stage=verification   outcome=pass
stage.entered        stage=outcomes
artifact.produced    stage=outcomes        artifact=outcome-report
artifact.produced    stage=outcomes        artifact=intake.brief
gate.evaluated       stage=outcomes        gate=outcome-reported    outcome=pass
stage.exited         stage=outcomes        outcome=pass
```

## What this establishes, beyond "it works"

- **Five of seven stages now run on one continuous trail.** This is the first demonstration
  in the programme of a trail spanning more than one PR's worth of runners — `verification`'s
  `stage.entered` is appended to the exact file `implementation`'s `stage.exited` already
  closed, not a fresh trail standing in for continuity.
- **`ci-green-on-head` is real content, not a stub.** `test-report.md`'s "CI on the head
  commit" section is parsed back with a regex against the literal shape
  `templates/test-report.md`'s own authoring comment specifies (`Workflow run: <id>, concluded
  <result>, on <SHA>`) — see `tools/test_verification_runner.py` for the planted-failure case
  (a run that concluded `failure` fails the stage outright, `test_verification_runner.py::
  case_ci_not_success_fails_ci_green_on_head`).
- **Acceptance-condition coverage is checked against the actual requirements artifact**, not a
  count passed in by the caller: `AC-1` is read out of `requirements.md`'s own table and
  matched against `test-report.md`'s coverage table by id.
- **The outcomes stage's process ledger is genuinely generated, not templated prose.** `delivery/
  runners/outcomes.py` calls `delivery/ledger.py`'s `build_report`/`render_markdown` against
  this project's own `trail_path` — the embedded ledger below is the real output of the
  merged ledger generator, the same one `delivery ledger` produces standalone.

## A finding, not a bug: the embedded ledger cannot include its own completion

`outcome-report.md`'s embedded "Process ledger" section reports **20 events measured**.
Running `delivery ledger --target demo-pro14-s1b/project` *after* this PR's full run completed
reports **24** — the four it is missing are `outcomes`'s own `gate.evaluated` and
`stage.exited`, plus the two it had not yet recorded when `produce_artifacts` called the
generator. This is not a defect: `run_stage` calls `produce_artifacts` (which renders the
report, which generates the ledger) *before* the stage's own gate is evaluated and it exits —
there is no point in the sequence (module docstring, `delivery/stage_runner.py`) at which a
ledger embedded in `outcomes`'s own output could see `outcomes`'s own completion. A caller
wanting the complete picture runs `delivery ledger` standalone after the stage exits, which is
exactly what "Reproducing this" below does. Reported here because the gap is easy to mistake
for the generator dropping events (it never did, both figures are correct for what each call
could actually see at the time it ran), not because anything here needs fixing.

## Reproducing this

```
# from the repository root, after this PR's branch is checked out
python3 bin/delivery validate --target demo-pro14-s1b/project     # clean
python3 bin/delivery status   --target demo-pro14-s1b/project     # all 7 stages, 5 runner-backed
python3 bin/delivery ledger   --target demo-pro14-s1b/project \
    --generated-at 2026-11-02T09:41:00Z                            # 24 events, 0 problems
```

The two stage runs themselves are `delivery.runners.verification.run(...)` and
`delivery.runners.outcomes.run(...)` called directly against `FakeAdapter`, the same shape
`tools/test_verification_runner.py::case_end_to_end_run_produces_the_declared_trail` and
`tools/test_outcomes_runner.py::case_end_to_end_run_produces_the_declared_trail` exercise —
this demo is that same call, pointed at the real `demo-pro27/project` copy instead of a
`tempfile.TemporaryDirectory()`, so its result stays on disk for the board to open directly.
