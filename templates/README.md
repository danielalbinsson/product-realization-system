# Templates

One template per artifact that [`lifecycle/stages.yaml`](../lifecycle/stages.yaml) declares
as a stage **output**. Twelve outputs, twelve files; `tools/validate.py` fails CI if a stage
declares an output with no template behind it, so this directory cannot fall behind the
lifecycle it serves.

Filenames are the artifact id with `.` replaced by `-`: the `intake.brief` output is
[`intake-brief.md`](intake-brief.md).

## What a template is for here

Not formatting. Each section exists because a gate criterion reads it, and the section
headings are the anchors the gate files cite in their `reads:` blocks. Filling the template
honestly is what passing the gate looks like; the gate is not a separate hurdle bolted on
afterwards.

That coupling runs both ways, and the second direction is the useful one: when a human
rejects an artifact for a reason no section asked about, the fix is a section here rather
than a longer role prompt. ADR-0006 classifies that case as `unplanned:quality-rejection`
and points at this directory.

## Conventions

- **Front matter** names the artifact id, the stage, the role that fills it, and the gate
  that reads it. It is there so a program can find the right template without a lookup
  table, and so an `artifact.produced` event can carry a `kind` that matches something real.
- **HTML comments are instructions to whoever fills the template** and are deleted on the
  way out. A filled artifact that still contains `<!-- -->` guidance has not been filled.
- **`satisfies:` notes** cite the gate criterion a section answers, as
  `<gate-id>/<criterion-id>`. They are the reason the section is not optional.
- **No project vocabulary.** A template that knows what language the project is written in,
  or what its deployment looks like, has leaked an assumption the core is not allowed to
  hold (ADR-0001). Anything project-specific comes from `.delivery/config.yaml` at fill
  time. This is what M2 measures.
- **No owner, organisation or repository name** (ADR-0004), including in examples.

## Overriding one

A project may replace any file here via `.delivery/overrides/templates/<name>.md`. Every
override is recorded as a `core.override_used` event, because an override is evidence that
the core was not general enough and the count is the measurement (ADR-0001). An override
that would be right for every project is a pull request against this directory instead.
