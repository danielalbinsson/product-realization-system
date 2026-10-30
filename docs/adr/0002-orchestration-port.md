# ADR-0002 — The orchestration port

- **Status:** accepted — **amended 2026-10-29 (M1-10)**, see *Amendment: human decisions are
  two-phase*. The amendment changes one operation's contract; the decision to have a narrow
  port, and the rest of its shape, stand.
- **Date:** 2026-10-28
- **Milestone:** M0 (amended at M1)

## Context

Paperclip is the initial orchestration platform. It is not the product. The sponsor asked
for a clear statement of which assets we own and can run elsewhere, and which are rented.

Rented, as currently understood: agent identity and hiring, run scheduling, the task graph,
human decision cards, budget caps and spend tracking, recurring routines, and issue
documents used as artifact storage.

Owned, and plain files: role prompts, skills, templates, lifecycle definitions, CI gates,
the evidence schema, the ledger generator, and the `apply` CLI.

## Decision

All orchestration access goes through a **narrow port** of four operations. No lifecycle
definition, role prompt, gate, or template may call an orchestration platform directly.

| Operation | Contract |
|---|---|
| `createWorkItem` | create a unit of work with a parent, return a stable id |
| `requestHumanDecision` | put a decision with options in front of a human; ~~block until answered~~ **two-phase since M1-10 — see the amendment below** |
| `recordEvidence` | append an event to the evidence trail (see ADR-0003) |
| `reportCost` | attach a cost sample to the current work item |

Four operations is a deliberate floor, not a starting point. Each addition is a new
dependency on the platform and needs its own ADR entry.

**M1 ships one adapter — Paperclip — and the port.** A second adapter is not built in M1.
Writing two adapters against an unexercised interface produces two implementations of a
guess; the port's shape is not knowable until something real has run through it.

**M2 ships a minimal local/CLI adapter** — files and terminal prompts, no platform — once
project B has shown which parts of the port were wishful thinking. That adapter is what
converts "portable" from a claim into a demonstration.

**This is enforced, not promised.** [`tools/check_containment.py`](../../tools/check_containment.py)
fails CI if anything outside `adapters/` imports an adapter module, references a platform
API path, or reads a `PAPERCLIP_*` environment variable. The check runs from the first
commit, so the rule cannot be violated and then discovered later.

**What `check_containment.py` catches, precisely.** For `.py` files the check parses the
source into an AST and catches platform access written **statically** — in any form the
parser can resolve at analysis time, regardless of where it appears: an import nested in a
function, a branch, or a `try`; a dynamic import by a literal module name
(`importlib.import_module(...)`, `__import__(...)`); an environment-variable name or API
path assembled from string literals the parser can fold at compile time
(`"PAPERCLIP_" + "API_KEY"`, an f-string with only literal parts). It does not and cannot
catch platform access assembled at runtime — a name read from a variable, a config file, an
environment lookup, a decode step, or `getattr` indirection defeats any static analysis, and
the general case is undecidable: a check that caught one more such shape would still lose to
the next one someone writes. Claiming otherwise would make the gate look stronger than it is.
Deliberate runtime assembly is a code-review question, not a CI question, and
`tools/test_containment.py` pins both halves of this claim with tests: that statically
expressed access, in any syntactic form, is caught, and that genuinely runtime-assembled
access is not.
## Amendment: human decisions are two-phase (M1-10, 2026-10-29)

**What was wrong.** `requestHumanDecision` said *block until answered*. The Engineer that
built the Paperclip adapter at M1-3 reported that it could not honour that, and it was
right. Paperclip has no call that blocks: an agent runs in short heartbeats, asking a human
something means saving a decision record and returning control, and the answer arrives by
**waking a later run**, not by a function call returning. There is no call stack to suspend
across that gap.

What the adapter shipped instead was a poll loop with a sleep and a one-hour timeout, which
reproduces "blocks until answered" only for the slice of cases where the human answers
while that one process happens to still be alive. The Reviewer measured it: up to ~1,800
HTTP polls holding a thread open for a question a person might answer tomorrow.

The leak is in the port, not the adapter. "Block until answered" is true of a hypothetical
synchronous platform and of nothing we are going to build against — the M2 local/CLI
adapter has the same shape the moment the person at the keyboard is not there right now.

**The amended contract.** `requestHumanDecision` is one operation in two phases:

| Phase | Contract |
|---|---|
| `open_human_decision` | put the decision in front of a human; return a **durable handle** immediately. Never blocks, for any adapter. Takes a caller-supplied `request_key` naming the attempt |
| `resume_human_decision` | the answer, or `None` if the human has not answered yet. One call, no loop. Never blocks |

Four things make this more than a renaming:

1. **The handle is durable, not in-memory.** `open_human_decision` writes it to the evidence
   trail as `human.decision_requested`, and `pending_decisions(trail)` reads it back. A
   handle that only exists in the memory of the process that asked cannot be resumed by the
   process that is actually handed the answer, which is every process that matters here.
   This is the whole amendment; the rest is bookkeeping.
2. **`resume` is idempotent.** It is designed to be called on every later run until the
   answer arrives, so `human.decision_answered` is recorded exactly once per decision.
   Recording it per call would make the ledger's human-intervention count measure polling
   frequency — the same defect shape as the override count that counted `apply` runs
   instead of overrides (ADR-0001), which this programme has now shipped twice.
3. **Blocking is refused, not merely discouraged.** `OrchestrationPort.supports_blocking`
   is `False` by default and `await_human_decision` raises `BlockingNotSupported` unless an
   adapter opts in. The in-memory fake opts in because it honestly can; the Paperclip
   adapter does not. A rule that lives only in a docstring is the thing this programme keeps
   finding out the hard way, so this one is a control.
4. **The attempt has an explicit identity: `request_key`.** Added by PRO-18, before this
   amendment merged — see *Decision-attempt identity* below. The first three points are the
   split itself; this is what makes the split survive being called twice.

### Decision-attempt identity: `request_key` (PRO-18, 2026-10-29)

Splitting the call raised a question the blocking version never had to answer: when a later
run calls `open_human_decision` again, is it **retrying the attempt already in flight**, or
**opening a new one**? Nothing in the signature said. Identity was inferred from the
question's wording — the Paperclip transport hashed the prompt and option ids into the
interaction's `idempotencyKey` — and that inference is wrong in both directions. Both were
reproduced against a control plane that deduplicates the way the real one does:

- **A retry looked new.** The platform correctly returned the existing interaction, but the
  port recorded a *second* `human.decision_requested` against that one id. `tools/validate.py`
  rejects a reused decision id, so an ordinary retry across runs produced an **invalid
  evidence trail** — the artefact this programme's claims rest on.
- **A new attempt looked like a retry.** `approve-release` asks the same sentence every time.
  An approval opened after a rejection and rework hashed to the key of the approval given for
  the *previous* candidate, so the platform handed back the already-answered card and
  `resume_human_decision` returned the old approval on its first call. **A changed release
  would have shipped on an approval nobody gave it** — ADR-0005's one unconditional guarantee,
  defeated by a hash.

So the attempt's identity is now **stated, not derived**. `open_human_decision` requires a
`request_key`; it travels through the adapter to the platform's idempotency key and is
written into the trail on the handle. Same key is one attempt — one handle, one request
event, however many runs retry it. A different key is a different attempt — a decision of its
own that the human must answer again, however identical the words.

Three properties this has to hold, and does:

- **Required, not defaulted.** There is no value the port could pick: deriving it from the
  question is the defect above, and generating one per call makes every retry a duplicate.
  Only the caller knows which it is doing.
- **Enforced in two places, for different failures.** The port checks the *trail* before
  opening, so the guarantee holds even for an adapter whose platform has no deduplication at
  all (the in-memory fake is deliberately one such). The transport makes it the
  *idempotencyKey*, so a retry that gets past the trail check — a run that died before
  writing, two runs racing — still lands on one interaction and leaves the human one card.
- **Checked against its own collisions, whatever the timing.** A key too coarse to tell two
  decisions apart would hand the second caller the first one's handle, and a human would
  answer a question nobody asked them. The key cannot detect that itself, so reopening one key
  with a different question raises rather than silently returning the wrong decision — and it
  raises whether the two opens are a day apart or concurrent. The first version of this check
  only covered the sequential order: two runs racing one key both got past the pre-open trail
  check, and the one that lost the append race was handed the winner's handle unexamined. A
  guard whose reach depends on scheduling is not a guard, so the reconciliation path applies
  the same check before it returns. The cost of raising there is a decision already opened on
  the platform with no request event behind it — one stray card a human can ignore, against an
  answer recorded as the answer to a question it was not given.
- **The whole context is identity, not just the words (PRO-19).** `work_item` and `stage` are
  written to the handle exactly like `prompt` and `option_ids` are, and a key reused across two
  different work items or stages is the same caller mistake as a key reused across two
  different questions — `approve-release:attempt-1` naming two different releases, say, because
  the caller forgot to fold the commit into the key. The collision check compares all four
  fields, work item and stage included, against the *resolved* work item (`work_item or
  self._current_work_item`), because that is what is actually recorded on the handle. The
  comparison is exact, which settles a case worth stating rather than leaving implicit: a retry
  that omits `stage` when the recorded attempt had one is a mismatch, not a match with a
  wildcard — a caller that cannot repeat its own context has not shown it is replaying the same
  attempt.

**Choosing the key belongs to the caller**, and to the caller's own notion of what makes an
attempt distinct — for `approve-release` that is the commit being released and the rework
cycle, never the sentence put to the human. `policies/human-decisions.yaml` carries that
guidance per decision point, so it is not left to each role prompt to invent.

### Decision-attempt crash recovery: `idempotent_request_key` (PRO-19, 2026-10-29)

The trail check above protects a *request event* from being duplicated. It does not protect
the *platform decision* itself from being duplicated, and an earlier version of this document
claimed it did — that claim is withdrawn here, because the gap it hid is real: `open_human_
decision` calls the adapter, the adapter succeeds in creating a decision on the platform, and
only then does the port append `human.decision_requested` to the trail. A crash in that window
— the process killed, the machine lost — leaves a real decision on the platform with nothing
in the trail recording it. A retry calls `recorded_request`, correctly finds nothing, and calls
the adapter again. Whether that is safe depends entirely on the platform, not on anything the
port does:

- If the platform deduplicates on `request_key`, the second call resolves to the *same*
  decision. The window closes without the port's help — this is what the Paperclip transport's
  deterministic `idempotencyKey` (derived from `request_key` and the issue id) gives it.
- If it does not, the second call mints a second, unrelated decision and orphans the first. If
  a human had already answered the orphan, that answer is lost, unrecoverably, and the trail
  that results still validates clean — nothing about it looks wrong.

So this is a capability an adapter must *state*, not one the port may assume: `OrchestrationPort
.idempotent_request_key` (backed by the class attribute `_idempotent_request_key`, same shape as
`supports_blocking`/`_supports_blocking`) is `False` by default, and an adapter sets it `True`
only if its platform actually guarantees dedup on `request_key`. `PaperclipAdapter` sets it
`True` for the reason above. `FakeAdapter` deliberately leaves it `False` — it stands in for a
platform with no idempotency mechanism at all, the weakest thing the port has to hold against,
and a fake that deduped here would hide a port that did not (the same reason `FakeAdapter`
mints a fresh decision id on every `_do_open_human_decision` call rather than keying off
`request_key`).

**Binding for the M2 local/CLI adapter**, since this is the ADR that commits to building it and
no later document is guaranteed to be read first: it must either (a) declare
`_idempotent_request_key = True` and back that with an actual dedup mechanism — for an adapter
whose "platform" is the local filesystem, this plausibly means keying a decision file's name
off `request_key` so creating it twice is a no-op — or (b) leave it `False` and accept that a
crash between its platform call and the trail append can orphan a decision. Shipping it with
no dedup mechanism *and* `True` is the one combination that is not acceptable, because it is
the one that claims a guarantee it does not hold.

**Lifecycle consequence, which belongs to the stage runners and is recorded here because
nothing else exists to record it in yet:** a stage that reaches a human decision point
**pauses and returns**. It does not wait. Resuming is re-entry on a later run —
`pending_decisions` → `resume_human_decision` → carry on — not continuation of a suspended
call. A runner that blocks is a runner that cannot be resumed, which is the thing this
amendment exists to prevent. Whichever ADR covers the runners should restate this as its
own decision rather than inherit it by reference.

**Is this a fifth operation?** It is five methods and four operations, and the distinction
is worth defending rather than asserting: `open` and `resume` are two halves of one
question put to one human, not two capabilities. Splitting one operation into the two
phases a platform actually has is the opposite of widening the port — the floor of four is
there to stop us absorbing Paperclip's model, and this amendment removes an assumption that
was never Paperclip's to begin with. A genuine fifth operation still needs its own entry.

**Evidence consequence.** Two event types are added to `evidence/schema/event.schema.json`:
`human.decision_requested` and `human.decision_answered`, correlated by `decision.id` and
carrying the attempt's `decision.request_key`. `tools/validate.py` enforces the correlation:
an answer with no request is rejected, a decision answered twice is rejected, an answer
naming an option that was never offered is rejected, one request key opening two different
decisions is rejected, an answer carrying another attempt's key is rejected, and
requested-with-no-answer is **accepted** because that is what a paused run looks like. The
asymmetry mirrors `stage.entered`/`stage.exited`.

Two attempts whose prompts are word-for-word identical are explicitly **accepted** — that is
a re-approval after rework, which is ordinary, and a rule strict enough to reject it would
make the trail unable to record the sequence this system is most required to get right.

`human.intervened` keeps its existing meaning and is *not* emitted for these. A decision the
system was designed to stop and ask for is a `decision_*` pair; `human.intervened` is a
human stepping in where the system did not ask. ADR-0006 draws that line in policy and
PRO-9's classifier reads it from `policies/human-decisions.yaml`; this makes the same line
structural. **The ledger must count an answered decision as a designed-in intervention and
must not double-count it alongside a `human.intervened` event** — that work lands with the
stage runners, because until a runner emits one of these no trail contains any.

**On the schema being "fixed at M0".** This is the third additive change to a schema whose
freeze was supposed to make projects A and B comparable, and two prior findings noted it has
a history of edits rather than a versioning story. The rule, stated here and to be written
properly into ADR-0003 at M2: **appending an event type does not bump `schema_version`,
because a reader that does not know a type skips it. Removing a type, renaming one, or
adding a required field to an existing one does.** That rule is now in the schema's own
description.

By that rule, PRO-18's `decision.request_key` — a *required* field on an existing object —
would need a version bump. It does not get one, and the reason is worth stating rather than
assuming: the `decision` object and both event types that carry it are introduced by this
same amendment and have never existed in a trail anyone has written. Tightening them before
they ship costs nothing, and this is the last moment at which that is true. The rule applies
in full the day this merges.

**What this costs.** Every caller of a human decision gets more complicated: two calls, a
handle to persist, and a pause the caller has to be able to come back from. That is a real
price and it is the correct one — the alternative was a contract that one adapter faked and
the next one would have faked differently.

## Consequences

The port is the honest boundary of our IP: everything above it we own outright, and the
cost of leaving Paperclip is the cost of one adapter. M3 publishes that as a verified
portability map with the swap cost named.

`recordEvidence` is in the port but its storage is not: the trail is JSONL in the target
repository (ADR-0003), so evidence survives the platform by construction. The adapter
decides whether to *also* mirror an event to the platform.

Deferring the second adapter is a real risk, accepted knowingly: an interface with one
implementation is usually shaped like that implementation. The mitigation is that the port
is four operations wide, so being wrong is cheap to correct. If M2 shows the port leaked
Paperclip's model, that is a finding and gets written down.

## Alternatives rejected

**No port — call Paperclip directly.** Fastest to M1, and it would make the portability
claim untestable. The sponsor asked specifically for the owned/rented split; a system that
cannot name its own boundary has not answered the question.

**A full abstraction layer over the platform.** Mirroring the task graph, approvals, budget
model and routines behind our own interfaces is a second platform, built on speculation,
paid for before any evidence that we will ever swap.
