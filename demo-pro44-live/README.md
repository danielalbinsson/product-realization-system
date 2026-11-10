# The live Paperclip run — PRO-44 (S3b), preserved

One `delivery run` lifecycle, driven by the **real** Paperclip orchestration adapter over real
HTTP, paused twice for a real human, answered by a real human, resumed, and completed all seven
stages. Captured on **2026-11-10** and preserved here under [PRO-58](../), which asked for this
demonstration to be finished and its evidence kept before Paperclip integration was paused.

This directory is the evidence, not a rerunnable demo: the two pauses were answered by a person
in a Paperclip inbox, and those interactions are now closed. What is reproducible is the local
path, which needs none of this — see `demo-pro58-check/` for that.

- **Code:** branch `pro-44/wire-paperclip-adapter`, head `77f7390` (PR #23, CI green on that head).
- **Work item:** `pro44-live-demo-v2`, candidate commit `123f5d1b06f947aa423ffb2d8e19c69d0af12698`.
- **Paperclip task the decisions landed on:** PRO-44 itself (`12308d61-dda4-41f8-a599-898863139f29`).
  Not a separate throwaway task: the control plane refuses a saved interaction whose `sourceRunId`
  does not belong to the issue it is posted to, so an agent checked out against PRO-44 can only
  open real decisions on PRO-44. Stated here rather than smoothed over.

## What to open, in order

| # | File | What it shows |
|---|---|---|
| 1 | `transcript-1-discovery-to-requirements-pause.txt` | Invocation 1: discovery passes, requirements opens a **real** interaction and the run stops (exit 2) |
| 2 | `transcript-2-requirements-resume.txt` | Invocation 2, after a human approved: discovery is `already done`, four stages run, release opens the second real interaction |
| 3 | `transcript-3-release-resume-to-outcomes.txt` | Invocation 3, after the second human answer: release and outcomes complete. 7/7, exit 0 |
| 4 | `project/.delivery/evidence/trail.jsonl` | The append-only trail — 37 events, every stage entered and exited, both decisions requested and answered |
| 5 | `project/.delivery/generated/ledger.md` | The derived ledger over that trail |
| 6 | `project/.delivery/artifacts/` | The 12 artifacts the seven stages produced, plus 7 content-addressed gate results |

## The three claims, and how to check each

1. **The two decisions were real, and a real person answered them.** The trail's two
   `human.decision_answered` events carry `responder: local-board` and the interaction ids
   `1d220dcf-8b6e-49d5-9ce6-16256da61165` (requirements, `approve`) and
   `5e8e45ea-aed5-4f84-aae2-b0412066bfe0` (release, `approve`). Both ids resolve on the
   Paperclip control plane with `status: answered`. The run that opened each one is not the
   run that read the answer.

2. **Resuming redid nothing.** Transcripts 2 and 3 print `already done` for every stage that
   had already exited — five of them by invocation 3 — and the trail has exactly one
   `stage.entered`/`stage.exited` pair per stage. Seven stages, three invocations, no stage run
   twice.

3. **All seven stages, not five or six.** `trail.jsonl` carries a `stage.exited` with
   `outcome: pass` for discovery, requirements, architecture, implementation, verification,
   release and outcomes. That was the board's explicit bar and every earlier demonstration
   missed it.

## The limitation, stated plainly

**The forge is fake.** Verification's CI check ran against `FakeForge`, not a real repository
with real GitHub Actions. Real orchestration, real inbox, real human answers — synthetic
repository underneath. That was slice C's job, and slice C (Pilot C) is on hold.

**This target has no `.delivery/config.yaml`.** The run was driven against a bare directory,
which `delivery run` supports (it falls back to core stage defaults when a project has not been
`apply`-ed). One consequence worth knowing: `delivery validate` cannot be run against this
directory, because validate's subject *is* the config. The trail was checked by rendering the
ledger over it instead — `ledger-final.txt`, 37 events, **0 problems**.

## What this does not decide

PR #23 is **not merged** and, as of PRO-58, is parked rather than withdrawn. Nothing on `main`
imports the Paperclip adapter; the local path is the default and the only one `main` ships.
Reviving this is a board decision, not a pending task.
