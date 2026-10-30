#!/usr/bin/env python3
"""Regression suite for PRO-13's adversarial review of the two-phase decision contract
(M1-10, ADR-0002 amendment): is the two-phase `request_human_decision` split real, or
cosmetic?

PRO-13 found three confirmed breaks here — none of them "the fake adapter is in-memory, what
did you expect": each was the *existing* contract suite (`tools/test_orchestration_port.py`)
failing to exercise the one thing the amendment exists to prove, or the port failing to
enforce a guarantee its own docstrings stated as settled. All three are fixed in
`delivery/orchestration/port.py`, `delivery/evidence.py` and `adapters/fake/adapter.py`; this
file is what keeps them fixed. Each case below failed before its fix and is confirmed to fail
again if the fix is reverted (checked by hand, not re-verified by CI on every run):

1. Cross-process resume: fixed by moving `FakeAdapter`'s answers out of a per-instance dict
   into a JSON sidecar file next to the trail, so a `FakeAdapter` built fresh in a second
   process can read an answer a first, now-exited process recorded.
2. Concurrent double-answer: fixed by `delivery.evidence.append_if_absent`, which holds a
   file lock across the "is this already answered" scan and the append, instead of doing
   them as two unsynchronized steps.
3. `supports_blocking` bypass: fixed by making `supports_blocking` a read-only property over
   a class attribute (`_supports_blocking`), so `adapter.supports_blocking = True` raises
   `AttributeError` instead of silently succeeding.

Run: python tools/test_two_phase_adversarial.py
"""

from __future__ import annotations

import json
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
# Finding 1: cross-process resume. DecisionHandle's own docstring claims "the process that
# resumes a decision need not be the process that opened it." The existing contract suite's
# case_accept_handle_round_trips_through_the_trail never tests this -- it opens and resumes on
# the *same* adapter instance in the *same* process. This reproduces the claim literally: write
# the trail in one interpreter, resume in a second, freshly started one, that shares nothing
# with the first but the trail file on disk.
# ---------------------------------------------------------------------------

_OPEN_SCRIPT = """
import sys
from pathlib import Path
sys.path.insert(0, {root!r})
sys.path.insert(0, {root!r} + "/tools")
from adapters.fake.adapter import FakeAdapter
from delivery.orchestration.port import DecisionOption

# Default `decide`: the fake auto-answers "yes" immediately, inside this process, before it
# exits. The answer existing is not in question -- whether a *different* process can ever see
# it is. `open_human_decision` itself only ever writes `human.decision_requested`, so the
# decision is still "pending" per the trail (no `human.decision_answered` yet) when this
# process exits, exactly as it would be mid-flight on a real platform.
fake = FakeAdapter(trail_path=Path({trail!r}))
handle = fake.open_human_decision(
    request_key="cross-process-attempt",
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


def case_cross_process_resume_resolves_on_the_fake_adapter() -> None:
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
        # decision need not be the process that opened it." A second, independent process must
        # be able to resume this. A result of "None" means the regression is back -- the answer
        # only lived in the first process's memory, not in anything durable.
        record(
            result_repr != "None",
            "cross-process: resume_human_decision from a second process must be able to "
            "resolve a decision opened by a first, now-exited process",
            f"got {result_repr!r}",
        )


# ---------------------------------------------------------------------------
# Finding 1, in the shape the lifecycle actually produces. The case above proves the answer
# store is durable across processes, but the opening process is still the one that produces
# the answer. That is not what a stage runner does. ADR-0002's whole reason for being
# two-phase is that the human answers *between* runs: the process that asks has exited, and
# the process that resumes has not started yet. So the answer must survive a gap in which
# neither of them is alive -- three processes, sharing nothing but the trail path.
#
# Written while verifying PR #9's PRO-13 fixes before recommending the merge. Every stage
# runner is built on this contract, so the regression suite should pin the claim ADR-0002
# makes, not the weakest arrangement that exercises the same code.
# ---------------------------------------------------------------------------

_OPEN_UNANSWERED_SCRIPT = """
import sys
from pathlib import Path
sys.path.insert(0, {root!r})
sys.path.insert(0, {root!r} + "/tools")
from adapters.fake.adapter import FakeAdapter
from delivery.orchestration.port import DecisionOption

# `decide` returning None: this process asks and exits without any answer existing anywhere.
fake = FakeAdapter(trail_path=Path({trail!r}), decide=lambda prompt, options: None)
handle = fake.open_human_decision(
    request_key="three-process-attempt",
    prompt="Ship it?",
    options=[DecisionOption(id="yes", label="Yes"), DecisionOption(id="no", label="No")],
    stage="release",
)
print(handle.id)
"""

_ANSWER_SCRIPT = """
import sys
from pathlib import Path
sys.path.insert(0, {root!r})
sys.path.insert(0, {root!r} + "/tools")
from adapters.fake.adapter import FakeAdapter

# A third process standing in for the human answering between runs -- neither the asker nor
# the resumer.
FakeAdapter(trail_path=Path({trail!r}), decide=lambda prompt, options: None).answer(
    {decision_id!r}, "yes", responder="human",
)
"""


def case_decision_survives_a_gap_with_no_live_process() -> None:
    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        opened = subprocess.run(
            [sys.executable, "-c", _OPEN_UNANSWERED_SCRIPT.format(root=str(ROOT), trail=str(trail))],
            capture_output=True, text=True, check=True,
        )
        decision_id = opened.stdout.strip()

        subprocess.run(
            [sys.executable, "-c", _ANSWER_SCRIPT.format(
                root=str(ROOT), trail=str(trail), decision_id=decision_id)],
            capture_output=True, text=True, check=True,
        )

        resumed = subprocess.run(
            [sys.executable, "-c", _RESUME_SCRIPT.format(root=str(ROOT), trail=str(trail))],
            capture_output=True, text=True, check=True,
        )
        result_repr = resumed.stdout.strip()
        record(
            result_repr != "None" and "option_id='yes'" in result_repr,
            "three-process: a decision opened by one process, answered by a second after it "
            "exited, and resumed by a third must resolve -- the asker is never alive at the "
            "same time as the answer",
            f"got {result_repr!r}",
        )

        answered = [
            line for line in trail.read_text(encoding="utf-8").splitlines()
            if line.strip() and json.loads(line)["type"] == "human.decision_answered"
        ]
        record(
            len(answered) == 1,
            "three-process: resuming across the gap records human.decision_answered exactly "
            "once",
            f"got {len(answered)}",
        )


# ---------------------------------------------------------------------------
# Finding 2: `human.decision_answered` must be recorded exactly once per decision, even when
# two resumes race the same already-answered decision (the realistic shape: two heartbeats
# both poll a decision the platform has already resolved).
# ---------------------------------------------------------------------------


def case_concurrent_resume_records_the_answer_exactly_once() -> None:
    # Widen the real check-then-append window deterministically, instead of relying on unlucky
    # thread scheduling. If `append_if_absent`'s lock is ever removed or bypassed, this sleep
    # turns the race back into something that reproduces every run instead of only under
    # contention.
    orig = OrchestrationPort._decision_already_answered

    def slow_check(self: OrchestrationPort, decision_id: str) -> bool:
        result = orig(self, decision_id)
        time.sleep(0.3)
        return result

    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        opener = FakeAdapter(trail_path=trail, decide=lambda p, o: None)
        handle = opener.open_human_decision(
            request_key="concurrent-resume-attempt",
            prompt="Ship?",
            options=[DecisionOption(id="yes", label="Yes"), DecisionOption(id="no", label="No")],
            stage="release",
        )
        # The platform already has the answer, in its own durable store (the fake's sidecar
        # file) -- not a dict private to one of the racing instances, since that would no
        # longer model a real platform (PRO-13 finding 1's fix).
        opener.answer(handle.id, "yes", responder="human")

        OrchestrationPort._decision_already_answered = slow_check
        try:
            racer_a = FakeAdapter(trail_path=trail)
            racer_b = FakeAdapter(trail_path=trail)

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
            "concurrency: human.decision_answered must be recorded exactly once even when two "
            "resumes race the same already-answered decision",
            f"got {len(answered_lines)} answered events: {answered_lines}",
        )
        record(
            all(r is not None for r in results),
            "concurrency: both racing callers must still get the real answer back, not just "
            "the one that won the write",
            f"got {results!r}",
        )


# ---------------------------------------------------------------------------
# Finding 3: `supports_blocking` must be enforced at construction, not by convention.
# `await_human_decision` is documented as "refused rather than quietly degraded into a sleep
# loop" when the adapter cannot honestly block; that guarantee is void if any caller can flip
# the flag on an already-built instance with one attribute assignment.
# ---------------------------------------------------------------------------


class _StubTransport:
    def __init__(self) -> None:
        self.calls = 0

    def create_work_item(self, *, title: str, parent_issue_id: str) -> str:
        return "w1"

    def create_decision(self, *, issue_id: str, prompt: str, options: Any, request_key: str) -> str:
        return "d1"

    def poll_decision(self, *, decision_id: str, issue_id: str) -> dict[str, Any] | None:
        self.calls += 1
        if self.calls < 2:
            return None
        return {"option_id": "yes", "responder": "human", "reason": None}


def case_supports_blocking_guard_cannot_be_bypassed_by_assignment() -> None:
    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        adapter = PaperclipAdapter(
            transport=_StubTransport(), issue_id="issue-1", trail_path=trail,
            project="p", run="r", core_version="0.0.0",
        )

        try:
            adapter.await_human_decision(request_key="blocking-guard-attempt", prompt="Proceed?", options=[DecisionOption(id="yes", label="Yes")])
            record(False, "guard: await_human_decision on the paperclip adapter must raise BlockingNotSupported", "it returned normally")
        except BlockingNotSupported:
            record(True, "guard: await_human_decision on the paperclip adapter raises BlockingNotSupported by default")

        # No subclassing, no private access: one attribute assignment on an ordinary instance.
        # This must now raise instead of silently succeeding.
        try:
            adapter.supports_blocking = True
            record(
                False,
                "guard: supports_blocking must be read-only on an instance (BUG: assignment "
                "succeeded, which is exactly the one-line bypass PRO-13 found)",
            )
        except AttributeError:
            record(True, "guard: assigning to supports_blocking on an instance raises AttributeError")


CASES = [
    case_cross_process_resume_resolves_on_the_fake_adapter,
    case_decision_survives_a_gap_with_no_live_process,
    case_concurrent_resume_records_the_answer_exactly_once,
    case_supports_blocking_guard_cannot_be_bypassed_by_assignment,
]


def main() -> int:
    for case in CASES:
        case()

    if failures:
        print(f"test_two_phase_adversarial: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        return 1

    print(f"test_two_phase_adversarial: clean -- {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
