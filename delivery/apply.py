"""`delivery apply` — install the core into a target repository (ADR-0001).

Order of operations is the point of this module, not an implementation detail:

1. Validate the project config. Fail here and nothing below ever runs.
2. Scan and bound `.delivery/overrides/`. Fail here and nothing is written either.
3. Render the generated files and *check* whether they can be written (hand-edit /
   unknown-provenance detection) without writing anything.
4. Only once every check above has passed does anything touch the filesystem.

A partial failure between steps would leave the target repo in a state apply itself cannot
describe — "half-applied" is not a status `delivery status` can report.
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

CORE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CORE_ROOT / "tools"))
from validate import validate_target  # noqa: E402 — reuse the core's own checks, do not reimplement them

from delivery import evidence, overrides, safety
from delivery import provenance
from delivery import resolved_stages as resolved_stages_render
from delivery import stages as stage_resolve
from delivery import workflow as workflow_render

WORKFLOW_REL = Path(".github/workflows/delivery-gates.yml")
RESOLVED_STAGES_REL = Path(".delivery/generated/stages.resolved.yaml")
TRAIL_REL = Path(".delivery/evidence/trail.jsonl")
OVERRIDES_REL = Path(".delivery/overrides")


def core_version() -> str:
    return (CORE_ROOT / "VERSION").read_text(encoding="utf-8").strip()


def load_gate_specs(core_stages: list[dict]) -> dict[str, dict]:
    """Load each stage's `gates/<id>.yaml` so the resolved dump can inline its criteria.

    `validate_target` has already refused a stage whose spec is missing or malformed, so
    this runs after that gate and reads files known to be there.
    """
    specs: dict[str, dict] = {}
    for stage in core_stages:
        gate = stage.get("gate") or {}
        spec_rel = gate.get("spec")
        if not spec_rel:
            continue
        specs[gate["id"]] = yaml.safe_load((CORE_ROOT / spec_rel).read_text(encoding="utf-8"))
    return specs


def run_apply(target: Path, *, force: bool) -> int:
    problems, config = validate_target(target)
    if problems:
        print(f"apply: refused — {len(problems)} validation problem(s); nothing written\n")
        for p in problems:
            print(f"  {p}")
        return 1

    valid_overrides, violations = overrides.scan(target / OVERRIDES_REL, target=target, core_root=CORE_ROOT)
    if violations:
        print(f"apply: refused — {len(violations)} override violation(s); nothing written\n")
        for v in violations:
            print(f"  .delivery/overrides/{v.path}: {v.reason}")
        return 1

    escapes: list[str] = []
    for dest in (target / WORKFLOW_REL, target / RESOLVED_STAGES_REL, target / TRAIL_REL):
        try:
            safety.ensure_contained(target, dest)
        except safety.PathEscapeError as exc:
            escapes.append(str(exc))
    if escapes:
        print(f"apply: refused — {len(escapes)} path escape(s); nothing written\n")
        for e in escapes:
            print(f"  {e}")
        return 1

    cv = core_version()
    core_stages_doc = yaml.safe_load((CORE_ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))
    resolved = stage_resolve.resolve(
        core_stages_doc["stages"], config.get("stages") or {}, load_gate_specs(core_stages_doc["stages"])
    )

    workflow_body = workflow_render.render(config, resolved)
    resolved_body = resolved_stages_render.render(resolved)

    plans = [
        provenance.plan_write(target / WORKFLOW_REL, workflow_body, cv, force=force),
        provenance.plan_write(target / RESOLVED_STAGES_REL, resolved_body, cv, force=force),
    ]
    blocked = [p for p in plans if not p.ok]
    if blocked:
        print(f"apply: refused — {len(blocked)} generated file conflict(s); nothing written\n")
        for p in blocked:
            print(f"  {p.blocked_reason}")
        print("\nUse --force to overwrite, or restore the file to its generated form and re-run.")
        return 1

    # Every refusal above happens before this line. Nothing has been written yet.
    for plan in plans:
        provenance.commit(plan)

    trail_path = target / TRAIL_REL
    evidence.ensure_trail(trail_path)

    project_key = config["project"]["key"]
    run_id = evidence.new_run_id()

    for plan in plans:
        if plan.forced:
            event = evidence.base_event(
                project=project_key, run=run_id, event_type="core.generated_file_overwritten", core_version=cv
            )
            event["artifact"] = {"kind": "generated-file", "path": str(plan.path.relative_to(target))}
            evidence.append(trail_path, event)

    for rel in valid_overrides:
        rel_str = str(rel)
        digest = evidence.digest_of_file(target / OVERRIDES_REL / rel)
        if evidence.override_digest_known(trail_path, rel_str, digest):
            # This exact content has been recorded for this override before — including if it
            # was recorded, changed, and reverted — so re-recording it now would make the usage
            # count track how many times apply ran, not how many overrides exist, which is the
            # exact thing ADR-0001 needs the count to resist.
            continue
        event = evidence.base_event(
            project=project_key, run=run_id, event_type="core.override_used", core_version=cv
        )
        event["override"] = rel_str
        event["artifact"] = {"kind": "override", "path": rel_str, "digest": digest}
        evidence.append(trail_path, event)

    print(f"apply: installed core {cv} into {target}")
    print(f"  workflow:        {WORKFLOW_REL}")
    print(f"  resolved stages: {RESOLVED_STAGES_REL}")
    print(f"  overrides used:  {len(valid_overrides)}")
    return 0
