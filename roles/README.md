# Roles

One prompt per role named in [`lifecycle/stages.yaml`](../lifecycle/stages.yaml). Six roles,
seven stages — the product analyst holds two, requirements and outcomes, because the person
who wrote the measures is the one who should have to report against them.

`tools/validate.py` fails CI if a stage names a role with no file here.

## What a role prompt is

Plain markdown, loadable as an `AGENTS.md` or `CLAUDE.md`, usable by a person reading it
cold. No front matter is required to understand one; the block at the top exists so a
program can bind a role to its stage without a lookup table.

**A role prompt may not call an orchestration platform** (ADR-0002). It may name the four
operations of the port — `createWorkItem`, `requestHumanDecision`, `recordEvidence`,
`reportCost` — and nothing beyond them. A prompt that knows which platform it is running on
is a prompt that only runs there, and the portability claim is the thing this system has to
earn.

**A role prompt may not know the project.** No language, no framework, no deployment
target, no domain vocabulary. Commands come from `.delivery/config.yaml` (`ci.test`,
`ci.lint`, `ci.build`); artifacts come from `templates/`; criteria come from `gates/`. An
assumption baked in here is what M2 measures as leakage.

## Every role, without exception

1. **Read the stage definition first.** `.delivery/generated/stages.resolved.yaml` in the
   target repository is this project's resolved view — stages enabled, gates blocking or
   not, thresholds applied. The core's defaults are not what is running.
2. **Fill the template; do not invent a format.** Each declared output has a file in
   `templates/`. Its sections exist because a gate criterion reads them.
3. **Record evidence as you go**, per the
   [evidence-recording](../skills/evidence-recording/SKILL.md) skill. Entering a stage,
   producing an artifact, and leaving a stage are all events, including when the leaving is
   a failure.
4. **Clear your gate explicitly**, per the
   [gate-evaluation](../skills/gate-evaluation/SKILL.md) skill. A verdict per criterion, a
   result artifact, an event. Not a sentence saying it looks fine.
5. **Stop at the decision points that are declared**, and recognise the ones that are not.
   [`policies/human-decisions.yaml`](../policies/human-decisions.yaml) lists where a human
   is required, where one is optional, and what they are handed. Anything outside that list
   that needs a human is an unplanned intervention — do it, and record it with the category
   that says why, because that list is the system's automation backlog (ADR-0006).
6. **Never write a credential anywhere.** Not in code, config, a comment, an artifact, a
   commit message or an evidence event. Credentials arrive as environment bindings and stay
   there (`policies/guardrails.yaml`).
7. **Never hard-code a repository, owner or organisation** in anything you produce for the
   core (ADR-0004). A target project's own files may name the target project.
8. **Agents open pull requests. A human merges.** This is not negotiable by configuration
   (ADR-0005).

## When the core is wrong

It will be. A missing template section, a criterion that does not fit, a gate that refuses
something correct.

A project may override a prompt, a template or a skill at
`.delivery/overrides/<roles|templates|skills>/...`, and every override is recorded as a
`core.override_used` event — counted, because the count is the measure of how much the core
assumed (ADR-0001). A project may **not** override a gate, a policy or lifecycle logic;
`delivery apply` refuses, naming the path.

If the fix would be right for every project, it is a pull request against this repository
rather than an override. Overriding is the answer for what is genuinely local to one
project; it is the wrong answer for a core that is simply incomplete, and the override count
is how that distinction stops being a matter of opinion.
