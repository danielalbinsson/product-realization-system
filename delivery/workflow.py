"""Render `.github/workflows/delivery-gates.yml` for a target repository.

One step per *enabled* stage, named after that stage's gate id, so disabling a stage in
`.delivery/config.yaml` removes its step from the generated workflow rather than leaving a
gate that always passes. Stages whose gate `kind` includes "automated" run the project's own
`ci.test` / `ci.lint` commands; checklist-only gates (discovery, requirements, architecture,
release, outcomes) are not CI-automatable today, so their step records that the gate is
tracked by the evidence trail and human decision rather than claiming a CI check that does
not exist.

What this does not attempt: mapping `ci.runtime` (a free-form string like `node-22`) to a
concrete `actions/setup-*` step. `config/config.schema.json` does not constrain `runtime` to
a known set, and there is no CI workflow template in the core to resolve it against —
`gates/` now holds each gate's criteria, not workflow fragments. `ci.install` is assumed
self-sufficient on `ubuntu-latest`.
"""

from __future__ import annotations

from typing import Any

import yaml


def render(config: dict[str, Any], resolved_stages: list[dict[str, Any]]) -> str:
    repo = config["repository"]
    ci = config.get("ci") or {}

    steps: list[dict[str, Any]] = [{"uses": "actions/checkout@v4"}]

    install = ci.get("install")
    if install:
        steps.append({"name": "Install dependencies", "run": install})

    for stage in resolved_stages:
        if not stage["enabled"]:
            continue
        gate = stage["gate"]
        step_name = f"{stage['id']} gate: {gate['id']}"

        if "automated" in gate["kind"]:
            run_parts = [cmd for cmd in (ci.get("test"), ci.get("lint")) if cmd]
            run = " && ".join(run_parts) if run_parts else f'echo "no ci.test/ci.lint configured for {stage["id"]}"'
        else:
            run = (
                f'echo "{step_name} is a checklist gate -- tracked in .delivery/evidence, '
                f'not asserted by CI"'
            )

        steps.append({"name": step_name, "run": run})

    workflow = {
        "name": "delivery-gates",
        "on": {
            "push": {"branches": [repo["default_branch"]]},
            "pull_request": None,
            "workflow_dispatch": None,
        },
        "permissions": {"contents": "read"},
        "jobs": {
            "gates": {
                "name": "delivery lifecycle gates",
                "runs-on": "ubuntu-latest",
                "steps": steps,
            }
        },
    }

    body = yaml.safe_dump(workflow, sort_keys=False, default_flow_style=False, allow_unicode=True)
    body = body.replace("pull_request: null", "pull_request:").replace("workflow_dispatch: null", "workflow_dispatch:")
    if not body.endswith("\n"):
        body += "\n"
    return body
