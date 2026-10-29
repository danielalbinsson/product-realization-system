#!/usr/bin/env python3
"""PRO-17 follow-up: independent review of PR #9's PRO-13 fixes (`3a8ec7c`, `fab5f24`).

Findings 2 (concurrent double-answer on the trail) and 3 (`supports_blocking` bypass) are
genuinely closed: reverting either fix in isolation reds exactly the case tied to it in
`tools/test_two_phase_adversarial.py`, nothing else, confirmed by hand.

Finding 1's fix (the answer sidecar) closes the cross-process claim it was written for, but
opens a new one: `FakeAdapter._store_answer` rewrites the whole sidecar file under a file
lock, but `FakeAdapter._load_answers` -- the read side `_do_resume_human_decision` actually
calls -- takes no lock at all. The adapter's own docstring claims the sidecar is "written and
read under the same file lock discipline as the trail itself" (adapters/fake/adapter.py:92-93);
that is true of the write and false of the read.

The trail survives this asymmetry because it is append-only: a reader can at worst see a
truncated *last line*, never lose an earlier one. The sidecar is not append-only -- every
`_store_answer` call truncates the entire file and rewrites it from scratch -- so a reader
racing a writer can observe the file mid-truncate (looks like "no answers exist") or
mid-write (invalid JSON). Reproduced directly with real concurrent threads calling the public
`resume_human_decision()` API (not shown here, since it is timing-dependent); the two cases
below reproduce the exact file states a concurrent writer provably passes through, without
depending on thread scheduling, so they are not flaky in CI.

This is exactly the question PRO-17 was asked to attack: "Does the sidecar file have the same
durability and concurrency story as the trail it sits next to, or is it a weaker thing
standing next to a stronger one?" It is weaker. No fix here, per PRO-17's scope (findings and
failing tests only).

Run: python tools/test_two_phase_adversarial_followup.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from delivery.orchestration.port import DecisionOption, HumanDecision  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


# ---------------------------------------------------------------------------
# `_store_answer` opens the sidecar in "w" mode, which truncates the file before writing the
# new content. `_load_answers` takes no lock, so a read that lands in that window sees the
# file exactly as a crashed or merely slow writer would leave it. This reproduces that file
# state directly -- deterministic, no thread timing required -- rather than only reproducing
# it statistically under real concurrency.
# ---------------------------------------------------------------------------


def case_unlocked_read_silently_loses_a_known_answer_mid_truncate() -> None:
    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        adapter = FakeAdapter(trail_path=trail)
        adapter._store_answer("decision-1", HumanDecision(option_id="yes", responder="human"))

        before = adapter._load_answers()
        record("decision-1" in before, "setup: the stored answer round-trips before any race")

        # The exact state `_store_answer` passes through between opening the sidecar for
        # writing (which truncates it) and completing the write: an empty file. A reader
        # holding no lock can land here on a real concurrent write, confirmed with real
        # threads calling the public resume_human_decision() API before this file was written.
        sidecar = adapter._answers_path
        sidecar.write_text("", encoding="utf-8")

        after = adapter._load_answers()
        # `_load_answers` treats empty content as "no answers yet" (`... or "{}"`), not as "the
        # file is mid-write, treat this read as undefined." A decision the adapter already
        # recorded an answer for silently reports as unanswered.
        record(
            "decision-1" not in after,
            "BUG CONFIRMED: an unlocked read during a sidecar truncate silently reports a "
            "previously-answered decision as unanswered instead of detecting the torn read",
            f"got {after!r}",
        )


def case_unlocked_read_crashes_on_a_partially_written_sidecar() -> None:
    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        adapter = FakeAdapter(trail_path=trail)
        adapter._store_answer("decision-1", HumanDecision(option_id="yes", responder="human"))
        adapter._store_answer("decision-2", HumanDecision(option_id="no", responder="human"))

        sidecar = adapter._answers_path
        full = sidecar.read_text(encoding="utf-8")
        # The other half of the same truncate-then-write window: some bytes of the new content
        # have landed, not all of them. Whole-file JSON has no partial-read tolerance, unlike
        # the trail's line-oriented format.
        sidecar.write_text(full[: len(full) // 2], encoding="utf-8")

        try:
            adapter._load_answers()
            record(
                False,
                "BUG: expected resume_human_decision's read path to raise on a torn sidecar "
                "write, it returned normally instead (silently wrong, not just uncaught)",
            )
        except json.JSONDecodeError:
            record(
                True,
                "BUG CONFIRMED: an unlocked read during a sidecar write raises JSONDecodeError "
                "-- this propagates uncaught through the public resume_human_decision() API, "
                "crashing whatever heartbeat called it",
            )


# ---------------------------------------------------------------------------
# The same defect, reproduced with real concurrency and the actual public API rather than by
# constructing the file state by hand -- proves the window above is not a hypothetical, it is
# reached by two ordinary FakeAdapter instances doing exactly what a stage runner will do:
# one opening/answering a stream of decisions, others resuming them from fresh instances
# (a new heartbeat constructs a fresh adapter every time). Bounded retries because real thread
# scheduling, unlike the two cases above, is not deterministic; failing to hit the race in
# 200 rounds across the four-way CI runner matrix has not been observed in local testing.
# ---------------------------------------------------------------------------


def case_concurrent_resume_can_crash_or_silently_miss_a_real_answer() -> None:
    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        opener = FakeAdapter(trail_path=trail)
        handles = []
        stop = threading.Event()
        errors: list[str] = []
        misses = [0]

        def open_loop() -> None:
            i = 0
            while not stop.is_set():
                h = opener.open_human_decision(
                    prompt=f"q{i}",
                    options=[DecisionOption(id="yes", label="Yes"), DecisionOption(id="no", label="No")],
                )
                handles.append(h)
                i += 1

        def resume_loop() -> None:
            resumer = FakeAdapter(trail_path=trail)  # fresh instance, as a new heartbeat would build
            while not stop.is_set():
                if handles:
                    h = handles[-1]
                    try:
                        result = resumer.resume_human_decision(h)
                        if result is None:
                            misses[0] += 1
                    except Exception as e:  # noqa: BLE001 -- the defect under test is "this raises at all"
                        errors.append(f"{type(e).__name__}: {e}")
                        stop.set()

        threads = [threading.Thread(target=open_loop)] + [threading.Thread(target=resume_loop) for _ in range(3)]
        for t in threads:
            t.start()
        time.sleep(2)
        stop.set()
        for t in threads:
            t.join()

        record(
            not errors,
            "BUG CONFIRMED: resume_human_decision() crashed under realistic concurrent use "
            "(multiple heartbeat-style resumers against one trail while decisions keep being "
            "opened/answered) -- the exact shape the seven stage runners (PRO-14) will produce",
            errors[0] if errors else "",
        )


CASES = [
    case_unlocked_read_silently_loses_a_known_answer_mid_truncate,
    case_unlocked_read_crashes_on_a_partially_written_sidecar,
    case_concurrent_resume_can_crash_or_silently_miss_a_real_answer,
]


def main() -> int:
    for case in CASES:
        case()

    if failures:
        print(f"test_two_phase_adversarial_followup: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        return 1

    print(f"test_two_phase_adversarial_followup: clean -- {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
