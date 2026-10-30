#!/usr/bin/env python3
"""Fail if anything outside `adapters/` reaches an orchestration platform directly.

ADR-0002: "No lifecycle definition, role prompt, gate, or template may call an
orchestration platform directly." Until this file existed that was a sentence in a
document — this is what makes it a control.

Three ways a file can reach a platform directly, matching the three named in the task that
added this check:

  1. Importing an adapter module (`import adapters...` / `from adapters...`) from outside
     adapters/ — the port (delivery/orchestration/port.py) is the only dependency allowed
     there.
  2. Referencing a platform API path literal (the Paperclip control-plane routes this
     adapter's transport calls).
  3. Reading a platform environment variable (`PAPERCLIP_*`) directly, instead of going
     through the adapter that already knows how to.

For `.py` files this is a structural check: the file is parsed into an AST and walked, so an
import nested in a function, a `try`, an `if`, or sharing a line with another statement is
caught the same as a top-level one, a dynamic import by literal module name
(`importlib.import_module(...)`, `__import__(...)`) is caught the same as a static one, and a
string built at compile time from literal parts (`"PAPERCLIP_" + "API_KEY"`, an f-string with
only literal parts) is folded to its value before matching — see `fold()`. A `.py` file that
fails to parse falls back to the text scan below, so a syntax error does not silently turn the
check off.

For every other text file (YAML, Markdown, shell, JSON, templates, `.py` files that do not
parse) this is a text scan of three literal patterns, which is the right tool there: those
files are not executed, so there is no structure to walk — only characters that might show up
in a shell command, a Markdown example, or a shared fixture.

What this does not and cannot catch is covered in ADR-0002 ("What check_containment.py
catches, precisely") and pinned by failing-closed tests in tools/test_containment.py: a
platform reference assembled at runtime (read from a variable, a file, a decode step) is a
code-review question, not a CI question.

Test code that exercises the port contract against a real adapter necessarily imports that
adapter — that is not the violation this check exists to catch, so it is allowlisted by name,
same as check_identity.py allowlists docs and fixtures for naming an owner.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Used for every non-Python text file, and as the fallback for a .py file that fails to parse.
FORBIDDEN = [
    (re.compile(r"^\s*(from|import)\s+adapters(\.|$|\s+import\b)", re.M), "imports an adapter module"),
    (re.compile(r"/api/(issues|companies|agents|decisions|approvals)\b"), "references a platform API path"),
    (re.compile(r"\bPAPERCLIP_[A-Z0-9_]+\b"), "reads a platform environment variable"),
]

# Used against folded string values found anywhere in a parsed .py file — the import pattern
# above has no equivalent here because imports are matched structurally (see ContainmentVisitor).
API_PATH_RE = re.compile(r"/api/(issues|companies|agents|decisions|approvals)\b")
ENV_VAR_RE = re.compile(r"\bPAPERCLIP_[A-Z0-9_]+\b")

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
    "tools/test_containment_bypass.py",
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
    """Line-based regex scan. Used for every non-Python file, and as the fallback for a .py
    file ast.parse cannot read."""
    found: list[str] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for pattern, label in FORBIDDEN:
            if pattern.search(line):
                found.append(f"{rel}:{lineno}: {label} — {line.strip()[:120]}")
    return found


def fold(node: ast.AST) -> str | None:
    """Return the compile-time string value of a node the parser can resolve without
    executing anything, or None if it depends on a name, a call, or anything else only known
    at runtime. Adjacent string literals ("a" "b") are already fused into one ast.Constant by
    the parser, so only an explicit `+` and an f-string with only literal parts need folding
    here.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = fold(node.left)
        right = fold(node.right)
        if left is not None and right is not None:
            return left + right
        return None
    if isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                parts.append(value.value)
            elif isinstance(value, ast.FormattedValue):
                inner = fold(value.value)
                if inner is None:
                    return None
                parts.append(inner)
            else:
                return None
        return "".join(parts)
    return None


def _call_name(func: ast.expr) -> str | None:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _is_adapters_target(value: str) -> bool:
    return value == "adapters" or value.startswith("adapters.")


class ContainmentVisitor(ast.NodeVisitor):
    """Walks a parsed .py file looking for the same three things check_identity.py's
    predecessor looked for as text, but structurally: an import of `adapters` in any form or
    location, a dynamic import of it by a statically-resolvable literal, and a folded string
    literal (anywhere in the file) matching the platform API path or env var patterns.

    Overriding visit_Import/visit_ImportFrom/visit_Call/visit_BinOp/visit_JoinedStr/
    visit_Constant and calling generic_visit at the end of each is what makes this
    location-independent: ast.NodeVisitor's default traversal already descends into every
    function body, every branch of an `if`, every `try` block, and every statement on a line
    shared with another — there is no separate "nested" case to handle.
    """

    def __init__(self, rel: str) -> None:
        self.rel = rel
        self.violations: list[str] = []

    def _add(self, lineno: int, label: str, detail: str) -> None:
        self.violations.append(f"{self.rel}:{lineno}: {label} — {detail[:120]}")

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            if _is_adapters_target(alias.name):
                self._add(node.lineno, "imports an adapter module", f"import {alias.name}")
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module and _is_adapters_target(node.module):
            names = ", ".join(alias.name for alias in node.names)
            self._add(node.lineno, "imports an adapter module", f"from {node.module} import {names}")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        func_name = _call_name(node.func)
        if func_name in ("import_module", "__import__") and node.args:
            target = fold(node.args[0])
            if target is not None and _is_adapters_target(target):
                self._add(node.lineno, "imports an adapter module", f"{func_name}({target!r})")
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        folded = fold(node)
        if folded is not None:
            self._check_literal(node.lineno, folded)
        else:
            # Not fully foldable (e.g. a name on one side) — descend in case a sub-expression
            # or a sibling statement still has something to report.
            self.generic_visit(node)

    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
        folded = fold(node)
        if folded is not None:
            self._check_literal(node.lineno, folded)
        else:
            self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str):
            self._check_literal(node.lineno, node.value)

    def _check_literal(self, lineno: int, value: str) -> None:
        if API_PATH_RE.search(value):
            self._add(lineno, "references a platform API path", value)
        if ENV_VAR_RE.search(value):
            self._add(lineno, "reads a platform environment variable", value)


def violations_in_python(rel: str, text: str) -> list[str]:
    """AST-based scan for a .py file. Falls back to the text scan if the file does not parse,
    so a syntax error degrades the check rather than silently disabling it."""
    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError:
        return violations_in_text(rel, text)

    visitor = ContainmentVisitor(rel)
    visitor.visit(tree)
    return visitor.violations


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

        if path.suffix.lower() == ".py":
            violations.extend(violations_in_python(rel, text))
        else:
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
