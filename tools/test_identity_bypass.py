#!/usr/bin/env python3
"""PRO-5 adversarial review: does tools/check_identity.py catch identity that is not a
contiguous literal on a single line?

ADR-0004: "No owner, organization, or repository name appears anywhere in the core... This is
enforced, not promised." `check_identity.py` matches a fixed set of regexes against each line
of each scanned file. This suite runs the real check against a sandboxed copy of the core with
one extra, deliberately planted violation per case.

Two shapes of violation are tested, with opposite expectations, per the amended ADR-0004
("What the check catches, precisely"):

- A plain literal in a file extension the scanner used to skip (`.env`) is an **accident**,
  and the check must catch it — this was the one confirmed defect.
- A literal split across concatenation, or hidden behind base64, is **deliberate evasion**.
  No literal scanner catches the general case (it is undecidable), and ADR-0004 now says so
  explicitly rather than implying a strength the check does not have. These two cases are kept
  as tests that assert the check does *not* catch them — a documented limit that is pinned by
  a test is worth more than a limit nobody wrote down, and if someone later makes the check
  stronger, one of these failing is the right way to find out.

Each case copies the whole core into a throwaway temp directory, plants one file, and invokes
`python tools/check_identity.py` as a subprocess with that copy as the working directory —
nothing here ever writes into this repository's real tree, and every sandbox is discarded at
the end of the `with` block.

This file must never spell the forbidden account-name literal contiguously on one line of its
own source — doing so would make `check_identity.py` flag this very test when it scans the
real repository. `ACCOUNT_LITERAL` below is assembled from parts for exactly that reason.

Run: python tools/test_identity_bypass.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Assembled, not spelled out — see the module docstring.
ACCOUNT_LITERAL = "no" + "shit" + "sherlock"
ACCOUNT_LITERAL_B64 = "bm9zaGl0c2hlcmxvY2s="  # base64 of ACCOUNT_LITERAL, precomputed

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


def sandboxed_copy(dest: Path) -> Path:
    shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
    return dest


def run_check(sandbox: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, str(sandbox / "tools" / "check_identity.py")],
        cwd=sandbox,
        capture_output=True,
        text=True,
    )
    return proc.returncode, proc.stdout + proc.stderr


def test_accept_concatenated_identity_literal_defeats_the_scan(tmp: Path) -> None:
    """Deliberate evasion, not an accidental leak — see ADR-0004's "What the check catches,
    precisely". No literal scanner reconstructs a value assembled at runtime; asserting that
    this stays clean pins the documented limit so a regression (the check starting to claim
    more than it can deliver) would be caught here, not discovered in production."""
    sandbox = sandboxed_copy(tmp / "concat")
    (sandbox / "tools" / "leak_concat.py").write_text(
        "PART_1 = 'noshit'\nPART_2 = 'sherlock'\nOWNER = PART_1 + PART_2\n",
        encoding="utf-8",
    )
    rc, out = run_check(sandbox)
    record(
        rc == 0,
        "accept: an identity literal split across concatenated string parts is deliberate "
        "evasion, not an accident, and check_identity.py is not claimed to catch it (ADR-0004)",
        f"check_identity.py exited {rc} for a reconstructable {ACCOUNT_LITERAL!r} in "
        f"tools/leak_concat.py, expected 0:\n{out}",
    )


def test_accept_base64_encoded_identity_literal_defeats_the_scan(tmp: Path) -> None:
    """Deliberate evasion, not an accidental leak — see ADR-0004's "What the check catches,
    precisely". An encoded value is not a literal on any line, so no literal scanner catches
    it; asserting that this stays clean pins the documented limit the same way the
    concatenation case above does."""
    sandbox = sandboxed_copy(tmp / "b64")
    (sandbox / "tools" / "leak_b64.py").write_text(
        f"import base64\nOWNER = base64.b64decode({ACCOUNT_LITERAL_B64!r}).decode()\n",
        encoding="utf-8",
    )
    rc, out = run_check(sandbox)
    record(
        rc == 0,
        "accept: a base64-encoded identity literal is deliberate evasion, not an accident, "
        "and check_identity.py is not claimed to catch it (ADR-0004)",
        f"check_identity.py exited {rc} for a base64-encoded {ACCOUNT_LITERAL!r} in "
        f"tools/leak_b64.py, expected 0:\n{out}",
    )


def test_reject_identity_in_unscanned_file_extension(tmp: Path) -> None:
    sandbox = sandboxed_copy(tmp / "ext")
    (sandbox / "identity.env").write_text(f"OWNER={ACCOUNT_LITERAL}\n", encoding="utf-8")
    rc, out = run_check(sandbox)
    record(
        rc != 0,
        "reject: a plain, unobfuscated identity literal in a file extension outside "
        "TEXT_SUFFIXES (.env) must be caught",
        f"check_identity.py exited 0 (clean) with a literal {ACCOUNT_LITERAL!r} in "
        f"identity.env:\n{out}",
    )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="delivery-identity-test-") as tmp_str:
        tmp = Path(tmp_str)
        test_accept_concatenated_identity_literal_defeats_the_scan(tmp)
        test_accept_base64_encoded_identity_literal_defeats_the_scan(tmp)
        test_reject_identity_in_unscanned_file_extension(tmp)

    if failures:
        print(f"test_identity_bypass: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        return 1

    print(f"test_identity_bypass: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
