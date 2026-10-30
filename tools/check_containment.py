#!/usr/bin/env python3
"""Fail if anything outside `adapters/` reaches an orchestration platform directly.

ADR-0002: "No lifecycle definition, role prompt, gate, or template may call an
orchestration platform directly." Until this file existed that was a sentence in a
document — this is what makes it a control. Same shape as tools/check_identity.py
(ADR-0004): a short allowlist of literal patterns, scanned as text, reviewable in one file.

Three ways a file can reach a platform directly, matching the three named in the task that
added this check:

  1. Importing an adapter module (`import adapters...` / `from adapters...`) from outside
     adapters/ — the port (delivery/orchestration/port.py) is the only dependency allowed
     there.
  2. Referencing a platform API path literal (the Paperclip control-plane routes this
     adapter's transport calls).
  3. Reading a platform environment variable (`PAPERCLIP_*`) directly, instead of going
     through the adapter that already knows how to.

Test code that exercises the port contract against a real adapter necessarily imports that
adapter — that is not the violation this check exists to catch, so it is allowlisted by name,
same as check_identity.py allowlists docs and fixtures for naming an owner.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FORBIDDEN = [
    (re.compile(r"^\s*(from|import)\s+adapters(\.|$|\s+import\b)", re.M), "imports an adapter module"),
    (re.compile(r"/api/(issues|companies|agents|decisions|approvals)\b"), "references a platform API path"),
    (re.compile(r"\bPAPERCLIP_[A-Z0-9_]+\b"), "reads a platform environment variable"),
]

# Code that is allowed to reach the platform, or to talk *about* reaching it.
ALLOWED_PREFIXES = ("adapters/", "docs/", "README.md", ".git/")

# Named individually, not by a wildcard, so the exemption stays reviewable (ADR-0004's
# allowlist is the same shape): the port contract suite has to import both adapters to prove
# the contract holds for each of them, and this file has to say the platform's own literals
# out loud to describe what it forbids.
ALLOWED_FILES = {
    "tools/test_orchestration_port.py",
    "tools/test_two_phase_adversarial.py",
    "tools/test_decision_request_key.py",
    "tools/test_decision_trail_robustness.py",
    "tools/test_two_phase_adversarial_followup.py",
    "tools/test_stage_runner.py",
    "tools/check_containment.py",
    "tools/test_containment.py",
    "tools/test_paperclip_transport.py",
}

SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", "site-packages", ".tox", ".mypy_cache", "venv",
}

TEXT_SUFFIXES = {".md", ".yaml", ".yml", ".json", ".py", ".sh", ".js", ".ts", ".toml", ".cfg", ".txt", ""}


def is_vendored(path: Path) -> bool:
    return any(part in SKIP_DIRS or part.startswith(".venv") for part in path.parts)


def is_allowed(rel: str) -> bool:
    if rel.startswith(ALLOWED_PREFIXES):
        return True
    return rel in ALLOWED_FILES


def violations_in_text(rel: str, text: str) -> list[str]:
    found: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for pattern, label in FORBIDDEN:
            if pattern.search(line):
                found.append(f"{rel}:{lineno}: {label} — {line.strip()[:120]}")
    return found


def main() -> int:
    violations: list[str] = []

    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or is_vendored(path):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue

        rel = path.relative_to(ROOT).as_posix()
        if is_allowed(rel):
            continue

        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        violations.extend(violations_in_text(rel, text))

    if violations:
        print("Orchestration platform reached directly from outside adapters/ (ADR-0002):\n")
        for v in violations:
            print(f"  {v}")
        print(
            "\nGo through delivery/orchestration/port.py instead. If the port genuinely "
            "cannot express what this code needs, that is a new ADR-0002 entry, not an "
            "allowlist addition."
        )
        return 1

    print(f"check_containment: clean — no direct platform access outside {', '.join(ALLOWED_PREFIXES)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
