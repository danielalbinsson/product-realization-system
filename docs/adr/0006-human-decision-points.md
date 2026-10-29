# ADR-0006 — Human decision points are declared, and unplanned ones are the measurement

- **Status:** accepted
- **Date:** 2026-10-28
- **Milestone:** M1

## Context

ADR-0003 makes `human.intervened` the event that answers *what should we automate next*,
and says that **where** a human was needed is the finding rather than the count.

That is only true if the intended intervention points are written down. Today they are not.
`lifecycle/stages.yaml` declares two — `approve-measures` and `approve-release` — and
`policies/guardrails.yaml` separately lists seven actions that require a human decision. The
two lists have never been reconciled, and there is no statement anywhere about where a human
*may* be involved without that being a failure.

The consequence is that every `human.intervened` event looks alike on the trail. A sponsor
approving a release and a sponsor fixing something the system could not do produce the same
event type, and the first is the system working exactly as designed while the second is the
only one worth acting on. A ledger built on that trail can report "eleven interventions",
which is a number with no decision attached to it.

There is a second failure in the same place, and it is the more expensive one. If the
planned points are not written down, nobody can tell when the system has quietly stopped
asking. A release that went out without an approval and a release that was approved both
leave a merged pull request behind.

## Decision

**Human decision points are declared in one place, in three classes, and every intervention
carries a code saying which it was.** The list is
[`policies/human-decisions.yaml`](../../policies/human-decisions.yaml); this ADR is its
reasoning.

**1. Stage decisions — required, at a fixed point.** The two the lifecycle already declares:
`approve-measures` and `approve-release`. The stage does not exit until the decision is
answered. `approve-release` is additionally non-configurable (ADR-0005).

**2. Policy decisions — required, on an action, at any stage.** Derived from
`policies/guardrails.yaml`: spending beyond the cap, accessing client data, making an
external commitment, creating or reconfiguring a repository. An agent that needs one stops
where it stands.

`merge_pull_request` and `deploy_or_release` are deliberately *not* a third approval. They
are the execution of `approve-release`, and giving them their own decision id would
double-count the single most important intervention in the system — making the headline
measure worse the more correctly the system behaves.

**3. Optional consultations — a human may be invited; the lifecycle proceeds without one.**
Three: the discovery evidence base, the architecture approach, and the interpretation of an
outcome. This class exists for a narrow reason: without it, a sponsor who usefully weighed in
on an ADR is recorded as the system having failed to cope. Declaring the invitation makes the
appearance *expected*, which is different from both *required* and *unplanned*.

**Every required decision declares the evidence pack the human is handed.** Not a link to the
branch: the specific artifacts, the specific gate results, and — for `approve-release` — the
slice of the evidence trail showing every blocking gate's verdict on the commit being
released. "All prior gates passed" is a criterion the human should be able to *see* rather
than be told. A decision request that arrives without its pack is itself a defect, because
the human either rubber-stamps it or goes and assembles the pack by hand, and both of those
are worse than the system not having asked.

**`human.intervened.reason` starts with a classification code**, then an em dash, then free
text for a human:

```
decision:approve-release — approved; rollback path exercised in staging first.
consult:architecture-approach — sponsor asked for the managed option over self-hosting.
unplanned:gate-false-positive — verification passed, but AC-3's test asserted nothing.
```

Anything the codes do not cover is `unplanned:<category>` against a fixed taxonomy of eight,
each of which exists because the *response* to it differs. The two highest-severity
categories are `gate-false-positive` (a gate passed something a human then caught — a defect
escape, and the strongest evidence a gate's criteria are wrong) and `quality-rejection` (a
standard is being applied that no template or gate encodes).

`scope-change` is in the taxonomy with severity `none`, and that is the entry doing the most
work. A human changing their mind about the goal is the work being work, not a system
failure; counting it alongside the others produces a metric that improves when the system
stops listening.

## Consequences

**The ledger gains a dimension it could not previously compute.** Interventions split into
planned, expected and unplanned, and the unplanned ones split by category with a named
response each. "Eleven interventions" becomes "two approvals, one consultation, and eight
unplanned — six of them one gate's false positives", which is a backlog.

**The reason prefix is a convention, not a schema constraint.** `evidence/schema/event.schema.json`
is fixed at M0 and `reason` is free text there; this ADR does not change it. An unprefixed
reason stays legal and counts as `unplanned:uncategorised`. The trail is append-only, so a
convention introduced today cannot be applied to events already written, and rejecting an
unprefixed event would lose the intervention rather than classify it. If M2 shows the
convention holds in practice, promoting it to a pattern in the schema is a cheap follow-up
with real data behind it. Doing it now would be guessing at the shape of codes nobody has
written yet.

**A rising `uncategorised` count is a finding about this ADR**, not about the system it
describes. The same goes for `other`-shaped behaviour inside any category: a taxonomy whose
largest bucket is the leftovers has not been validated, it has been written.

**`becomes_required_when` on the architecture consultation is deliberately a judgement.** It
reads "would be expensive to reverse after release", which an architect evaluates and
records. If M1 shows that judgement being made identically every time, the condition is
mechanical and belongs in `stages.yaml` as a third stage decision. If it is made differently
every time, promoting it would have been wrong. That is a question M1's trail answers and
today's design cannot.

**`tools/validate.py` reconciles this file with `lifecycle/stages.yaml`.** A stage that
declares a `human_decision` with no entry here, or an entry here naming a stage decision the
lifecycle does not declare, fails CI. Two lists of required approvals that can drift apart
are how a system ends up asking for an approval nobody tracks, or tracking one it never asks
for.

## Alternatives rejected

**Leave the points in `stages.yaml` and the guardrails list as they are.** The status quo.
It is not wrong, it is incomplete in a way that is invisible: both lists are correct and
neither is reconciled with the other, so the gap only appears when someone tries to count.

**A single flat list of "approvals".** Simpler, and it loses the distinction the measurement
rests on. A required stage gate, a guardrail firing on an action, and a sponsor choosing to
look at an ADR are three different facts about the system, and averaging them produces a
number that moves for reasons nobody can name.

**Make the reason field a strict enum in the schema.** Clean, machine-checkable, and it
would force every intervention into a category chosen before a single real one had been
observed. The free text after the code is where the next category comes from; an enum would
throw exactly that away, and a schema bump cannot be applied to a trail that is already
written.

**Count interventions without classifying them.** What ADR-0003 already implies would happen
by default. It yields a number that goes down when the system asks less — including when it
asks less than it should.
