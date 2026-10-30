#!/usr/bin/env python3
"""Prove tools/check_ci_coverage.py rejects what it must reject — and still accepts what it
must accept.

Same discipline as tools/test_containment.py and tools/test_identity_bypass.py: plant a real
case, run the real checker as a subprocess, prove the exit code, clean up. ci.yml itself is
mutated in these cases, so every case runs against a sandboxed copy of the whole repository
rather than the real tree — never write into this repository's real .github/workflows/ci.yml.

Run: python tools/test_ci_coverage.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_ci_coverage as ccc  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


# ---------------------------------------------------------------------------
# Unit cases against the pure functions. No filesystem writes.
# ---------------------------------------------------------------------------


def run_unit_cases() -> None:
    workflow = "jobs:\n  checks:\n    steps:\n      - run: python tools/check_identity.py\n"
    record(ccc.referenced(workflow, "check_identity.py"), "accept: a direct test step is referenced")
    record(not ccc.referenced(workflow, "check_containment.py"), "reject: a file not run by a step is not referenced")
    ignored_job = "jobs:\n  checks:\n    continue-on-error: true\n    steps:\n      - run: python tools/check_identity.py\n"
    record(not ccc.referenced(ignored_job, "check_identity.py"), "reject: a job allowed to fail does not enforce its checks")


# ---------------------------------------------------------------------------
# End-to-end cases: sandbox a full copy of the repository, mutate the copy, run the real
# checker as a subprocess against it, assert the exit code, discard the sandbox.
# ---------------------------------------------------------------------------


def sandboxed_copy(dest: Path) -> Path:
    shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
    return dest


def run_check(sandbox: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, str(sandbox / "tools" / "check_ci_coverage.py")],
        cwd=sandbox,
        capture_output=True,
        text=True,
    )
    return proc.returncode, proc.stdout + proc.stderr


def test_sanity_real_repo_is_clean(tmp: Path) -> None:
    """Every tools/test_*.py and tools/check_*.py file in this repository, as committed, must
    already be wired into ci.yml — that is the point of this task, not just of this check."""
    sandbox = sandboxed_copy(tmp / "clean")
    rc, out = run_check(sandbox)
    record(rc == 0, "sanity: the real repository's ci.yml covers every tools/test_*.py and check_*.py file", f"rc={rc}\n{out}")


def test_reject_unwired_test_file(tmp: Path) -> None:
    sandbox = sandboxed_copy(tmp / "unwired")
    planted = sandbox / "tools" / "test_fake_poc.py"
    planted.write_text("def main():\n    return 0\n", encoding="utf-8")
    rc, out = run_check(sandbox)
    record(rc == 1, "reject: a new tools/test_*.py file with no ci.yml step must be caught", f"rc={rc}\n{out}")
    record("test_fake_poc.py" in out, "reject: the failure message names the unwired file", out)


def test_reject_unwired_check_file(tmp: Path) -> None:
    sandbox = sandboxed_copy(tmp / "unwired_check")
    planted = sandbox / "tools" / "check_fake_poc.py"
    planted.write_text("def main():\n    return 0\n", encoding="utf-8")
    rc, out = run_check(sandbox)
    record(rc == 1, "reject: a new tools/check_*.py file with no ci.yml step must be caught", f"rc={rc}\n{out}")
    record("check_fake_poc.py" in out, "reject: the failure message names the unwired file", out)


def test_accept_exempted_file(tmp: Path) -> None:
    """A file listed in EXEMPT is a deliberate, reviewable decision, not a gap — planting one
    and adding it to EXEMPT in the sandboxed copy must not be flagged."""
    sandbox = sandboxed_copy(tmp / "exempt")
    planted = sandbox / "tools" / "test_fake_poc.py"
    planted.write_text("def main():\n    return 0\n", encoding="utf-8")

    checker_path = sandbox / "tools" / "check_ci_coverage.py"
    text = checker_path.read_text(encoding="utf-8")
    assert "EXEMPT: set[str] = set()" in text, "sandbox copy of check_ci_coverage.py has drifted from what this test expects"
    checker_path.write_text(
        text.replace("EXEMPT: set[str] = set()", 'EXEMPT: set[str] = {"test_fake_poc.py"}'),
        encoding="utf-8",
    )

    rc, out = run_check(sandbox)
    record(rc == 0, "accept: a file listed in EXEMPT is not required to be referenced in ci.yml", f"rc={rc}\n{out}")


def test_reject_when_an_existing_reference_is_removed(tmp: Path) -> None:
    """Mutation guard for this check itself: if ci.yml stops mentioning a file that still
    exists, the check must notice — proving it reads ci.yml's actual content rather than
    trusting that everything already wired stays wired."""
    sandbox = sandboxed_copy(tmp / "removed_reference")
    workflow = sandbox / ".github" / "workflows" / "ci.yml"
    text = workflow.read_text(encoding="utf-8")
    needle = "tools/check_identity.py"
    assert needle in text, "sandbox copy of ci.yml has drifted from what this test expects"
    workflow.write_text(text.replace(needle, "tools/check_identity_RENAMED_IN_TEST.py"), encoding="utf-8")

    rc, out = run_check(sandbox)
    record(rc == 1, "reject: removing an existing file's only ci.yml reference must be caught", f"rc={rc}\n{out}")
    record("check_identity.py" in out, "reject: the failure message names the now-unreferenced file", out)


def main() -> int:
    run_unit_cases()

    with tempfile.TemporaryDirectory(prefix="delivery-ci-coverage-test-") as tmp_str:
        tmp = Path(tmp_str)
        test_sanity_real_repo_is_clean(tmp)
        test_reject_unwired_test_file(tmp)
        test_reject_unwired_check_file(tmp)
        test_accept_exempted_file(tmp)
        test_reject_when_an_existing_reference_is_removed(tmp)

    if failures:
        print(f"test_ci_coverage: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        return 1

    print(f"test_ci_coverage: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
