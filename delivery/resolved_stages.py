"""Render `.delivery/generated/stages.resolved.yaml`."""

from __future__ import annotations

from typing import Any

import yaml


def render(resolved_stages: list[dict[str, Any]]) -> str:
    doc = {"schema_version": 1, "stages": resolved_stages}
    body = yaml.safe_dump(doc, sort_keys=False, default_flow_style=False)
    if not body.endswith("\n"):
        body += "\n"
    return body
