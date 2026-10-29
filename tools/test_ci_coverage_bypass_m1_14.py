#!/usr/bin/env python3
"""PRO-16 (M1-14) review finding: tools/check_ci_coverage.py's `referenced()` is a plain
substring search for `tools/<filename>` over the *entire text* of ci.yml. It is meant to
close the PRO-7 class of defect — a test file that exists, looks like coverage, and is never
actually executed by CI — but a substring match has no notion of where in the file that
substring sits, or whether the step containing it can fail the build at all. Each case below
makes check_ci_coverage.py report "clean" for a file CI still cannot be failed by.

This mirrors tools/test_ci_coverage.py's own sandboxed-copy discipline: ci.yml and
check_ci_coverage.py are mutated only inside a temporary copy of the repository, never in the
real tree.

This file intentionally does not fix check_ci_coverage.py — per PRO-16, findings and failing
tests are the deliverable; a fix belongs on the Engineer's branch with their own test.

Run: python tools/test_ci_coverage_bypass_m1_14.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


def sandboxed_copy(dest: Path) -> Path:
    # Exclude this review's own PoC files from the copy: they are themselves deliberately
    # unwired (PRO-16 findings, not fixes) and would otherwise make check_ci_coverage.py fail
    # on them, masking the specific assertion each case below is checking.
    shutil.copytree(
        ROOT,
        dest,
        ignore=shutil.ignore_patterns(
            ".git", "__pycache__", "*.pyc",
            "test_containment_bypass_m1_14.py", "test_ci_coverage_bypass_m1_14.py",
        ),
    )
    return dest


def run_check(sandbox: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, str(sandbox / "tools" / "check_ci_coverage.py")],
        cwd=sandbox,
        capture_output=True,
        text=True,
    )
    return proc.returncode, proc.stdout + proc.stderr


def case_comment_only_reference(tmp: Path) -> None:
    """A filename that appears only inside a comment, never in a run: line that executes it,
    still satisfies `f"tools/{filename}" in workflow_text` and is counted as covered."""
    sandbox = sandboxed_copy(tmp / "comment")
    planted = sandbox / "tools" / "test_m114_comment_poc.py"
    planted.write_text("def main():\n    raise SystemExit(1)\n", encoding='utf-8')
    wf = sandbox / ".github" / "workflows" / "ci.yml"
    wf.write_text(
        wf.read_text(encoding="utf-8")
        + "\n# TODO: wire up tools/test_m114_comment_poc.py once the Engineer lands it\n",
        encoding="utf-8",
    )
    rc, out = run_check(sandbox)
    record(
        rc == 1,
        "bypass: a filename present only in a ci.yml comment is wrongly counted as covered",
        f"rc={rc} (expected 1 — should be rejected) — stdout was {out!r}",
    )


def case_continue_on_error(tmp: Path) -> None:
    """A step with continue-on-error: true can never fail the build, but referenced() has no
    concept of step-level YAML keys — only substring presence of the filename."""
    sandbox = sandboxed_copy(tmp / "coe")
    planted = sandbox / "tools" / "test_m114_coe_poc.py"
    planted.write_text("def main():\n    raise SystemExit(1)\n", encoding="utf-8")
    wf = sandbox / ".github" / "workflows" / "ci.yml"
    text = wf.read_text(encoding="utf-8")
    needle = "      - name: Lifecycle"
    assert needle in text, "sandbox copy of ci.yml has drifted from what this test expects"
    inject = (
        "\n      - name: fake coverage step\n"
        "        continue-on-error: true\n"
        "        run: python tools/test_m114_coe_poc.py\n\n"
    )
    wf.write_text(text.replace(needle, inject + needle), encoding="utf-8")
    rc, out = run_check(sandbox)
    record(
        rc == 1,
        "bypass: a step with continue-on-error: true is wrongly counted as covering its test "
        "(the step is wired in, but can never fail the build)",
        f"rc={rc} (expected 1 — should be rejected) — stdout was {out!r}",
    )


def case_swallowed_exit_code(tmp: Path) -> None:
    """`run: ... || true` executes the file but its exit code can never fail the step."""
    sandbox = sandboxed_copy(tmp / "swallow")
    planted = sandbox / "tools" / "test_m114_swallow_poc.py"
    planted.write_text("def main():\n    raise SystemExit(1)\n", encoding="utf-8")
    wf = sandbox / ".github" / "workflows" / "ci.yml"
    text = wf.read_text(encoding="utf-8")
    needle = "      - name: Lifecycle"
    assert needle in text, "sandbox copy of ci.yml has drifted from what this test expects"
    inject = "\n      - name: fake coverage step\n        run: python tools/test_m114_swallow_poc.py || true\n\n"
    wf.write_text(text.replace(needle, inject + needle), encoding="utf-8")
    rc, out = run_check(sandbox)
    record(
        rc == 1,
        "bypass: 'run: ... || true' is wrongly counted as covering its test (the exit code is "
        "explicitly discarded, so the step can never fail the build)",
        f"rc={rc} (expected 1 — should be rejected) — stdout was {out!r}",
    )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="delivery-ci-coverage-m114-test-") as tmp_str:
        tmp = Path(tmp_str)
        case_comment_only_reference(tmp)
        case_continue_on_error(tmp)
        case_swallowed_exit_code(tmp)

    if failures:
        print(f"test_ci_coverage_bypass_m1_14: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        print(
            "\nEach FAIL above is a way for a tools/test_*.py or tools/check_*.py file to be "
            "counted as 'referenced in ci.yml' while CI still cannot be failed by it. See "
            "PRO-16 review findings."
        )
        return 1

    print(f"test_ci_coverage_bypass_m1_14: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
