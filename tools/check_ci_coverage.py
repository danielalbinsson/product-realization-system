#!/usr/bin/env python3
"""Fail if a tools/test_*.py or tools/check_*.py file exists but CI never runs it.

PRO-7's CI was green on a PR that added tools/test_containment_bypass.py — a test proving a
real defect — because nothing in .github/workflows/ci.yml ran it. Thirteen steps ran; that
test was not one of them. A test file nothing executes reads as coverage and is not, and the
only way that turns into a known-false claim rather than a comforting accident is a check that
fails when it happens, the same way check_identity.py and check_containment.py turn their
ADRs from a sentence in a document into something enforced.

This does not decide which workflow step runs a file or in what order — only that its own
filename, as `tools/<name>`, appears somewhere in ci.yml's text. That is a weak match
deliberately: the goal is to catch "forgot to wire it in" (the PRO-7 shape), not to parse YAML
step semantics, which would be a second thing to keep in sync with the first.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = ROOT / "tools"
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"

# tools/test_*.py or tools/check_*.py files deliberately not run in CI. Named individually, not
# by a wildcard, so an exemption stays reviewable in one read — same shape as
# check_containment.py's ALLOWED_FILES and check_identity.py's allowlist. Empty today: every
# such file in this repository is expected to run in CI. If one is ever added here, say why on
# the same line.
EXEMPT: set[str] = set()


def discover(tools_dir: Path) -> list[str]:
    return sorted(
        path.name
        for path in tools_dir.glob("*.py")
        if path.name.startswith("test_") or path.name.startswith("check_")
    )


def referenced(workflow_text: str, filename: str) -> bool:
    return f"tools/{filename}" in workflow_text


def missing_from_workflow(tools_dir: Path, workflow_text: str) -> list[str]:
    return [
        filename
        for filename in discover(tools_dir)
        if filename not in EXEMPT and not referenced(workflow_text, filename)
    ]


def main() -> int:
    if not WORKFLOW.exists():
        print(f"check_ci_coverage: {WORKFLOW.relative_to(ROOT)} does not exist")
        return 1

    workflow_text = WORKFLOW.read_text(encoding="utf-8")
    missing = missing_from_workflow(TOOLS_DIR, workflow_text)

    if missing:
        print(
            "tools/ checks and tests that CI never runs (they read as coverage and are not):\n"
        )
        for filename in missing:
            print(f"  tools/{filename}")
        print(
            "\nAdd a step to .github/workflows/ci.yml that runs this file, or add its name to "
            "EXEMPT in tools/check_ci_coverage.py with a one-line reason."
        )
        return 1

    total = len(discover(TOOLS_DIR))
    print(f"check_ci_coverage: clean — {total} tools/test_*.py and tools/check_*.py file(s) all referenced in ci.yml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
