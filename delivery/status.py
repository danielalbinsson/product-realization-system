"""`delivery status` — report installed core_version vs. the core's VERSION, the enabled
stages, and the count of overrides in use. Read-only: does not run full schema validation
(that is `delivery validate`'s job) and never writes anything."""

from __future__ import annotations

from pathlib import Path

import yaml

from delivery.apply import CORE_ROOT, OVERRIDES_REL, core_version
from delivery import overrides
from delivery import stages as stage_resolve


def run_status(target: Path) -> int:
    config_path = target / ".delivery" / "config.yaml"
    if not config_path.is_file():
        print(f"status: {config_path} not found")
        return 1

    doc = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    installed = doc.get("core_version", "<unknown>")
    current = core_version()

    core_stages_doc = yaml.safe_load((CORE_ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))
    resolved = stage_resolve.resolve(core_stages_doc["stages"], doc.get("stages") or {})

    valid, violations = overrides.scan(target / OVERRIDES_REL, target=target, core_root=CORE_ROOT)

    project_key = (doc.get("project") or {}).get("key", "<unknown>")
    print(f"project:      {project_key}")
    upgrade_note = "" if installed == current else "  (core has a newer version — upgrade available)"
    print(f"core_version: installed={installed} current={current}{upgrade_note}")
    print("stages:")
    for s in resolved:
        flag = "enabled " if s["enabled"] else "disabled"
        print(f"  {s['id']:<14} {flag}  gate={s['gate']['id']} blocking={s['gate']['blocking']}")

    override_note = ""
    if violations:
        override_note = f"  ({len(violations)} rejected — run `delivery validate` for detail)"
    print(f"overrides in use: {len(valid)}{override_note}")
    return 0
