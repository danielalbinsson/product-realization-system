#!/usr/bin/env python3
"""Fail if a tools/test_*.py or tools/check_*.py file has no CI step that can fail the job.

PRO-7 found a test file that CI never executed. PRO-16 then showed that a filename
in a YAML comment, a continue-on-error step, or a command ending in `|| true`
looked like coverage to the original substring scan. Parse the workflow and
require a direct single-command Python step with a meaningful exit status.
"""

from __future__ import annotations

import re
import shlex
import sys
from pathlib import Path
import yaml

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
    """Require a step that runs the file and lets its exit status fail the job."""
    try:
        workflow = yaml.safe_load(workflow_text)
    except yaml.YAMLError:
        return False
    if not isinstance(workflow, dict) or not isinstance(workflow.get("jobs"), dict):
        return False
    for job in workflow["jobs"].values():
        if not isinstance(job, dict) or job.get("continue-on-error") not in (None, False):
            continue
        if job.get("if") in (False, "false", "${{ false }}"):
            continue
        for step in job.get("steps", []):
            if not isinstance(step, dict) or step.get("continue-on-error") not in (None, False):
                continue
            if step.get("if") in (False, "false", "${{ false }}"):
                continue
            if step.get("working-directory"):
                continue
            run = step.get("run")
            # Multi-line scripts can reset the exit status after the test runs. Require
            # one direct command until a shell parser can prove the whole script safe.
            if not isinstance(run, str) or len(run.strip().splitlines()) != 1:
                continue
            try:
                argv = shlex.split(run, comments=True)
            except ValueError:
                continue
            if (len(argv) == 2 and re.fullmatch(r"python(?:3(?:\.\d+)?)?", argv[0])
                    and argv[1] == f"tools/{filename}"):
                return True
    return False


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
