"""Render `.delivery/generated/stages.resolved.yaml`."""

from __future__ import annotations

from typing import Any

import yaml


def render(resolved_stages: list[dict[str, Any]]) -> str:
    doc = {"schema_version": 1, "stages": resolved_stages}
    # allow_unicode: the resolved dump now carries each gate's criteria inline, and prose
    # written for a human to read is unreadable escaped to \uXXXX. This file exists so
    # somebody can see what their project runs.
    body = yaml.safe_dump(doc, sort_keys=False, default_flow_style=False, allow_unicode=True)
    if not body.endswith("\n"):
        body += "\n"
    return body
