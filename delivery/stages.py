"""Resolve the core's `lifecycle/stages.yaml` against a project's `stages:` config block.

This is what `.delivery/generated/stages.resolved.yaml` is a dump of: for every stage the
core declares, the project's `enabled` / `gate.blocking` / `gate.thresholds` overlaid on top
of the core's definition, so a reader sees exactly what this project runs without holding
both files in their head (ADR-0001).
"""

from __future__ import annotations

from typing import Any

RELEASE = "release"


def effective_gate(
    stage: dict[str, Any],
    override: dict[str, Any] | None = None,
    spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The gate as this project actually runs it. Pure; returns a new mapping.

    The core's gate declaration with the project's `gate.blocking` and `gate.thresholds`
    overlaid (ADR-0001), the gate file's criteria inlined when `spec` is supplied, and the
    release clamp applied last (ADR-0005).

    This is a separate function because more than one caller needs the answer and they must
    not each compute it. `tools/validate.py` judged a recorded gate result's roll-up against
    the **core's** `blocking`, while `.delivery/generated/stages.resolved.yaml` showed the
    project's — so a project that legitimately made a gate advisory could not record an
    honest result for it: `blocking: false` with a skipped criterion rolls up to `skipped`,
    and validation demanded `blocked`. A result is judged against the policy its project
    runs, and that policy is computed here.
    """
    gate = dict(stage["gate"])

    if spec and spec.get("criteria"):
        gate["criteria"] = spec["criteria"]

    gate_override = (override or {}).get("gate") or {}
    if "blocking" in gate_override:
        gate["blocking"] = gate_override["blocking"]
    if "thresholds" in gate_override:
        gate["thresholds"] = {**gate.get("thresholds", {}), **gate_override["thresholds"]}

    if stage.get("id") == RELEASE:
        # Defense in depth (ADR-0005): the release gate is never advisory, no matter what
        # reached this function. `release_config_problems` has already rejected a config
        # that asks for it; this holds even when nothing did.
        gate["blocking"] = True

    return gate


def resolve(
    core_stages: list[dict[str, Any]],
    project_stages_cfg: dict[str, Any],
    gate_specs: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Return the resolved stage list. Pure: no filesystem, no printing.

    `gate_specs` maps a gate id to its loaded `gates/<id>.yaml`. When supplied, each gate's
    criteria are inlined into the resolved stage, which is the point of the dump: a reader
    sees what this project runs without opening a second file. The caller reads the files
    because this function does not touch a filesystem; omitting them leaves the `spec`
    pointer and nothing else.

    `tools/validate.py` has already rejected a project config that tries to disable the
    release stage or make its gate non-blocking (ADR-0005) — this function runs after that
    gate, never before it. The clamp below is a second, independent backstop: regardless of
    what a caller passes as `project_stages_cfg`, the release stage never resolves as
    disabled or non-blocking. One guard that is only ever exercised after another guard
    already passed is not known to be load-bearing; `tools/test_apply.py` calls this
    function directly with a deliberately-bypassing override to prove this one holds on its
    own.
    """
    resolved: list[dict[str, Any]] = []

    for stage in core_stages:
        sid = stage["id"]
        override = project_stages_cfg.get(sid) or {}

        enabled = override.get("enabled", True)

        gate = effective_gate(stage, override, (gate_specs or {}).get(stage["gate"].get("id")))

        if sid == RELEASE:
            # Defense in depth (ADR-0005): never resolve the release stage as skippable.
            # `effective_gate` has already clamped its `blocking`.
            enabled = True

        resolved.append(
            {
                "id": sid,
                "name": stage["name"],
                "purpose": stage["purpose"],
                "role": stage["role"],
                "inputs": stage["inputs"],
                "outputs": stage["outputs"],
                "enabled": enabled,
                "gate": gate,
                "human_decision": stage["human_decision"],
            }
        )

    return resolved
