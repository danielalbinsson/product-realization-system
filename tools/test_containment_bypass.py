#!/usr/bin/env python3
"""M1-7 review finding: tools/check_containment.py rejects only the *literal* forms of the
three things it names, and a check that scans raw text with a fixed set of regexes is
exactly the shape of defect M1-4 found in tools/check_identity.py.

Each case below plants a real file in the real tree that reaches the platform in a way an
ordinary contributor would plausibly write, runs the real checker as a subprocess (same
end-to-end style as tools/test_containment.py), and asserts it is caught. As of PR #3
(3d1c649) every one of these cases FAILS: check_containment.py reports "clean" while a
non-adapter module imports an adapter module, reads a PAPERCLIP_* credential, and
constructs a forbidden platform API path.

This file intentionally does not fix check_containment.py — per the task, fixes land on
the Engineer's branch with their own test. This is the failing test demonstrating the
finding.

Run: python tools/test_containment_bypass.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKER = ROOT / "tools" / "check_containment.py"

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


def run_checker() -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CHECKER)], cwd=ROOT, capture_output=True, text=True)


def plant_and_check(rel_path: str, content: str, label: str) -> None:
    planted = ROOT / rel_path
    assert not planted.exists(), f"{planted} already exists — refusing to overwrite"
    planted.parent.mkdir(parents=True, exist_ok=True)
    try:
        before = run_checker()
        record(before.returncode == 0, f"{label}: sanity — repo is clean before planting", f"rc={before.returncode}, stdout={before.stdout!r}")

        planted.write_text(content, encoding="utf-8")
        after = run_checker()
        record(
            after.returncode == 1,
            f"{label}: check_containment.py must reject this file",
            f"rc={after.returncode} (expected 1) — stdout was {after.stdout!r}",
        )
    finally:
        planted.unlink(missing_ok=True)


def case_importlib_indirection() -> None:
    plant_and_check(
        "delivery/__bypass_importlib_poc.py",
        "import importlib\n\n"
        "def get_raw_client():\n"
        '    mod = importlib.import_module("adapters.paperclip.transport")\n'
        "    return mod.HttpPaperclipTransport()\n",
        "bypass: importlib.import_module(\"adapters...\") instead of a literal import statement",
    )


def case_same_line_conditional_import() -> None:
    plant_and_check(
        "delivery/__bypass_sameline_poc.py",
        "if True: import adapters.paperclip.adapter as sneaky\n",
        "bypass: import on the same line as a statement, breaking the '^\\s*import' anchor",
    )


def case_split_string_env_var() -> None:
    plant_and_check(
        "delivery/__bypass_envvar_poc.py",
        "import os\n\n"
        "def read_key():\n"
        '    name = "PAPERCLIP_" + "API_KEY"\n'
        "    return os.environ.get(name)\n",
        "bypass: PAPERCLIP_ env var name built by string concatenation",
    )


def case_split_string_api_path() -> None:
    plant_and_check(
        "delivery/__bypass_apipath_poc.py",
        'BASE = "https://example.invalid"\n\n'
        "def url_for_issue(issue_id):\n"
        '    segment = "/api/" + "issues"\n'
        '    return f"{BASE}{segment}/{issue_id}"\n',
        "bypass: forbidden platform API path built by string concatenation",
    )


def main() -> int:
    case_importlib_indirection()
    case_same_line_conditional_import()
    case_split_string_env_var()
    case_split_string_api_path()

    final = run_checker()
    record(final.returncode == 0, "sanity — repo is clean again after every case", f"rc={final.returncode}")

    if failures:
        print(f"test_containment_bypass: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        print(
            "\nEach FAIL above is a way for core code to reach the orchestration platform "
            "directly (ADR-0002) while tools/check_containment.py still reports 'clean'. "
            "See PRO-8 review findings."
        )
        return 1

    print(f"test_containment_bypass: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
