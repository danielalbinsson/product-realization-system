#!/usr/bin/env python3
"""PRO-16 (M1-14) review finding: PR #8's AST rewrite of tools/check_containment.py closes
PR #7's four literal-text bypasses, but the structural walk has its own blind spots. Each
case below is a *fully static* construction — no variable, no runtime input, nothing that
ADR-0002's "What check_containment.py catches, precisely" section carves out as an accepted
limit — and each one reaches the platform while check_containment.py still reports "clean".

This is not the pinned "runtime-assembled value" limit tools/test_containment.py already
tests for (run_limit_cases): every payload here is a literal, fully foldable at parse time,
the same class of thing ADR-0002 explicitly claims is caught ("assembled from string literals
the parser can fold at compile time ... in any form the parser can resolve at analysis time").

This file intentionally does not fix check_containment.py — per PRO-16, findings and failing
tests are the deliverable; a fix belongs on the Engineer's branch with their own test.

Run: python tools/test_containment_bypass_m1_14.py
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


def case_exec_literal_import() -> None:
    plant_and_check(
        "delivery/__m114_bypass_exec_poc.py",
        'exec("import adapters.paperclip.transport as t")\n'
        "def use():\n"
        "    return t.HttpPaperclipTransport()\n",
        "bypass: exec() of a wholly-literal string containing 'import adapters...'",
    )


def case_aliased_import_module() -> None:
    plant_and_check(
        "delivery/__m114_bypass_alias_poc.py",
        "from importlib import import_module as im\n\n"
        "def get_raw_client():\n"
        '    mod = im("adapters.paperclip.transport")\n'
        "    return mod.HttpPaperclipTransport()\n",
        "bypass: 'from importlib import import_module as im; im(\"adapters...\")' — call-name "
        "check only matches the literal names import_module/__import__, not an alias",
    )


def case_rebound_dunder_import() -> None:
    plant_and_check(
        "delivery/__m114_bypass_rebind_poc.py",
        "ii = __import__\n\n"
        "def get_raw_client():\n"
        '    mod = ii("adapters.paperclip.transport")\n'
        "    return mod\n",
        "bypass: rebinding __import__ to a new name before calling it",
    )


def case_getattr_indirection() -> None:
    plant_and_check(
        "delivery/__m114_bypass_getattr_poc.py",
        "import importlib\n\n"
        "def get_raw_client():\n"
        '    loader = getattr(importlib, "import_module")\n'
        '    mod = loader("adapters.paperclip.transport")\n'
        "    return mod\n",
        "bypass: getattr(importlib, \"import_module\")(...) — the call-of-a-call's func node "
        "is itself an ast.Call, which _call_name() does not resolve",
    )


def case_percent_format_api_path() -> None:
    plant_and_check(
        "delivery/__m114_bypass_percent_api_poc.py",
        'BASE = "https://example.invalid"\n\n'
        "def url_for_issue(issue_id):\n"
        '    segment = "/api/%s" % "issues"\n'
        '    return BASE + segment + "/" + str(issue_id)\n',
        "bypass: forbidden platform API path built with %-formatting — fold() only handles "
        "ast.BinOp(Add) and JoinedStr, not Mod",
    )


def case_percent_format_env_var() -> None:
    plant_and_check(
        "delivery/__m114_bypass_percent_env_poc.py",
        "import os\n\n"
        "def read_key():\n"
        '    name = "PAPERCLIP_%s" % "API_KEY"\n'
        "    return os.environ.get(name)\n",
        "bypass: PAPERCLIP_ env var name built with %-formatting",
    )


def case_join_api_path() -> None:
    plant_and_check(
        "delivery/__m114_bypass_join_poc.py",
        "def url_for_issue(issue_id):\n"
        '    segment = "".join(["/api/", "issues"])\n'
        '    return "https://example.invalid" + segment + "/" + str(issue_id)\n',
        "bypass: forbidden platform API path built with str.join on literal parts",
    )


def case_format_method_api_path() -> None:
    plant_and_check(
        "delivery/__m114_bypass_strformat_poc.py",
        "def url_for_issue(issue_id):\n"
        '    segment = "/api/{}".format("issues")\n'
        '    return "https://example.invalid" + segment + "/" + str(issue_id)\n',
        "bypass: forbidden platform API path built with str.format on literal parts",
    )


def main() -> int:
    case_exec_literal_import()
    case_aliased_import_module()
    case_rebound_dunder_import()
    case_getattr_indirection()
    case_percent_format_api_path()
    case_percent_format_env_var()
    case_join_api_path()
    case_format_method_api_path()

    final = run_checker()
    record(final.returncode == 0, "sanity — repo is clean again after every case", f"rc={final.returncode}")

    if failures:
        print(f"test_containment_bypass_m1_14: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        print(
            "\nEach FAIL above is a *fully static* way to reach the orchestration platform "
            "directly (ADR-0002) while tools/check_containment.py still reports 'clean' — not "
            "the runtime-assembled case ADR-0002 already disclaims. See PRO-16 review findings."
        )
        return 1

    print(f"test_containment_bypass_m1_14: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
