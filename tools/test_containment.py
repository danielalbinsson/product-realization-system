#!/usr/bin/env python3
"""Prove tools/check_containment.py rejects what it must reject — and still accepts what it
must accept.

Same discipline as tools/test_negative.py and tools/test_apply.py: reject and accept cases are
both mandatory, and the strongest case is an end-to-end one — plant a real violation in the
real repository tree, prove `check_containment.main()` returns 1, remove it, prove it returns
0 again. That is the literal negative-test check_identity.py was held to (ADR-0004); this file
is the committed, repeatable version of doing that by hand.

Run: python tools/test_containment.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_containment as cc  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


# ---------------------------------------------------------------------------
# Unit cases against the pure scanning functions. No filesystem writes.
# ---------------------------------------------------------------------------


def run_unit_cases() -> None:
    # .py files go through the AST scan (violations_in_python) — that is what main() actually
    # calls for them, so these cases exercise that function, not the text fallback.
    python_cases = [
        (
            "reject: 'import adapters.paperclip' outside adapters/",
            "delivery/stages.py",
            "import adapters.paperclip\n",
            "imports an adapter module",
        ),
        (
            "reject: 'from adapters import paperclip' outside adapters/",
            "lifecycle/stage_runner.py",
            "from adapters import paperclip\n",
            "imports an adapter module",
        ),
        (
            "reject: platform API path literal outside adapters/",
            "lifecycle/stage_runner.py",
            'url = f"{base}/api/issues/{issue_id}"\n',
            "references a platform API path",
        ),
        (
            "reject: platform env var read outside adapters/",
            "roles/implementer.py",
            'key = os.environ["PAPERCLIP_API_KEY"]\n',
            "reads a platform environment variable",
        ),
        (
            "reject: import nested inside a function body",
            "delivery/stages.py",
            "def helper():\n    import adapters.paperclip.adapter\n    return adapters\n",
            "imports an adapter module",
        ),
        (
            "reject: import on the same line as its guard, breaking a line-anchored regex",
            "delivery/stages.py",
            "if True: import adapters.paperclip.adapter as sneaky\n",
            "imports an adapter module",
        ),
        (
            "reject: dynamic import by literal module name",
            "delivery/stages.py",
            'import importlib\nmod = importlib.import_module("adapters.paperclip.transport")\n',
            "imports an adapter module",
        ),
        (
            "reject: __import__ by literal module name",
            "delivery/stages.py",
            'mod = __import__("adapters.paperclip.transport")\n',
            "imports an adapter module",
        ),
        (
            "reject: env var name built from compile-time string concatenation",
            "roles/implementer.py",
            'key = os.environ.get("PAPERCLIP_" + "API_KEY")\n',
            "reads a platform environment variable",
        ),
        (
            "reject: API path built from compile-time string concatenation",
            "lifecycle/stage_runner.py",
            'segment = "/api/" + "issues"\n',
            "references a platform API path",
        ),
        (
            "reject: API path built from an f-string with only literal parts",
            "lifecycle/stage_runner.py",
            'segment = f"/api/" f"issues"\n',
            "references a platform API path",
        ),
        (
            # PRO-34: the forge adapter is reachable only from adapters/, same discipline as
            # every orchestration adapter (ADR-0002, extended to the forge port by ADR-0007).
            "reject: 'import adapters.github.forge' outside adapters/",
            "delivery/runners/verification.py",
            "import adapters.github.forge\n",
            "imports an adapter module",
        ),
        (
            "reject: 'from adapters.fake import forge' outside adapters/",
            "delivery/forge/port.py",
            "from adapters.fake import forge\n",
            "imports an adapter module",
        ),
    ]
    for label, rel, text, needle in python_cases:
        violations = cc.violations_in_python(rel, text)
        record(bool(violations), label, "no violation found")
        record(
            any(needle in v for v in violations),
            f"{label} — message must say {needle!r}",
            f"got {violations}",
        )

    clean = "def resolve(core_stages, project_stages_cfg):\n    return core_stages\n"
    record(
        not cc.violations_in_python("delivery/stages.py", clean),
        "accept: ordinary core code with no platform reference produces no violations",
    )

    # Non-Python files still go through the text scan — unchanged from before the AST switch.
    record(
        bool(cc.violations_in_text("ops/deploy.sh", "curl $PAPERCLIP_API_KEY/api/issues\n")),
        "reject (text scan): a non-Python file naming the env var and API path literally",
    )

    record(cc.is_allowed("adapters/paperclip/adapter.py"), "accept: adapters/ itself is allowed to do all three")
    record(cc.is_allowed("adapters/fake/adapter.py"), "accept: the fake adapter is allowed too")
    record(cc.is_allowed("docs/adr/0002-orchestration-port.md"), "accept: docs/ may describe the platform")
    record(cc.is_allowed("tools/test_orchestration_port.py"), "accept: the port contract suite is explicitly allowlisted")
    record(not cc.is_allowed("delivery/stages.py"), "reject: an ordinary core module is not on the allowlist")


# ---------------------------------------------------------------------------
# Pinned limit (ADR-0002, "What check_containment.py catches, precisely"): the AST scan folds
# compile-time constants, but a value that depends on a name, a call, or anything else only
# known at runtime is genuinely undecidable in the general case and this check does not claim
# to catch it. These cases assert the check stays clean for exactly that reason — if someone
# later makes the scan stronger, one of these failing is the correct way to find out.
# ---------------------------------------------------------------------------


def run_limit_cases() -> None:
    record(
        not cc.violations_in_python(
            "delivery/stages.py",
            'import os\nPREFIX = "PAPERCLIP_"\n\n'
            "def read_key():\n"
            '    suffix = os.environ.get("KEY_NAME", "API_KEY")\n'
            "    return os.environ.get(PREFIX + suffix)\n",
        ),
        "accept (pinned limit): an env var name built from a runtime value is not caught — "
        "see ADR-0002, 'What check_containment.py catches, precisely'",
    )

    record(
        not cc.violations_in_python(
            "delivery/stages.py",
            'import importlib\nMODULE_PREFIX = "adapt"\n\n'
            "def load():\n"
            '    name = MODULE_PREFIX + "ers.paperclip.adapter"\n'
            "    return importlib.import_module(name)\n",
        ),
        "accept (pinned limit): a dynamic-import target built from a variable at the call "
        "site is not caught — see ADR-0002, 'What check_containment.py catches, precisely'",
    )


# ---------------------------------------------------------------------------
# End-to-end case: plant a violation in the real tree, run the real check as a subprocess,
# prove exit 1; remove it, prove exit 0. This is the exact negative test the task asked for.
# ---------------------------------------------------------------------------


def run_end_to_end_case() -> None:
    planted = ROOT / "tools" / "__containment_test_violation.py"
    assert not planted.exists(), f"{planted} already exists — refusing to overwrite"

    checker = ROOT / "tools" / "check_containment.py"

    try:
        before_rc = subprocess.run([sys.executable, str(checker)], cwd=ROOT, capture_output=True, text=True).returncode
        record(before_rc == 0, "end-to-end: check_containment.py passes on the clean repo", f"rc={before_rc}")

        planted.write_text(
            "# planted by tools/test_containment.py — must be removed before this test exits\n"
            "import adapters.paperclip\n",
            encoding="utf-8",
        )
        after_plant = subprocess.run([sys.executable, str(checker)], cwd=ROOT, capture_output=True, text=True)
        record(
            after_plant.returncode == 1,
            "end-to-end: planting a direct adapter import outside adapters/ makes the check fail",
            f"rc={after_plant.returncode}, stdout={after_plant.stdout!r}",
        )
        record(
            "__containment_test_violation.py" in after_plant.stdout,
            "end-to-end: the failure message names the planted file",
            after_plant.stdout,
        )
    finally:
        planted.unlink(missing_ok=True)

    after_removal_rc = subprocess.run([sys.executable, str(checker)], cwd=ROOT, capture_output=True, text=True).returncode
    record(after_removal_rc == 0, "end-to-end: removing the planted violation makes the check pass again", f"rc={after_removal_rc}")


def main() -> int:
    run_unit_cases()
    run_limit_cases()
    run_end_to_end_case()

    if failures:
        print(f"test_containment: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        return 1

    print(f"test_containment: clean — {passes} assertion(s); check_containment.py rejects and accepts correctly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
