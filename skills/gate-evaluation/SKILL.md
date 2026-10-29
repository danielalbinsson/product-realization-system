---
name: gate-evaluation
description: >-
  Evaluate a lifecycle gate against its criteria file, produce a per-criterion verdict, and
  record the result. Use at the end of every stage, before exiting it.
used_by: [discovery-analyst, product-analyst, architect, implementer, quality-security-reviewer, release-manager]
---

# Evaluating a gate

Every stage ends in a gate, and the procedure is the same for all seven. The judgement
differs; the mechanics do not, which is why they are written once.

## 1. Load the gate

The stage's `gate.spec` in [`lifecycle/stages.yaml`](../../lifecycle/stages.yaml) points at a
file in [`gates/`](../../gates/). That file holds the criteria — `stages.yaml` holds only the
gate's identity, kind and blocking status.

Read the project's resolved view at `.delivery/generated/stages.resolved.yaml` rather than
the core's defaults: it carries this project's `enabled`, `blocking` and `thresholds` already
overlaid. Thresholds are the only project-tunable part of a gate, and the keys a gate accepts
are declared in its `tunable:` block.

## 2. One verdict per criterion

Work the criteria in order. Each gets exactly one of:

| Verdict | Means |
|---|---|
| `pass` | the criterion holds |
| `fail` | it does not — with a note saying what is missing, not that something is missing |
| `skipped` | not evaluated, with the reason. Rare and visible on purpose. |
| `blocked` | could not be evaluated: the input does not exist, a tool failed, a dependency is unavailable |

Omitting a criterion is not a way to pass it, and the result schema requires one entry per
declared criterion.

**`fail` and `blocked` are different findings.** `fail` says the work is not ready;
`blocked` says the system could not tell. Recording a blocked criterion as a fail sends the
stage back to redo work that may have been fine, and hides a tooling problem inside a
quality measure.

Each criterion's `method` says how far your own judgement reaches:

- `automated` — decidable from the diff, the config or a CI result. Go and read it. Do not
  form a view about whether CI would have passed.
- `agent_judgement` — yours to make, against the criterion's `fails_when`, which describes
  the failure in concrete terms for exactly this reason.
- `human_judgement` — not yours. Record `blocked` and open the decision through
  `requestHumanDecision` (ADR-0002). It is two-phase: opening it pauses the stage and ends
  your run. Do not block waiting for the answer — a later run resumes it. Opening it takes a
  `request_key` naming the attempt: use the shape `policies/human-decisions.yaml` declares
  for that decision rather than inventing one. It names *what* is being decided — not when
  you asked, and not how you worded it.

Cite what you read in the `evidence` field: paths, artifact ids, anchors. A verdict whose
basis is not recorded cannot be disputed, which sounds like a strength and is the opposite.

## 3. Roll up

Mechanical, not a judgement — `delivery/gates.py` computes it and `tools/validate.py`
rejects a result whose `outcome` disagrees with its own verdicts:

| Criterion verdicts | Blocking gate | Advisory gate |
|---|---|---|
| any `fail` | `fail` | `fail` |
| no `fail`, any `blocked` | `blocked` | `blocked` |
| no `fail` or `blocked`, any `skipped` | `blocked` | `skipped` |
| all `pass` | `pass` | `pass` |

**Which column you are in is the project's answer, not the gate file's.** Read it from
`.delivery/generated/stages.resolved.yaml` (or `delivery status`), not from `gates/<id>.yaml`
— a project may make any gate but `release` advisory in its `.delivery/config.yaml`
(ADR-0001), and `release` is pinned blocking no matter what the config says (ADR-0005).
Record that resolved value in the result's `blocking` field so the trail stays readable
without the config that produced it; validation checks the two agree.

**A skip never rolls up to `pass`.** If you could not evaluate a criterion, the gate has not
been passed — it has not been finished. Skipping is still legal and still recorded, with the
`note` saying what stopped you; what it cannot do is produce the same outcome as having
checked. An advisory gate writes `skipped` rather than `pass` for the same reason: it blocks
nothing either way, and a gate that records `pass` because nothing depended on it destroys
the only measure of whether it was worth having.

## 4. Write the result, then the event

Write the gate result to `.delivery/artifacts/gates/<stage>-<gate>.json`, satisfying
[`gates/gate-result.schema.json`](../../gates/gate-result.schema.json). Include the head SHA
in `commit` wherever the gate read code or CI; without it the result cannot later be shown
to apply to the thing that shipped, and the release gate checks precisely that.

Then record one `gate.evaluated` event (see the
[evidence-recording](../evidence-recording/SKILL.md) skill) carrying:

- `gate`, `stage`, and the rolled-up `outcome`
- `artifact`: `kind: gate-result`, the repo-relative `path`, and a `digest`

The event schema cannot hold per-criterion verdicts inline and is fixed at M0 (ADR-0003). It
does not need to: the roll-up is on the trail and the detail is one dereference away,
digested so it cannot be edited afterwards without the mismatch showing.

## 5. Act on the outcome

- **`pass`** — exit the stage. Record `stage.exited` with `outcome: pass`.
- **`fail`, gate blocking** — the stage does not exit. Record `stage.exited` with
  `outcome: fail`, then `rework.started` naming the failed criterion as
  `<gate-id>/<criterion-id>` and the stage the defect actually came from, which is often an
  earlier one.
- **`fail`, gate not blocking** — record the same result and continue. The finding is on
  the trail whether or not it stopped anything, and a non-blocking gate that keeps failing
  is an argument for making it blocking.
- **`blocked`** — do not retry silently. Fix the input or the tooling, and if a human had to
  intervene, that is `unplanned:tooling-failure` on the intervention taxonomy (ADR-0006). A
  blocking gate with a skipped criterion lands here: the stage does not exit, and the way
  out is to evaluate the criterion, not to re-roll the result.
- **`skipped`, gate not blocking** — continue, and leave it on the trail. An advisory gate
  that is skipped every time is either a gate nobody can run or a gate nobody needs, and
  the trail is what tells those two apart.

## Never

- **Re-run a gate until it passes and record only the last attempt.** Every evaluation is an
  event. A gate that failed twice before passing is the single most useful thing the trail
  can tell you about that gate.
- **Evaluate your own stage's gate leniently because you are about to fix it anyway.** The
  fix is a second evaluation, not a kinder first one.
- **Add a criterion locally.** Criteria live in `gates/`. A missing criterion is a pull
  request against the core (ADR-0001) — and in the meantime, a human catching what the gate
  missed is `unplanned:gate-false-positive`, which is the signal that produces that pull
  request.
