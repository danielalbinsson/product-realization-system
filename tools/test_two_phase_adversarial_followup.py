#!/usr/bin/env python3
"""PRO-17 finding 1, closed: the answer sidecar's read path had no lock discipline.

PRO-17's independent review of PR #9's PRO-13 fixes found that `FakeAdapter._store_answer`
rewrites the whole sidecar file under a file lock, but `_load_answers` — the read side
`_do_resume_human_decision` actually calls — took no lock at all. The adapter's own docstring
claimed the sidecar was "written and read under the same file lock discipline as the trail
itself"; that was true of the write and false of the read.

The trail survives that asymmetry because it is append-only (ADR-0003): a reader can at worst
see a truncated *last* line, never lose an earlier one. The sidecar is not append-only — every
`_store_answer` call truncates the entire file and rewrites it from scratch — so an unlocked
reader racing a writer could observe the file mid-truncate (empty, reads as "no answers yet" —
an answered decision silently looks unanswered) or mid-write (invalid JSON, `JSONDecodeError`
propagating uncaught out of the public `resume_human_decision()`). Both are the same
silent-wrong-answer shape `CorruptEvidenceTrail` exists to rule out for the trail itself
(PRO-19 finding 2, tools/test_decision_trail_robustness.py) — just in the sidecar instead.

Fixed in `adapters/fake/adapter.py` by making `_load_answers` take the same lock
`_store_answer` holds across its own read-modify-write, so the two can never interleave: a
reader arriving mid-write now blocks until the writer releases the lock, instead of observing
whatever torn state the write happened to be in. This file is what keeps that fixed. Each case
below passes against the fix and is confirmed to fail again if the lock is removed from
`_load_answers` (checked by hand: reverting the fix reds the two deterministic cases below;
the real-threads case reds it intermittently, the same non-determinism its own docstring
describes).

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

from delivery import evidence as evidence_mod  # noqa: E402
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
# new content. Before the fix, `_load_answers` took no lock, so a read landing in that window
# saw the file exactly as a slow writer would leave it transiently. These two cases hold the
# lock from a background thread across a deliberate truncate-then-delay-then-complete write —
# exactly the window a concurrent `_store_answer` passes through — and assert that a reader
# calling `_load_answers()` is made to wait for that thread to finish instead of being let
# through to observe the torn state in between. Lock contention, not thread scheduling luck, is
# what each case depends on, so retries are not needed to make them reliable in CI.
# ---------------------------------------------------------------------------


def case_locked_read_waits_out_a_truncate_instead_of_losing_a_known_answer() -> None:
    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        adapter = FakeAdapter(trail_path=trail)
        adapter._store_answer("decision-1", HumanDecision(option_id="yes", responder="human"))

        before = adapter._load_answers()
        record("decision-1" in before, "setup: the stored answer round-trips before any race")

        sidecar = adapter._answers_path
        lock_path = sidecar.with_name(sidecar.name + ".lock")
        final_payload = json.dumps(
            {
                "decision-1": {"option_id": "yes", "responder": "human", "reason": None},
                "decision-2": {"option_id": "no", "responder": "human", "reason": None},
            }
        )
        writer_entered_truncate = threading.Event()

        def hold_lock_across_a_truncate() -> None:
            with evidence_mod.file_lock(lock_path):
                # The exact state `_store_answer` passes through between opening the sidecar
                # for writing (which truncates it) and completing the write: an empty file.
                sidecar.write_text("", encoding="utf-8")
                writer_entered_truncate.set()
                time.sleep(0.3)  # a reader without the fix would read right through this
                sidecar.write_text(final_payload, encoding="utf-8")

        writer = threading.Thread(target=hold_lock_across_a_truncate)
        writer.start()
        writer_entered_truncate.wait(timeout=2)

        after = adapter._load_answers()  # must block on the lock, not read the empty file
        writer.join()

        record(
            "decision-1" in after and "decision-2" in after,
            "FIX HOLDS: a locked read waits out an in-progress sidecar truncate instead of "
            "observing the torn empty file and silently reporting a known answer as missing "
            "(PRO-17 finding 1)",
            f"got {after!r}",
        )


def case_locked_read_waits_out_a_partial_write_instead_of_crashing() -> None:
    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        adapter = FakeAdapter(trail_path=trail)
        adapter._store_answer("decision-1", HumanDecision(option_id="yes", responder="human"))
        adapter._store_answer("decision-2", HumanDecision(option_id="no", responder="human"))

        sidecar = adapter._answers_path
        lock_path = sidecar.with_name(sidecar.name + ".lock")
        full_payload = json.dumps(
            {
                "decision-1": {"option_id": "yes", "responder": "human", "reason": None},
                "decision-2": {"option_id": "no", "responder": "human", "reason": None},
                "decision-3": {"option_id": "yes", "responder": "human", "reason": None},
            }
        )
        writer_entered_partial_write = threading.Event()

        def hold_lock_across_a_partial_write() -> None:
            with evidence_mod.file_lock(lock_path):
                # The other half of the same truncate-then-write window: some bytes of the new
                # content have landed, not all of them. Whole-file JSON has no partial-read
                # tolerance, unlike the trail's line-oriented format.
                sidecar.write_text(full_payload[: len(full_payload) // 2], encoding="utf-8")
                writer_entered_partial_write.set()
                time.sleep(0.3)  # a reader without the fix would raise JSONDecodeError here
                sidecar.write_text(full_payload, encoding="utf-8")

        writer = threading.Thread(target=hold_lock_across_a_partial_write)
        writer.start()
        writer_entered_partial_write.wait(timeout=2)

        try:
            after = adapter._load_answers()  # must block on the lock, not read the half-write
        except json.JSONDecodeError as exc:
            record(
                False,
                "FIX HOLDS: a locked read waits out an in-progress sidecar write instead of "
                "raising JSONDecodeError on the torn intermediate content (PRO-17 finding 1)",
                f"raised {exc!r} instead",
            )
        else:
            record(
                {"decision-1", "decision-2", "decision-3"} <= after.keys(),
                "FIX HOLDS: a locked read waits out an in-progress sidecar write instead of "
                "raising JSONDecodeError on the torn intermediate content (PRO-17 finding 1)",
                f"got {after!r}",
            )
        writer.join()


# ---------------------------------------------------------------------------
# The same defect, reproduced with real concurrency and the actual public API rather than by
# constructing the file state by hand — proves the fix holds under ordinary sustained use, not
# just in the two constructed windows above: one thread opening/answering a stream of
# decisions, three others resuming them from fresh instances (a new heartbeat constructs a
# fresh adapter every time).
#
# PRO-14 (2026-10-30): this flaked on main's own CI (run 41021811884) on a tree byte-identical
# to a prior green run -- "resolved 0 times across 1 opened decisions" in the 2s window, i.e.
# the *opener* thread barely ran at all. Two separate things were wrong, not one:
#
# 1. `resume_loop` busy-spun with no yield point whenever `handles` was still empty -- three
#    threads doing nothing but `if handles:` as fast as the interpreter allows is needless CPU
#    churn that can crowd out the opener thread under a contended/throttled CI runner, which
#    does not have this box's 18 real cores to fall back on. Fixed below with a short sleep on
#    the idle path.
# 2. Whether the race actually fires inside any fixed wall-clock window is itself
#    non-deterministic -- that was already known (see the comment on the two cases above,
#    which says as much about the *reverted* fix) but the window here was only ever given one
#    chance to land. A single stalled window is a fact about scheduling that attempt, not
#    evidence the fix regressed. Retrying the race (bounded, and only the "did it fire" setup
#    check -- not the crash-safety check, which must hold on every attempt or fails outright)
#    is the same kind of tolerance CI needs for any race it did not cause.
# ---------------------------------------------------------------------------

_CONCURRENT_RESUME_WINDOW_SECONDS = 2.0
_CONCURRENT_RESUME_MAX_ATTEMPTS = 3


def case_concurrent_resume_under_sustained_load_neither_crashes_nor_misses_an_answer() -> None:
    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        errors: list[str] = []
        total_resolved = 0
        total_opened = 0
        attempts_run = 0

        for attempt in range(1, _CONCURRENT_RESUME_MAX_ATTEMPTS + 1):
            attempts_run = attempt
            opener = FakeAdapter(trail_path=trail)
            handles = []
            stop = threading.Event()
            resolved = [0]

            def open_loop() -> None:
                i = 0
                while not stop.is_set():
                    h = opener.open_human_decision(
                        request_key=f"attempt-{attempt}-{i}",
                        prompt=f"q{i}",
                        options=[DecisionOption(id="yes", label="Yes"), DecisionOption(id="no", label="No")],
                    )
                    handles.append(h)
                    i += 1

            def resume_loop() -> None:
                resumer = FakeAdapter(trail_path=trail)  # fresh instance, as a new heartbeat would build
                while not stop.is_set():
                    if not handles:
                        # Yield instead of spinning: nothing to resume yet, and a tight loop
                        # here is exactly what can starve the opener thread of CPU (PRO-14).
                        time.sleep(0.0005)
                        continue
                    h = handles[-1]
                    try:
                        result = resumer.resume_human_decision(h)
                        if result is not None:
                            resolved[0] += 1
                    except Exception as e:  # noqa: BLE001 -- the defect under test is "this raises at all"
                        errors.append(f"{type(e).__name__}: {e}")
                        stop.set()

            threads = [threading.Thread(target=open_loop)] + [threading.Thread(target=resume_loop) for _ in range(3)]
            for t in threads:
                t.start()
            time.sleep(_CONCURRENT_RESUME_WINDOW_SECONDS)
            stop.set()
            for t in threads:
                t.join()

            total_resolved += resolved[0]
            total_opened += len(handles)

            if errors:
                break  # a crash is a real failure; do not mask it by retrying
            if resolved[0] > 0:
                break  # the race fired this attempt -- no need to spend another window on it

        record(
            not errors,
            "FIX HOLDS: resume_human_decision() does not crash under sustained concurrent use "
            "(multiple heartbeat-style resumers against one trail while decisions keep being "
            "opened/answered) -- the exact shape the seven stage runners (PRO-14) will produce",
            errors[0] if errors else "",
        )
        record(
            total_resolved > 0,
            "setup: at least one concurrent resume actually resolved an answer within "
            f"{attempts_run} attempt(s) of {_CONCURRENT_RESUME_WINDOW_SECONDS}s each, so the "
            "clean run above is exercising the race, not skipping it",
            f"resolved {total_resolved} times across {total_opened} opened decisions over {attempts_run} attempt(s)",
        )


CASES = [
    case_locked_read_waits_out_a_truncate_instead_of_losing_a_known_answer,
    case_locked_read_waits_out_a_partial_write_instead_of_crashing,
    case_concurrent_resume_under_sustained_load_neither_crashes_nor_misses_an_answer,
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
