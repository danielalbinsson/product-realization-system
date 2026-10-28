# ADR-0001 — The core/config seam

- **Status:** accepted
- **Date:** 2026-10-28
- **Milestone:** M0

## Context

The system must be applicable to a new repository without copying a bespoke setup. The
failure mode we are designing against is the ordinary one: the first project's assumptions
get baked into the shared parts, the second project needs "just one small change" to the
core, and within three projects the core is a pile of conditionals keyed on project name.

## Decision

The system separates into exactly two things, and there is no third category.

**The core** is everything in this repository. It is versioned, it is installed, and it is
identical across every project that uses it. It may not contain the identity, the layout,
the toolchain, or the vocabulary of any particular project.

**The project configuration** is a single directory in the target repository,
`.delivery/`, containing one declarative file, `config.yaml`, that must satisfy
[`config/config.schema.json`](../../config/config.schema.json). Everything a project needs
to say about itself is said there.

Installation is `delivery apply`, which reads `.delivery/config.yaml` and generates the
glue — CI workflow files, role bindings, gate configuration — into the target repo.
Generated files carry a provenance header naming the core version that produced them, and
are never hand-edited; editing one is a bug report against the core.

Upgrading a project is bumping `core_version` in `config.yaml` and re-running `apply`. It
is not a merge.

## Consequences

**The escape hatch is bounded and visible.** `.delivery/overrides/` may override a prompt
or a template by filename. It may not override logic, gates, or policy. Every override is
an admission that the core was not general enough, so `apply` records each one as an
evidence event of type `core.override_used` — overrides are *counted*, which makes the
leak measurable instead of invisible.

**A new stage, gate, or role is a core change.** Projects cannot invent their own. This is
deliberate and it will be annoying at least once; the alternative is per-project forks.

**This decision is falsifiable at M2.** The core-diff required to accept project B is the
headline number of that milestone. If it is large, this ADR was wrong, and the honest
response is to supersede it rather than to explain it away.

## Alternatives rejected

**Template repository / `degit` copy.** Simple, and the industry default. Rejected because
a copy has no upgrade path: improvements made on project three never reach project one, and
the "system" becomes the union of its forks.

**Core as a git submodule.** Keeps one source of truth, but drags submodule ergonomics into
every target repo and still leaves project-specific wiring uncontained. The `apply` +
`core_version` pair gets the same guarantee without the sharp edges.
