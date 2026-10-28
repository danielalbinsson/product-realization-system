"""Bound `.delivery/overrides/` to what ADR-0001 actually permits.

`.delivery/overrides/` may override a prompt or a template by filename, and nothing else.
An override targeting a gate, a policy, or lifecycle logic is rejected with the path named.
The bound is a directory allowlist: an override's path, relative to the overrides root,
must fall under one of the core directories that hold prompts or templates. Everything else
— `gates/`, `policies/`, `lifecycle/`, `tools/`, `config/`, `evidence/`, `adapters/`, or a
file dropped directly in the overrides root with no core directory to anchor it — is refused.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# Prompts live under roles/ (agent role prompts) and skills/ (portable skill packages);
# templates live under templates/. Everything else in the core's layout is logic, policy, or
# schema, not a prompt or template, and ADR-0001 draws the override line exactly there.
ALLOWED_OVERRIDE_ROOTS = ("roles", "templates", "skills")


@dataclass
class OverrideViolation:
    path: Path  # relative to .delivery/overrides/
    reason: str


def _relative_root(rel: Path) -> str | None:
    return rel.parts[0] if rel.parts else None


def scan(overrides_dir: Path) -> tuple[list[Path], list[OverrideViolation]]:
    """Walk `.delivery/overrides/`, splitting entries into valid and rejected.

    Returns `(valid, violations)`, both holding paths relative to `overrides_dir`. `valid`
    is every file apply will treat as a real override; `violations` is everything that would
    have let a project override logic, policy, or a gate, each with the reason it was
    refused.
    """
    valid: list[Path] = []
    violations: list[OverrideViolation] = []

    if not overrides_dir.is_dir():
        return valid, violations

    for path in sorted(overrides_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(overrides_dir)
        root = _relative_root(rel)

        if root is None or len(rel.parts) < 2:
            violations.append(
                OverrideViolation(rel, "not namespaced under a prompt or template directory (roles/, templates/, skills/)")
            )
            continue

        if root not in ALLOWED_OVERRIDE_ROOTS:
            violations.append(
                OverrideViolation(
                    rel,
                    f"'{root}/' is core logic/policy, not a prompt or template — overrides may only "
                    f"target {', '.join(ALLOWED_OVERRIDE_ROOTS)}",
                )
            )
            continue

        valid.append(rel)

    return valid, violations
