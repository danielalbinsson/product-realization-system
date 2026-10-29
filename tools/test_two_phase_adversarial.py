#!/usr/bin/env python3
"""PRO-13 adversarial review of PR #9 (M1-10, ADR-0002 amendment): is the two-phase
`request_human_decision` split real, or cosmetic?

This PR is deliberately red. Per the standing review discipline (PRO-5/PRO-8): findings and
failing tests are the reviewer's deliverable; fixes go to the Engineer or back to the author.
Nothing here changes any production code path.

Each case below reproduces a gap between a claim the amendment makes and what the code
actually does. None of them are "the fake adapter is in-memory, what did you expect" — each
one is the *existing* contract suite (`tools/test_orchestration_port.py`) failing to exercise
the one thing the amendment exists to prove, or the port failing to enforce a guarantee its
own docstrings state as settled.

Run: python tools/test_two_phase_adversarial.py
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from adapters.paperclip.adapter import PaperclipAdapter  # noqa: E402
from delivery.orchestration.port import (  # noqa: E402
    BlockingNotSupported,
    DecisionOption,
    HumanDecision,
    OrchestrationPort,
    pending_decisions,
)

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


# ---------------------------------------------------------------------------
# Claim 1 (DecisionHandle docstring, delivery/orchestration/port.py):
# "the process that resumes a decision need not be the process that opened it."
#
# tools/test_orchestration_port.py's case_accept_handle_round_trips_through_the_trail proves
# the *handle* round-trips through JSON (DecisionHandle.from_dict/to_dict) -- it does not prove
# the claim above, because it opens and resumes on the *same* adapter instance in the *same*
# process. This reproduces the claim literally: write the trail in one interpreter, resume in
# a second, freshly started one, that shares nothing with the first but the trail file on disk.
# ---------------------------------------------------------------------------

_OPEN_SCRIPT = """
import sys
from pathlib import Path
sys.path.insert(0, {root!r})
sys.path.insert(0, {root!r} + "/tools")
from adapters.fake.adapter import FakeAdapter
from delivery.orchestration.port import DecisionOption

fake = FakeAdapter(trail_path=Path({trail!r}), decide=lambda p, opts: None)
handle = fake.open_human_decision(
    prompt="Ship it?",
    options=[DecisionOption(id="yes", label="Yes"), DecisionOption(id="no", label="No")],
    stage="release",
)
print(handle.id)
"""

_RESUME_SCRIPT = """
import sys
from pathlib import Path
sys.path.insert(0, {root!r})
sys.path.insert(0, {root!r} + "/tools")
from adapters.fake.adapter import FakeAdapter
from delivery.orchestration.port import pending_decisions

trail = Path({trail!r})
pending = pending_decisions(trail)
assert len(pending) == 1, pending
handle = pending[0]

# A brand new adapter instance, as a later heartbeat/run would construct: nothing is shared
# with the process that opened the decision except this trail file.
fresh = FakeAdapter(trail_path=trail)
result = fresh.resume_human_decision(handle)
print(repr(result))
"""


def case_cross_process_resume_never_resolves_on_the_fake_adapter() -> None:
    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        opened = subprocess.run(
            [sys.executable, "-c", _OPEN_SCRIPT.format(root=str(ROOT), trail=str(trail))],
            capture_output=True, text=True, check=True,
        )
        decision_id = opened.stdout.strip()
        record(bool(decision_id), "cross-process: process A opened a decision", opened.stderr)

        resumed = subprocess.run(
            [sys.executable, "-c", _RESUME_SCRIPT.format(root=str(ROOT), trail=str(trail))],
            capture_output=True, text=True, check=True,
        )
        result_repr = resumed.stdout.strip()
        # The claim under test (DecisionHandle's own docstring): "the process that resumes a
        # decision need not be the process that opened it." A second, independent process
        # should therefore be able to resume this. It cannot -- FakeAdapter's answer lives in
        # a plain Python dict scoped to the instance that opened it, not in anything the trail
        # or the handle carries. This is the one adapter the whole test suite trusts as ground
        # truth for "works on every adapter" (adapters/fake/adapter.py: "what everything else
        # in the system tests against") -- and it structurally cannot honor the amendment's
        # central claim. A result of "None" here means the bug reproduced.
        record(
            result_repr != "None",
            "cross-process: resume_human_decision from a second process must be able to "
            "resolve a decision opened by a first, now-exited process (BUG: it returns None "
            "forever on the fake adapter -- the answer lived only in the first process's "
            "memory, not in anything durable)",
            f"got {result_repr!r}",
        )


# ---------------------------------------------------------------------------
# Claim 2 (resume_human_decision docstring): "the human.decision_answered event is recorded
# exactly once per decision." The guard is a read-then-append check
# (`_decision_already_answered` scans the trail, then `record_evidence` appends) with no lock
# around the two steps. Two concurrent resumes racing the same already-answered decision can
# both pass the check before either appends.
# ---------------------------------------------------------------------------


def case_concurrent_resume_double_records_the_answer() -> None:
    # Widen the real, unsynchronized TOCTOU window between "scan the trail" and "append the
    # answer" deterministically, instead of relying on unlucky thread scheduling. The race is
    # in the production code (no lock guards the read-then-append in
    # OrchestrationPort._decision_already_answered / resume_human_decision); the sleep only
    # makes it land every run instead of only under contention.
    orig = OrchestrationPort._decision_already_answered

    def slow_check(self: OrchestrationPort, decision_id: str) -> bool:
        result = orig(self, decision_id)
        time.sleep(0.3)
        return result

    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        opener = FakeAdapter(trail_path=trail, decide=lambda p, o: None)
        handle = opener.open_human_decision(
            prompt="Ship?",
            options=[DecisionOption(id="yes", label="Yes"), DecisionOption(id="no", label="No")],
            stage="release",
        )

        OrchestrationPort._decision_already_answered = slow_check
        try:
            racer_a = FakeAdapter(trail_path=trail)
            racer_b = FakeAdapter(trail_path=trail)
            # Both adapters see the same, already-available answer -- this models the real
            # shape: the platform already has the answer, two heartbeats both poll it.
            racer_a._answers[handle.id] = HumanDecision(option_id="yes", responder="human")
            racer_b._answers[handle.id] = HumanDecision(option_id="yes", responder="human")

            results: list[Any] = [None, None]

            def run(idx: int, adapter: FakeAdapter) -> None:
                results[idx] = adapter.resume_human_decision(handle)

            t1 = threading.Thread(target=run, args=(0, racer_a))
            t2 = threading.Thread(target=run, args=(1, racer_b))
            t1.start(); t2.start()
            t1.join(); t2.join()
        finally:
            OrchestrationPort._decision_already_answered = orig

        answered_lines = [
            line for line in trail.read_text(encoding="utf-8").splitlines()
            if '"human.decision_answered"' in line
        ]
        record(
            len(answered_lines) == 1,
            "concurrency: human.decision_answered is recorded exactly once even when two "
            "resumes race the same already-answered decision (BUG: the read-then-append check "
            "in OrchestrationPort._decision_already_answered is unsynchronized)",
            f"got {len(answered_lines)} answered events: {answered_lines}",
        )


# ---------------------------------------------------------------------------
# Claim 3 (OrchestrationPort.supports_blocking docstring / await_human_decision docstring):
# blocking is "refused, not discouraged" -- `await_human_decision` "refuses to run" when
# `supports_blocking` is False. It is an ordinary mutable instance attribute, not enforced at
# construction; nothing stops a caller from flipping it and reaching exactly the sleep loop
# BlockingNotSupported exists to prevent.
# ---------------------------------------------------------------------------


class _StubTransport:
    def __init__(self) -> None:
        self.calls = 0

    def create_work_item(self, *, title: str, parent_issue_id: str) -> str:
        return "w1"

    def create_decision(self, *, issue_id: str, prompt: str, options: Any) -> str:
        return "d1"

    def poll_decision(self, *, decision_id: str, issue_id: str) -> dict[str, Any] | None:
        self.calls += 1
        if self.calls < 2:
            return None
        return {"option_id": "yes", "responder": "human", "reason": None}


def case_supports_blocking_guard_is_a_one_line_bypass() -> None:
    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        adapter = PaperclipAdapter(
            transport=_StubTransport(), issue_id="issue-1", trail_path=trail,
            project="p", run="r", core_version="0.0.0",
        )

        try:
            adapter.await_human_decision(prompt="Proceed?", options=[DecisionOption(id="yes", label="Yes")])
            record(False, "guard: await_human_decision on the paperclip adapter must raise BlockingNotSupported", "it returned normally")
        except BlockingNotSupported:
            record(True, "guard: await_human_decision on the paperclip adapter raises BlockingNotSupported by default")

        # No subclassing, no private access: one attribute assignment on an ordinary instance.
        adapter.supports_blocking = True
        try:
            decision = adapter.await_human_decision(
                prompt="Proceed?", options=[DecisionOption(id="yes", label="Yes")], poll_interval_seconds=0.01,
            )
            record(
                False,
                "guard: setting supports_blocking=True on a live paperclip-adapter instance "
                "must still be refused (BUG: it instead reaches the forbidden sleep loop and "
                "returns an answer)",
                f"got {decision!r}",
            )
        except BlockingNotSupported:
            record(True, "guard: supports_blocking=True on the instance is still refused")


CASES = [
    case_cross_process_resume_never_resolves_on_the_fake_adapter,
    case_concurrent_resume_double_records_the_answer,
    case_supports_blocking_guard_is_a_one_line_bypass,
]


def main() -> int:
    for case in CASES:
        case()

    if failures:
        print(f"test_two_phase_adversarial: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        print(
            "\nEach failure above is a reproduction, not a hypothesis (PRO-13). None of them "
            "are fixed here -- see the PRO-13 review on PR #9 for what would close each gap."
        )
        return 1

    print(f"test_two_phase_adversarial: clean -- {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
