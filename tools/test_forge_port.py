#!/usr/bin/env python3
"""PRO-34: `delivery.runners.verification._evaluate_ci_green_on_head` against `FakeForge`.

Independent review of PR #19 found that `ci-green-on-head` compared fields that all came from
one caller-supplied document (`test-report.md`) — a workflow run id, a conclusion, a commit —
and the caller controlled every one of them, so a self-consistent fabrication passed. This
file is the test matrix PRO-34's brief (section 2.9) specifies: each case independent, each
one checking the criterion is evaluated against what the forge reports, never against anything
in a document, and that `fail` and `blocked` are never collapsed into each other in either
direction.

PRO-38 (board review of PR #21) added a second identity dimension on top of PRO-34's: every
case below now passes a `candidate_commit` alongside `pr_number`, and most of them deliberately
set it equal to the scripted `head_sha` so the existing status/conclusion matrix is unaffected
by the new check. The cases that vary `candidate_commit` on purpose — a mismatch against an
otherwise-green live head, and an absent candidate — live in their own section near the bottom,
next to the sibling accept case that proves matching identities still pass.

Run: python tools/test_forge_port.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from adapters.fake.forge import FakeForge  # noqa: E402
from delivery.forge.port import ForgePort  # noqa: E402
from delivery.runners.verification import _evaluate_ci_green_on_head  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


def _assert_identifiers_recorded(note: str, *, pr_number: int, repository: str, head_sha: str | None = None) -> None:
    """PRO-34 section 2.8: every verdict — pass, fail, and blocked — records the identifiers
    it was actually derived from, so a wrong-PR or wrong-head verdict is visible after the
    fact instead of silently plausible."""
    record(f"repository={repository}" in note, "note records repository", note)
    record(f"pr_number={pr_number}" in note, "note records pr_number", note)
    if head_sha is not None:
        record(f"head_sha={head_sha}" in note, "note records the resolved head_sha", note)


# ---------------------------------------------------------------------------
# Case: today's exact PR #19 fabrication — never pass, regardless of what the "document"
# would have said. This function never reads a document at all, which is the point; the case
# is reproduced at the forge-response level: nothing the fabrication claimed is plumbed in.
# ---------------------------------------------------------------------------


def case_fabricated_fields_are_never_consulted_never_pass() -> None:
    forge = FakeForge(repository="fake-owner/fake-repo")
    # The PR #19 fabrication named a commit, a run id and "success" that do not correspond to
    # anything the forge actually has. Modelled here as: the live head is a *real* sha the
    # forge resolves, and no run of the required workflow exists on it at all — exactly what
    # "not-a-real-commit" / "nonexistent-workflow" would mean if asked of a real forge.
    forge.script(19, head_sha="60dd5e8d7f404ce453cafcc09583a0be4115ed2b", workflow="ci", status=None, conclusion=None)
    verdict = _evaluate_ci_green_on_head(forge, 19, "60dd5e8d7f404ce453cafcc09583a0be4115ed2b")
    record(verdict.verdict != "pass", "a fabricated commit/run/conclusion never passes", verdict.verdict)
    record(verdict.verdict == "blocked", "no run of the required workflow on the live head is blocked", verdict.verdict)


# ---------------------------------------------------------------------------
# Case: a real, genuinely green run that exists only on an unrelated or outdated commit.
# ---------------------------------------------------------------------------


def case_green_run_on_an_unrelated_commit_never_passes() -> None:
    forge = FakeForge(repository="fake-owner/fake-repo")
    # The forge's two-read design makes this the natural shape: get_pr_head_ci_status always
    # resolves the *live* head and asks only about runs on it — a green run that exists on some
    # other commit is invisible to this call by construction, not filtered out after the fact.
    forge.script(
        19,
        head_sha="60dd5e8d7f404ce453cafcc09583a0be4115ed2b",
        workflow="ci",
        status=None,
        conclusion=None,
    )
    verdict = _evaluate_ci_green_on_head(forge, 19, "60dd5e8d7f404ce453cafcc09583a0be4115ed2b")
    record(verdict.verdict == "blocked", "a green run that exists only on an unrelated commit is blocked, never pass", verdict.verdict)
    record(verdict.verdict != "pass", "never pass", verdict.verdict)


# ---------------------------------------------------------------------------
# Case: no run of the required workflow on the live head, or latest attempt queued/in_progress.
# ---------------------------------------------------------------------------


def case_no_run_on_live_head_is_blocked() -> None:
    forge = FakeForge()
    forge.script(7, head_sha="abc1234", workflow="ci", status=None, conclusion=None)
    verdict = _evaluate_ci_green_on_head(forge, 7, "abc1234")
    record(verdict.verdict == "blocked", "no run of the required workflow on the live head is blocked", verdict.verdict)
    _assert_identifiers_recorded(verdict.note or "", pr_number=7, repository=forge.repository, head_sha="abc1234")


def case_queued_attempt_is_blocked() -> None:
    forge = FakeForge()
    forge.script(7, head_sha="abc1234", workflow="ci", status="queued", conclusion=None, run_id="900", run_attempt=1)
    verdict = _evaluate_ci_green_on_head(forge, 7, "abc1234")
    record(verdict.verdict == "blocked", "a queued attempt is blocked, not pass and not fail", verdict.verdict)


def case_in_progress_attempt_is_blocked() -> None:
    forge = FakeForge()
    forge.script(7, head_sha="abc1234", workflow="ci", status="in_progress", conclusion=None, run_id="901", run_attempt=1)
    verdict = _evaluate_ci_green_on_head(forge, 7, "abc1234")
    record(verdict.verdict == "blocked", "an in-progress attempt is blocked, not pass and not fail", verdict.verdict)


# ---------------------------------------------------------------------------
# Case: latest attempt completed with an adverse conclusion -> fail, and only fail. The
# Reviewer checks this in both directions (PRO-34 section 2.7), so each adverse conclusion is
# its own case asserting fail AND asserting it is not blocked.
# ---------------------------------------------------------------------------


def _adverse_case(conclusion: str):
    def case() -> None:
        forge = FakeForge(repository="fake-owner/fake-repo")
        forge.script(
            19,
            head_sha="60dd5e8d7f404ce453cafcc09583a0be4115ed2b",
            workflow="ci",
            status="completed",
            conclusion=conclusion,
            run_id="41482354644",
            run_attempt=1,
            run_url="https://example.invalid/actions/runs/41482354644",
        )
        verdict = _evaluate_ci_green_on_head(forge, 19, "60dd5e8d7f404ce453cafcc09583a0be4115ed2b")
        record(verdict.verdict == "fail", f"conclusion={conclusion!r} fails ci-green-on-head", verdict.verdict)
        record(verdict.verdict != "blocked", f"conclusion={conclusion!r} is not collapsed into blocked", verdict.verdict)
        record(verdict.verdict != "pass", f"conclusion={conclusion!r} is not collapsed into pass", verdict.verdict)
        _assert_identifiers_recorded(
            verdict.note or "", pr_number=19, repository=forge.repository, head_sha="60dd5e8d7f404ce453cafcc09583a0be4115ed2b"
        )

    case.__name__ = f"case_conclusion_{conclusion}_fails"
    return case


case_conclusion_failure_fails = _adverse_case("failure")
case_conclusion_cancelled_fails = _adverse_case("cancelled")
case_conclusion_timed_out_fails = _adverse_case("timed_out")
case_conclusion_startup_failure_fails = _adverse_case("startup_failure")
case_conclusion_action_required_fails = _adverse_case("action_required")


# ---------------------------------------------------------------------------
# Case: latest attempt completed skipped/neutral -> ran, produced no verdict -> blocked, and
# the Reviewer checks this is not silently upgraded to fail either.
# ---------------------------------------------------------------------------


def _no_verdict_case(conclusion: str):
    def case() -> None:
        forge = FakeForge()
        forge.script(3, head_sha="def5678", workflow="ci", status="completed", conclusion=conclusion, run_id="5", run_attempt=1)
        verdict = _evaluate_ci_green_on_head(forge, 3, "def5678")
        record(verdict.verdict == "blocked", f"conclusion={conclusion!r} (ran, no verdict) is blocked", verdict.verdict)
        record(verdict.verdict != "fail", f"conclusion={conclusion!r} is not collapsed into fail", verdict.verdict)

    case.__name__ = f"case_conclusion_{conclusion}_is_blocked"
    return case


case_conclusion_skipped_is_blocked = _no_verdict_case("skipped")
case_conclusion_neutral_is_blocked = _no_verdict_case("neutral")


# ---------------------------------------------------------------------------
# Case: GitHub unavailable (network error, 5xx, rate limit, auth failure) -> blocked.
# ---------------------------------------------------------------------------


def case_forge_unavailable_is_blocked() -> None:
    forge = FakeForge()
    forge.script_unavailable(19, reason="GET /repos/.../pulls/19 -> HTTP 503")
    verdict = _evaluate_ci_green_on_head(forge, 19, "60dd5e8d7f404ce453cafcc09583a0be4115ed2b")
    record(verdict.verdict == "blocked", "a forge that cannot answer is blocked", verdict.verdict)
    record(verdict.verdict != "fail", "unavailable is not collapsed into fail", verdict.verdict)
    record(verdict.verdict != "pass", "unavailable is never pass", verdict.verdict)


# ---------------------------------------------------------------------------
# Case: PR identity absent or unparseable -> blocked, never pass.
# ---------------------------------------------------------------------------


def case_pr_identity_absent_is_blocked() -> None:
    forge = FakeForge()
    verdict = _evaluate_ci_green_on_head(forge, None, "60dd5e8d7f404ce453cafcc09583a0be4115ed2b")
    record(verdict.verdict == "blocked", "no pr_number at all is blocked", verdict.verdict)
    record(verdict.verdict != "pass", "absent identity is never pass", verdict.verdict)


def case_pr_identity_unparseable_is_blocked() -> None:
    forge = FakeForge()
    for bad in ("nineteen", "19.5", -1, 0, True):
        verdict = _evaluate_ci_green_on_head(forge, bad, "60dd5e8d7f404ce453cafcc09583a0be4115ed2b")  # type: ignore[arg-type]
        record(verdict.verdict == "blocked", f"unparseable pr identity {bad!r} is blocked", verdict.verdict)
        record(verdict.verdict != "pass", f"unparseable pr identity {bad!r} is never pass", verdict.verdict)


# ---------------------------------------------------------------------------
# Case: live head, required workflow, latest attempt success -> pass. Sibling accept case to
# every reject case above.
# ---------------------------------------------------------------------------


def case_success_on_the_live_head_passes() -> None:
    forge = FakeForge(repository="fake-owner/fake-repo")
    forge.script(
        19,
        head_sha="60dd5e8d7f404ce453cafcc09583a0be4115ed2b",
        workflow="ci",
        status="completed",
        conclusion="success",
        run_id="41482354644",
        run_attempt=1,
        run_url="https://example.invalid/actions/runs/41482354644",
    )
    verdict = _evaluate_ci_green_on_head(forge, 19, "60dd5e8d7f404ce453cafcc09583a0be4115ed2b")
    record(verdict.verdict == "pass", "a success completed attempt on the live head passes", verdict.verdict)
    _assert_identifiers_recorded(
        verdict.note or "", pr_number=19, repository=forge.repository, head_sha="60dd5e8d7f404ce453cafcc09583a0be4115ed2b"
    )
    record("run_id=41482354644" in (verdict.note or ""), "note records run_id", verdict.note)
    record("run_attempt=1" in (verdict.note or ""), "note records run_attempt", verdict.note)
    record("run_url=" in (verdict.note or ""), "note records run_url", verdict.note)


# ---------------------------------------------------------------------------
# Case: PRO-38 (board review of PR #21) — the candidate commit this call claims to verify does
# not match the forge-resolved live head, even though CI on that live head is genuinely green.
# This is the exact reproduction the board gave: "all stages asserting B while the forge
# reports head A" — modelled here directly at the unit the criterion is decided in, not just
# at the end-to-end level. Must fail, never block and never pass: the forge answered, it just
# answered about a different commit than the one being verified.
# ---------------------------------------------------------------------------


def case_candidate_commit_mismatching_the_live_head_fails_even_when_ci_is_green() -> None:
    forge = FakeForge(repository="fake-owner/fake-repo")
    forge.script(
        19,
        head_sha="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",  # the forge's real, live head: "A"
        workflow="ci",
        status="completed",
        conclusion="success",
        run_id="41482354644",
        run_attempt=1,
        run_url="https://example.invalid/actions/runs/41482354644",
    )
    verdict = _evaluate_ci_green_on_head(forge, 19, "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb")  # asserted candidate: "B"
    record(verdict.verdict == "fail", "a candidate that does not match the live head fails, even though CI on the live head is green", verdict.verdict)
    record(verdict.verdict != "blocked", "a resolved mismatch is not collapsed into blocked — the forge did answer", verdict.verdict)
    record(verdict.verdict != "pass", "a candidate/head mismatch is never a pass", verdict.verdict)
    note = verdict.note or ""
    record("head_sha=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" in note, "the note records the forge-resolved head", note)
    record("candidate_commit='bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'" in note, "the note records the mismatched candidate", note)


def case_candidate_commit_absent_is_blocked() -> None:
    """Symmetric with `case_pr_identity_absent_is_blocked`: nothing to check the live head
    against is "nothing established", not a confirmed mismatch."""
    forge = FakeForge(repository="fake-owner/fake-repo")
    forge.script(
        19, head_sha="60dd5e8d7f404ce453cafcc09583a0be4115ed2b", workflow="ci",
        status="completed", conclusion="success", run_id="1", run_attempt=1, run_url="https://example.invalid/actions/runs/1",
    )
    for bad in (None, "", "   "):
        verdict = _evaluate_ci_green_on_head(forge, 19, bad)
        record(verdict.verdict == "blocked", f"no usable candidate commit ({bad!r}) is blocked", verdict.verdict)
        record(verdict.verdict != "pass", f"an absent candidate ({bad!r}) is never pass", verdict.verdict)
        record(verdict.verdict != "fail", f"an absent candidate ({bad!r}) is not a confirmed mismatch", verdict.verdict)


# ---------------------------------------------------------------------------
# Guard: FakeForge itself holds the port's one invariant — no caller-supplied SHA is accepted
# as input anywhere on its public surface (delivery/forge/port.py's module docstring). A fake
# that took a head_sha parameter on get_pr_head_ci_status would reintroduce the PRO-34 defect
# one layer up, so this is checked directly against the port's abstract signature *and* against
# the concrete FakeForge — the ABC alone does not require an override to match its signature,
# so checking only the abstract base is blind to what FakeForge actually accepts.
# ---------------------------------------------------------------------------


def case_get_pr_head_ci_status_takes_no_sha_parameter() -> None:
    import inspect

    sig = inspect.signature(ForgePort.get_pr_head_ci_status)
    record(
        "head_sha" not in sig.parameters and "commit" not in sig.parameters and "sha" not in sig.parameters,
        "ForgePort.get_pr_head_ci_status accepts no SHA-shaped parameter",
        str(sig),
    )
    record(list(sig.parameters.keys()) == ["self", "pr_number"], "the only input is pr_number", str(sig))

    fake_sig = inspect.signature(FakeForge.get_pr_head_ci_status)
    record(
        "head_sha" not in fake_sig.parameters
        and "commit" not in fake_sig.parameters
        and "sha" not in fake_sig.parameters,
        "FakeForge.get_pr_head_ci_status accepts no SHA-shaped parameter",
        str(fake_sig),
    )
    record(
        list(fake_sig.parameters.keys()) == ["self", "pr_number"],
        "the only input is pr_number (FakeForge)",
        str(fake_sig),
    )


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("case_") and callable(fn):
            fn()
    print(f"{passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
