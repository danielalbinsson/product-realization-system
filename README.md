# product-realization-system

A reusable, automated software delivery system. It carries a full product lifecycle —
discovery through outcomes — as **executable assets** rather than as a written methodology,
and is **installed into** a target repository rather than copied into it.

Owned by Product Realization. Status: **M0 — foundations**. Not yet usable; see
[docs/milestones.md](docs/milestones.md).

## The claim this repository has to earn

> It can be applied to another repository without copying a bespoke setup, and without
> inheriting the previous project's assumptions.

Everything in the layout below bends around that one sentence. The test of it is not an
argument, it is M2: applying the system to a second, differently-shaped project and
measuring **how many lines of the core had to change**. A core that needs surgery to accept
project B has leaked project A's assumptions, and that number is reported rather than
smoothed over.

## Layout

| Path | What lives here | Changes per project? |
|---|---|---|
| `lifecycle/` | the seven stages as declarative definitions | no |
| `roles/` | agent role prompts | no |
| `skills/` | portable skill packages | no |
| `templates/` | problem brief, requirements, ADR, test plan, release note, outcome report | no |
| `gates/` | CI workflow templates, review checklists, security-review spec | no |
| `policies/` | approval rules, guardrails, spend rules | no |
| `evidence/` | event schema and the ledger generator | no |
| `adapters/` | orchestration and forge bindings | no |
| `config/` | the schema that target-repo configuration must satisfy | no |
| `tools/` | the checks that keep the above honest | no |
| `tests/` | cases the checks are themselves tested against | no |

And in the **target** repository, the only project-specific surface:

```
<target-repo>/
  .delivery/
    config.yaml        # the one file that differs between projects
    overrides/         # project-specific prompt/template overrides, if any
    evidence/          # this project's evidence trail (JSONL)
```

## Architecture decisions

The design is recorded as ADRs, not as prose in this README. Read them in order:

- [ADR-0001 — the core/config seam](docs/adr/0001-core-config-seam.md)
- [ADR-0002 — the orchestration port](docs/adr/0002-orchestration-port.md)
- [ADR-0003 — the evidence trail is the measurement system](docs/adr/0003-evidence-trail.md)
- [ADR-0004 — no hard-coded repository identity](docs/adr/0004-no-hardcoded-identity.md)
- [ADR-0005 — the human release decision is not configurable](docs/adr/0005-release-decision-is-non-configurable.md)

## What is deliberately not here yet

M0 fixes the architecture, the evidence schema, and the checks. It does **not** implement
the stages, the `apply` CLI, or the adapters — those are M1, and building them before the
seam is agreed is how the seam gets ignored. `lifecycle/stages.yaml` declares the seven
stages and their contracts; the implementations behind them are stubs.
