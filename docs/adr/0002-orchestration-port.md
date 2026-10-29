# ADR-0002 — The orchestration port

- **Status:** accepted
- **Date:** 2026-10-28
- **Milestone:** M0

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
| `requestHumanDecision` | put a decision with options in front of a human; block until answered |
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
