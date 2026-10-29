# Gates

One file per gate declared in [`lifecycle/stages.yaml`](../lifecycle/stages.yaml). The gate's
criteria live **here and nowhere else** — `stages.yaml` points at the file with `gate.spec`
and holds only the gate's identity, kind and blocking status.

That split is the point of this directory. Criteria written as prose inside the lifecycle
document can be read by a person and by nothing else; a gate result is then a sentence
somebody wrote, and "which criterion failed" is unanswerable. Here every criterion has a
stable id, so a gate result is a list of verdicts a machine can produce, record and count.

## The shape of a gate file

```yaml
schema_version: 1
id: <gate id, identical to the filename stem and to stages.yaml>
stage: <stage id the gate belongs to>
kind: checklist | automated | automated+checklist   # must equal stages.yaml
blocking: true | false                              # must equal stages.yaml
evaluates: [<artifact ids the gate reads>]
tunable: [<threshold keys a project may set>]
criteria:
  - id: <stable slug, unique within the gate>
    statement: <the criterion, as a human reads it>
    method: automated | agent_judgement | human_judgement
    reads: [<artifact ids, optionally with a section>]
    fails_when: <what a failing verdict looks like>
```

`tools/validate.py` checks every one of these against `stages.yaml` and fails CI on a
disagreement. A gate file that declares no criteria is rejected: an unfalsifiable gate is not
a gate.

## Criterion ids are a public reference

A criterion is cited as `<gate-id>/<criterion-id>` — `verification/ci-green-on-head`.
Templates cite the criteria their sections satisfy, role prompts cite the criteria they must
clear, and gate results cite the criterion they are a verdict on. Renaming one is a breaking
change to all three, so ids are slugs of the thing being checked rather than numbers that
shift when a criterion is inserted.

## Thresholds

`tunable` is the complete list of keys a project may set under
`stages.<stage>.gate.thresholds` in `.delivery/config.yaml`. An empty list means the gate has
no project-tunable knob, which is the honest answer for most of them.

`tools/validate.py` rejects a configured threshold key that no gate declares. Before this
directory existed, `thresholds` was a free-form map that nothing read — a project could tune
a knob that was not connected to anything and get no warning. A threshold that no gate
declares is now a validation error rather than a silent no-op.

## How a gate result is recorded

Evaluating a gate produces **two** things:

1. A **gate-result artifact** — one verdict per criterion, satisfying
   [`gate-result.schema.json`](gate-result.schema.json), written to
   `.delivery/artifacts/gates/<stage>-<gate>.json`.
2. A **`gate.evaluated` event** on the evidence trail, carrying the rolled-up `outcome` and
   an `artifact` reference (with digest) to the file above.

The event schema is fixed at M0 (ADR-0003) and `additionalProperties: false`, so it cannot
carry a list of per-criterion verdicts inline. It does not need to: `artifact` is already on
the event, so the roll-up is on the trail and the detail is one dereference away, digested so
it cannot be edited after the fact without the mismatch showing. No schema change was
required to get per-item verdicts, and none was made.

**The roll-up rule**, which is not a judgement call, and is not prose either — it is
computed in [`delivery/gates.py`](../delivery/gates.py) and `tools/validate.py` rejects any
gate result whose `outcome` does not follow from its own verdicts:

| Criterion verdicts | Blocking gate | Advisory gate |
|---|---|---|
| any criterion `fail` | `fail` | `fail` |
| no `fail`, any `blocked` | `blocked` | `blocked` |
| no `fail` or `blocked`, any `skipped` | `blocked` | `skipped` |
| every criterion `pass` | `pass` | `pass` |

**A skipped criterion never produces `pass`.** That row read `pass` in the first version of
this document, which made every blocking gate in the system optional: skip a criterion, add
a note, and the gate still reported `pass` to the trail — including `release-readiness`,
whose criteria are the evidence the human release decision is handed (ADR-0005). "All prior
gates passed on the commit being released" has to mean they were evaluated.

A skip is not a failure, so `fail` would be wrong in the other direction and would feed the
defect-escape and rework measures a defect that does not exist (ADR-0003). `blocked` already
means *not evaluated; do not retry silently; fix the input or the tooling*, and it does not
exit the stage. An advisory gate rolls up to `skipped` for the same reason — it blocks
nothing either way, and recording `pass` for a criterion nobody checked destroys the only
measure of whether that gate was worth having.

Skips stay legal and stay visible: every verdict other than `pass` requires a `note`, so the
trail carries what was not checked and why. Blocking changes what happens next, not what is
recorded.

**Which column a gate is in is the project's call.** The `blocking` in a gate file here is
the core's default; a project may override it for every gate but `release` in its
`.delivery/config.yaml` (ADR-0001), and `release` resolves blocking regardless of what that
config says (ADR-0005). The resolved value — core overlaid with config, computed once in
[`delivery/stages.py`](../delivery/stages.py) `effective_gate` — is what the dump in
`.delivery/generated/stages.resolved.yaml` shows, what belongs in the result's `blocking`
field, and what `tools/validate.py` rolls the result up under. Those were not the same
thing: validation read this file while the dump read the config, so a project that made a
gate advisory and honestly recorded `skipped` was told its outcome should have been
`blocked`. `fixtures/advisory-gates-project/` is that case kept standing.

The procedure is written once, for any role, in
[`skills/gate-evaluation`](../skills/gate-evaluation/SKILL.md).
