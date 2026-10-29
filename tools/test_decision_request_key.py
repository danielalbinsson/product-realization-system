#!/usr/bin/env python3
"""Regression suite for PRO-18: a decision *attempt* has an identity, and it is explicit.

The M1-10 amendment (ADR-0002) split `requestHumanDecision` into `open` and `resume`, which
raised a question the old blocking call never had to answer: when a later run opens a decision
again, is it retrying the attempt already in flight, or starting a new one? Until this change
the caller was never asked — identity was *inferred* from the question's wording, by hashing
the prompt and option ids into the platform's idempotency key. Both inferences were wrong, and
both were reproduced before this file was written:

1. **A retry looked new.** The control plane deduplicated on the content hash and returned the
   interaction that already existed, but the port recorded a second `human.decision_requested`
   against that same id. `tools/validate.py` rejects a reused decision id, so an ordinary
   retry across runs produced an *invalid evidence trail*.
2. **A new attempt looked like a retry.** `approve-release` asks the same sentence every time
   it is asked. An approval opened after a rejection and rework hashed to the key of the
   approval given for the *previous* candidate, so the control plane handed back the
   already-answered card and `resume_human_decision` returned the old approval on its first
   call. A changed release shipped on an approval nobody gave it.

The fix is `request_key`: caller-chosen, required, carried on the handle, written to the
trail, and used as the platform's idempotency key. Same key is the same attempt; a different
key is a different attempt, whatever the words say.

## Why these cases use real subprocesses

Because the claim is about runs, not calls. The same discipline as
`tools/test_two_phase_adversarial.py`, and for the same reason it was needed there: an
in-process retry can pass on state the real arrangement does not have. A Paperclip agent runs
in short heartbeats — the retrying run shares nothing with the run that opened the decision
except the trail on disk and the request key it recomputed for itself. Anything these cases
prove, they prove against that.

Run: python tools/test_decision_request_key.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from validate import evidence_problems, load_schema  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


# ---------------------------------------------------------------------------
# One "run" is one interpreter. Nothing is shared with the next but the trail path and the
# answer store beside it — which is what a heartbeat actually has.
# ---------------------------------------------------------------------------

_PRELUDE = """
import json, sys
from pathlib import Path
sys.path.insert(0, {root!r})
from adapters.fake.adapter import FakeAdapter
from delivery.orchestration.port import DecisionOption, pending_decisions

TRAIL = Path({trail!r})
OPTIONS = [DecisionOption(id="approve", label="Approve"), DecisionOption(id="reject", label="Reject")]
PROMPT = "Approve the release?"

def adapter(**kwargs):
    # `decide` returning None: nothing is answered by the act of asking. A human answers,
    # later, in a process of their own (`answer_run` below).
    return FakeAdapter(trail_path=TRAIL, decide=lambda prompt, options: None, **kwargs)
"""


def run(trail: Path, body: str) -> str:
    """One run. Returns its stdout, and raises with the run's stderr if it failed."""
    script = _PRELUDE.format(root=str(ROOT), trail=str(trail)) + body
    completed = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True
    )
    if completed.returncode != 0:
        raise AssertionError(f"run failed:\n{completed.stderr}")
    return completed.stdout.strip()


_ENTER_RELEASE = """
adapter().record_evidence({"type": "stage.entered", "stage": "release"})
"""

def _open_run(
    trail: Path,
    request_key: str,
    *,
    prompt: str | None = None,
    work_item: str | None = None,
    stage: str | None = "release",
) -> str:
    prompt_line = f"PROMPT = {prompt!r}\n" if prompt is not None else ""
    stage_arg = f", stage={stage!r}" if stage is not None else ""
    work_item_arg = f", work_item={work_item!r}" if work_item is not None else ""
    return run(
        trail,
        prompt_line
        + f"""
print(adapter().open_human_decision(
    request_key={request_key!r}, prompt=PROMPT, options=OPTIONS{stage_arg}{work_item_arg},
).id)
""",
    )


def _resume_run(trail: Path, request_key: str) -> str:
    """A resuming run as a real one works: it recovers the handle from the trail by its own
    request key, having kept nothing from the run that opened it."""
    return run(
        trail,
        f"""
from delivery.orchestration.port import recorded_request
handle = recorded_request(TRAIL, {request_key!r})
assert handle is not None, "no decision recorded for this request key"
print(repr(adapter().resume_human_decision(handle)))
""",
    )


def _answer_run(trail: Path, decision_id: str, option_id: str) -> None:
    """The human, in a process that is neither the asker nor the resumer."""
    run(trail, f"\nadapter().answer({decision_id!r}, {option_id!r}, responder='sponsor')\n")


def _events(trail: Path, event_type: str | None = None) -> list[dict[str, Any]]:
    if not trail.exists():
        return []
    events = [json.loads(line) for line in trail.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [e for e in events if event_type is None or e.get("type") == event_type]


def _trail_problems(trail: Path) -> list[str]:
    validator = load_schema("evidence/schema/event.schema.json")
    return evidence_problems(trail.read_text(encoding="utf-8").splitlines(), "trail.jsonl", validator)


# ---------------------------------------------------------------------------
# 1. Retrying one attempt across runs returns one handle and records one request.
# ---------------------------------------------------------------------------


def case_retry_across_runs_is_one_handle_and_one_request() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        run(trail, _ENTER_RELEASE)

        key = "approve-release:commit-aaa:attempt-1"
        # Four runs, each believing it may be the first — which is what a retry is when the
        # run that opened the decision died before it could pass anything on.
        ids = [_open_run(trail, key) for _ in range(4)]

        record(
            len(set(ids)) == 1 and all(ids),
            "retry: four runs opening one request_key get one decision handle back",
            f"got {sorted(set(ids))}",
        )
        requested = _events(trail, "human.decision_requested")
        record(
            len(requested) == 1,
            "retry: four runs opening one request_key record exactly one human.decision_requested",
            f"got {len(requested)}",
        )
        if requested:
            record(
                requested[0]["decision"].get("request_key") == key,
                "retry: the one request event names the attempt",
                str(requested[0]["decision"]),
            )
            record(
                requested[0]["decision"]["id"] == ids[0],
                "retry: the recorded decision is the one every run was handed",
            )

        # The failure this used to produce, stated directly: a retry made the trail invalid,
        # because two request events named one decision id.
        record(
            not _trail_problems(trail),
            "retry: the trail a retried attempt leaves behind is valid",
            str(_trail_problems(trail)),
        )


def case_retry_after_the_answer_still_resolves_to_the_same_decision() -> None:
    """A retry does not stop being a retry once the human has answered.

    The trail lookup therefore has to find answered attempts too. If it only returned
    *pending* ones — the obvious implementation, since `pending_decisions` already exists —
    a run that retried after the answer landed would see nothing, open a second decision, and
    put the same question in front of the human again."""
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        run(trail, _ENTER_RELEASE)
        key = "approve-release:commit-aaa:attempt-1"

        decision_id = _open_run(trail, key)
        _answer_run(trail, decision_id, "approve")
        _resume_run(trail, key)

        retried = _open_run(trail, key)
        record(
            retried == decision_id,
            "retry-after-answer: retrying a settled attempt returns the same decision, not a new one",
            f"got {retried!r}, expected {decision_id!r}",
        )
        record(
            len(_events(trail, "human.decision_requested")) == 1,
            "retry-after-answer: and records no second request",
            str(len(_events(trail, "human.decision_requested"))),
        )
        record(
            len(_events(trail, "human.decision_answered")) == 1,
            "retry-after-answer: and no second answer",
        )
        record(not _trail_problems(trail), "retry-after-answer: the trail stays valid", str(_trail_problems(trail)))


# ---------------------------------------------------------------------------
# 2 & 3. A new attempt with identical wording needs a fresh answer, and the earlier approval
#        cannot supply it.
# ---------------------------------------------------------------------------


def case_a_new_attempt_with_identical_wording_requires_a_fresh_answer() -> None:
    """The release-approval sequence this is really about, run as five separate processes.

    A release is approved. It is then reworked — a different commit, the same sentence put to
    the human. The second approval must be a decision of its own, and must be *unanswered*
    until someone answers it. Both halves matter: the first is bookkeeping, the second is the
    guarantee ADR-0005 says this system makes unconditionally."""
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        run(trail, _ENTER_RELEASE)

        first_key = "approve-release:commit-aaa:attempt-1"
        second_key = "approve-release:commit-bbb:attempt-1"

        first_id = _open_run(trail, first_key)
        _answer_run(trail, first_id, "approve")
        first_answer = _resume_run(trail, first_key)
        record(
            "option_id='approve'" in first_answer,
            "fresh-answer: the first attempt is approved",
            f"got {first_answer!r}",
        )

        # Rework. Same words, new attempt.
        second_id = _open_run(trail, second_key)
        record(
            second_id != first_id,
            "fresh-answer: a new request_key opens a decision of its own, though the wording "
            "is word-for-word the first attempt's",
            f"both were {first_id!r}",
        )

        second_answer = _resume_run(trail, second_key)
        record(
            second_answer == "None",
            "stale-approval: the new attempt is unanswered — an approval given for the "
            "previous commit must not satisfy it",
            f"got {second_answer!r}",
        )
        record(
            len(_events(trail, "human.decision_answered")) == 1,
            "stale-approval: nothing is recorded as answered for an attempt nobody answered",
            str(len(_events(trail, "human.decision_answered"))),
        )

        # The human looks at the reworked release and says no.
        _answer_run(trail, second_id, "reject")
        settled = _resume_run(trail, second_key)
        record(
            "option_id='reject'" in settled,
            "fresh-answer: the second attempt resolves to its own answer, which differs from "
            "the first's",
            f"got {settled!r}",
        )

        answered = _events(trail, "human.decision_answered")
        record(
            [e["decision"]["id"] for e in answered] == [first_id, second_id],
            "fresh-answer: one answer per attempt, each against its own decision",
            str([e["decision"]["id"] for e in answered]),
        )
        record(
            [e["decision"]["request_key"] for e in answered] == [first_key, second_key],
            "fresh-answer: each answer names the attempt it answers",
            str([e["decision"].get("request_key") for e in answered]),
        )
        record(
            not _trail_problems(trail),
            "fresh-answer: two attempts with identical wording leave a valid trail",
            str(_trail_problems(trail)),
        )


def case_the_same_attempt_reworded_is_still_the_same_attempt() -> None:
    """The converse, and the reason the key cannot be derived from the question even as a
    fallback: an attempt whose prompt is regenerated between runs — a re-rendered evidence
    pack, a reworded option label — is still one attempt and must not ask twice."""
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        run(trail, _ENTER_RELEASE)
        key = "approve-release:commit-aaa:attempt-1"

        first_id = _open_run(trail, key)
        try:
            retried = _open_run(trail, key, prompt="Approve the release? (pack regenerated)")
            record(
                False,
                "reworded-retry: reopening one attempt with a different question must be "
                "refused — the key cannot tell the two apart, so the port checks the question",
                f"it returned {retried!r}",
            )
        except AssertionError as exc:
            record(
                "request_key" in str(exc) and "different decision" in str(exc),
                "reworded-retry: reopening one attempt with a different question raises, "
                "naming the key",
                str(exc)[-300:],
            )

        record(
            len(_events(trail, "human.decision_requested")) == 1,
            "reworded-retry: the refused reopen records nothing",
        )
        record(first_id, "reworded-retry: the original attempt is untouched")


# ---------------------------------------------------------------------------
# PRO-19 finding 1: retry identity is the whole context, not just the words. `prompt` and
# `option_ids` were already checked; `work_item` and `stage` are written to the same handle
# and were not. PRO-19's reproduction is exactly this: `approve-release:attempt-1` reused
# across two different release commits because a caller forgot to parameterize the key, with
# identical wording both times — which the pre-fix check waved straight through.
# ---------------------------------------------------------------------------


def case_retry_with_mismatched_work_item_is_refused() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        run(trail, _ENTER_RELEASE)
        key = "approve-release:attempt-1"  # the caller's mistake: not parameterized by commit

        first_id = _open_run(trail, key, work_item="release-work-item-COMMIT-AAA")
        try:
            second = _open_run(trail, key, work_item="release-work-item-COMMIT-BBB")
            record(
                False,
                "work-item-mismatch: reopening one key under a different work_item must be "
                "refused, even though the words are identical",
                f"it returned {second!r}",
            )
        except AssertionError as exc:
            record(
                "request_key" in str(exc) and "different decision" in str(exc),
                "work-item-mismatch: refusal names the key",
                str(exc)[-400:],
            )
        record(
            len(_events(trail, "human.decision_requested")) == 1,
            "work-item-mismatch: the refused reopen records nothing",
        )
        record(first_id, "work-item-mismatch: the original attempt is untouched")


def case_retry_with_mismatched_stage_is_refused() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        run(trail, _ENTER_RELEASE)
        key = "approve-release:attempt-1"

        first_id = _open_run(trail, key, stage="release")
        try:
            second = _open_run(trail, key, stage="verification")
            record(
                False,
                "stage-mismatch: reopening one key under a different stage must be refused",
                f"it returned {second!r}",
            )
        except AssertionError as exc:
            record(
                "request_key" in str(exc) and "different decision" in str(exc),
                "stage-mismatch: refusal names the key",
                str(exc)[-400:],
            )
        record(
            len(_events(trail, "human.decision_requested")) == 1,
            "stage-mismatch: the refused reopen records nothing",
        )
        record(first_id, "stage-mismatch: the original attempt is untouched")


def case_retry_omitting_a_previously_recorded_stage_is_refused() -> None:
    """The explicit decision PRO-19 asked be written down rather than inferred: a retry that
    omits `stage` when the recorded attempt had one is a mismatch under exact comparison, not
    an accepted 'unspecified, so skip the check'. A caller that cannot repeat its own context
    has not demonstrated it is the same attempt."""
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        run(trail, _ENTER_RELEASE)
        key = "approve-release:attempt-1"

        first_id = _open_run(trail, key, stage="release")
        try:
            second = _open_run(trail, key, stage=None)
            record(
                False,
                "omitted-stage: retrying with no stage when the recorded attempt had one must "
                "be refused, not silently accepted as a match",
                f"it returned {second!r}",
            )
        except AssertionError as exc:
            record(
                "request_key" in str(exc) and "different decision" in str(exc),
                "omitted-stage: refusal names the key",
                str(exc)[-400:],
            )
        record(
            len(_events(trail, "human.decision_requested")) == 1,
            "omitted-stage: the refused reopen records nothing",
        )
        record(first_id, "omitted-stage: the original attempt is untouched")


def case_retry_with_matching_work_item_and_stage_converges() -> None:
    """The accept case alongside the three refusals above: repeating the same context, not just
    the same words, still converges on one handle and one request event."""
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        run(trail, _ENTER_RELEASE)
        key = "approve-release:commit-aaa:attempt-1"

        ids = [
            _open_run(trail, key, work_item="release-work-item-COMMIT-AAA", stage="release")
            for _ in range(3)
        ]
        record(
            len(set(ids)) == 1 and all(ids),
            "matching-context: three opens repeating the same work_item and stage still "
            "converge on one handle",
            f"got {sorted(set(ids))}",
        )
        record(
            len(_events(trail, "human.decision_requested")) == 1,
            "matching-context: and record exactly one request",
        )
        record(not _trail_problems(trail), "matching-context: the trail stays valid", str(_trail_problems(trail)))


def case_concurrent_opens_of_one_key_with_mismatched_context_are_refused() -> None:
    """The concurrent shape of finding 1: two runs racing one key whose collision is in
    `work_item` or `stage`, with the prompt and options held identical throughout — the
    collision the pre-fix check could not see at all, sequential or concurrent, because it
    never looked at either field.

    Same device as `case_concurrent_opens_of_one_key_asking_different_things_are_refused`:
    `slow_lookup` widens the check-then-append window so both callers are guaranteed to reach
    `_do_open_human_decision` before either appends, and `platform_opens == 2` is asserted so a
    timing change can't silently turn this into a second test of the fast path."""
    from adapters.fake.adapter import FakeAdapter
    from delivery.orchestration.port import DecisionOption

    prompt = "Approve the release?"
    options = [DecisionOption(id="approve", label="Approve"), DecisionOption(id="reject", label="Reject")]
    key = "approve-release:attempt-1"

    arrangements: list[tuple[str, list[tuple[str | None, str | None]]]] = [
        (
            "work_item",
            [("release-work-item-COMMIT-AAA", "release"), ("release-work-item-COMMIT-BBB", "release")],
        ),
        ("stage", [(None, "release"), (None, "verification")]),
    ]

    for label, contexts in arrangements:
        with tempfile.TemporaryDirectory() as tmp:
            trail = Path(tmp) / "trail.jsonl"
            setup = FakeAdapter(trail_path=trail)
            # Enter every stage either racing caller names, not just the first: which caller
            # wins the append race is genuine thread-scheduling nondeterminism (that is the
            # point of the race), so whichever context ends up recorded must still be one the
            # trail has a prior stage.entered for — otherwise this case would flake on a
            # schema complaint that has nothing to do with the collision under test.
            for stage in {s for _, s in contexts if s is not None}:
                setup.record_evidence({"type": "stage.entered", "stage": stage})

            handles, errors, platform_opens = _race_two_opens(
                trail, key, [(prompt, options), (prompt, options)], contexts=contexts
            )

            record(
                platform_opens == 2,
                f"race/{label}: both runs opened on the platform, so the loser took the "
                "reconciliation path and not the retry fast path",
                f"{platform_opens} platform open(s)",
            )
            requested = _events(trail, "human.decision_requested")
            record(
                len(requested) == 1,
                f"race/{label}: one attempt, one human.decision_requested",
                f"got {len(requested)}: {[e['decision']['id'] for e in requested]}",
            )

            survivors = [h for h in handles if h is not None]
            refused = [e for e in errors if e is not None]
            record(
                len(survivors) == 1 and len(refused) == 1,
                f"race/{label}: exactly one caller gets the decision and the other is refused",
                f"handles={handles!r} errors={errors!r}",
            )
            if refused:
                message = str(refused[0])
                record(
                    isinstance(refused[0], ValueError) and key in message and "different decision" in message,
                    f"race/{label}: the refusal names the key, not a bare race error and not silence",
                    f"{type(refused[0]).__name__}: {message[-300:]}",
                )
            if survivors and requested:
                record(
                    requested[0]["decision"]["id"] == survivors[0].id,
                    f"race/{label}: the single request event belongs to the caller that was not "
                    "refused",
                    f"recorded {requested[0]['decision']['id']!r}, survivor {survivors[0].id!r}",
                )

            record(not _trail_problems(trail), f"race/{label}: the trail stays valid", str(_trail_problems(trail)))


# ---------------------------------------------------------------------------
# 4. Both paths leave a valid evidence trail — asserted above per case, and once more here
#    against the two sequences side by side, because "valid" is the property a reviewer of
#    this programme's evidence actually depends on.
# ---------------------------------------------------------------------------


def case_both_paths_validate_as_evidence() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        retry_trail = Path(tmp) / "retry.jsonl"
        run(retry_trail, _ENTER_RELEASE)
        key = "approve-release:commit-aaa:attempt-1"
        decision_id = _open_run(retry_trail, key)
        _open_run(retry_trail, key)
        _answer_run(retry_trail, decision_id, "approve")
        _resume_run(retry_trail, key)
        _resume_run(retry_trail, key)  # a later heartbeat polls again; nothing new is recorded

        new_trail = Path(tmp) / "new-attempt.jsonl"
        run(new_trail, _ENTER_RELEASE)
        a_id = _open_run(new_trail, "approve-release:commit-aaa:attempt-1")
        _answer_run(new_trail, a_id, "reject")
        _resume_run(new_trail, "approve-release:commit-aaa:attempt-1")
        b_id = _open_run(new_trail, "approve-release:commit-bbb:attempt-1")
        _answer_run(new_trail, b_id, "approve")
        _resume_run(new_trail, "approve-release:commit-bbb:attempt-1")

        for trail, name, expected_pairs in (
            (retry_trail, "the retried attempt", 1),
            (new_trail, "the reworked-and-reapproved release", 2),
        ):
            problems = _trail_problems(trail)
            record(not problems, f"evidence: {name} leaves a trail that validates", str(problems))
            requested = _events(trail, "human.decision_requested")
            answered = _events(trail, "human.decision_answered")
            record(
                len(requested) == expected_pairs and len(answered) == expected_pairs,
                f"evidence: {name} records one request and one answer per attempt",
                f"got {len(requested)} requested, {len(answered)} answered",
            )
            record(
                all(e["decision"].get("request_key") for e in requested + answered),
                f"evidence: every decision event in {name} carries its attempt's key",
            )
            record(
                {e["decision"]["id"] for e in requested} == {e["decision"]["id"] for e in answered},
                f"evidence: in {name} every request is correlated with its answer",
            )


# ---------------------------------------------------------------------------
# The concurrent shape, which PRO-13 found for the *answered* event and which the request
# event has in equal measure: two runs opening the same attempt at the same time.
# ---------------------------------------------------------------------------


def case_concurrent_opens_of_one_attempt_record_one_request() -> None:
    """Two runs opening one attempt concurrently must leave one request event.

    The trail check and the append have to be a single step, or both runs pass the check
    before either writes, and the append-only trail (ADR-0003) carries two request events for
    one attempt that it can never un-record. Identical in shape to PRO-13 finding 2, which
    was the same race on `human.decision_answered`.

    The sleep is deliberate and not a flake: it widens the real check-then-append window
    every run instead of waiting for unlucky scheduling, so removing the lock turns this back
    into a reproduction rather than an occasional one."""
    import threading
    import time

    from adapters.fake.adapter import FakeAdapter
    from delivery.orchestration import port as port_mod
    from delivery.orchestration.port import DecisionOption

    original = port_mod.recorded_request

    def slow_lookup(trail_path: Path, request_key: str):
        result = original(trail_path, request_key)
        time.sleep(0.3)
        return result

    with tempfile.TemporaryDirectory() as tmp_str:
        trail = Path(tmp_str) / "trail.jsonl"
        FakeAdapter(trail_path=trail).record_evidence({"type": "stage.entered", "stage": "release"})

        port_mod.recorded_request = slow_lookup
        try:
            results: list[Any] = [None, None]

            def open_it(idx: int) -> None:
                adapter = FakeAdapter(trail_path=trail, decide=lambda p, o: None)
                results[idx] = adapter.open_human_decision(
                    request_key="approve-release:commit-aaa:attempt-1",
                    prompt="Approve the release?",
                    options=[DecisionOption(id="approve", label="Approve"), DecisionOption(id="reject", label="Reject")],
                    stage="release",
                )

            threads = [threading.Thread(target=open_it, args=(i,)) for i in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        finally:
            port_mod.recorded_request = original

        requested = _events(trail, "human.decision_requested")
        record(
            len(requested) == 1,
            "concurrency: two runs opening one attempt at once record human.decision_requested "
            "exactly once",
            f"got {len(requested)}: {[e['decision']['id'] for e in requested]}",
        )
        record(
            all(r is not None for r in results) and results[0] == results[1],
            "concurrency: both runs are handed the same handle — the one the trail recorded, "
            "not whichever decision each happened to open",
            f"got {results!r}",
        )
        if requested and results[0] is not None:
            record(
                requested[0]["decision"]["id"] == results[0].id,
                "concurrency: the handle both runs hold is the one with a request event behind it",
                f"recorded {requested[0]['decision']['id']!r}, returned {results[0].id!r}",
            )
        record(not _trail_problems(trail), "concurrency: the trail stays valid", str(_trail_problems(trail)))


def _race_two_opens(
    trail: Path,
    key: str,
    asks: list[tuple[str, list[Any]]],
    contexts: list[tuple[str | None, str | None]] | None = None,
) -> tuple[list[Any], list[BaseException | None], int]:
    """Open one request key from two threads at once. Returns (handles, errors, platform opens).

    `slow_lookup` is the same device `case_concurrent_opens_of_one_attempt_record_one_request`
    uses, and widens the same window: both callers finish the pre-append trail check before
    either appends, so one of them is guaranteed to lose the append race and take the
    reconciliation path. The platform-open count is returned so the caller can *assert* that
    guarantee held rather than assume it — if both calls ever resolved on the retry fast path
    instead, the count would be 1 and the case would be quietly testing nothing.

    `contexts` is `(work_item, stage)` per caller, defaulting to `(None, "release")` for every
    caller — what every prior caller of this helper implicitly asked for. PRO-19 finding 1's
    concurrent case uses it to put the collision in `work_item` or `stage` instead of in the
    words, which the original two-tuple shape (prompt, options) had no room to express.
    """
    import threading
    import time

    from adapters.fake.adapter import FakeAdapter
    from delivery.orchestration import port as port_mod

    if contexts is None:
        contexts = [(None, "release")] * len(asks)

    opens: list[str] = []
    counter_lock = threading.Lock()

    class CountingFake(FakeAdapter):
        def _do_open_human_decision(self, **kwargs: Any) -> str:
            with counter_lock:
                opens.append(kwargs["request_key"])
            return super()._do_open_human_decision(**kwargs)

    original = port_mod.recorded_request

    def slow_lookup(trail_path: Path, request_key: str):
        result = original(trail_path, request_key)
        time.sleep(0.3)
        return result

    handles: list[Any] = [None] * len(asks)
    errors: list[BaseException | None] = [None] * len(asks)

    def open_it(idx: int) -> None:
        prompt, options = asks[idx]
        work_item, stage = contexts[idx]
        adapter = CountingFake(trail_path=trail, decide=lambda p, o: None)
        try:
            handles[idx] = adapter.open_human_decision(
                request_key=key, prompt=prompt, options=options, work_item=work_item, stage=stage
            )
        except Exception as exc:  # noqa: BLE001 — the refusal is the thing under test
            errors[idx] = exc

    port_mod.recorded_request = slow_lookup
    try:
        threads = [threading.Thread(target=open_it, args=(i,)) for i in range(len(asks))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        port_mod.recorded_request = original

    return handles, errors, len(opens)


def case_concurrent_opens_of_one_key_asking_different_things_are_refused() -> None:
    """One key, two questions, asked at the same instant: the conflict must still be raised.

    Reusing a key for a *different* decision is the one caller mistake the key cannot catch by
    itself, and the port refuses it — but it only refused the sequential order of the two. The
    retry fast path checked the question before returning the recorded handle; the
    reconciliation after a lost append race returned the winner's handle unchecked. So whether
    a caller's key collision was caught depended on scheduling: a day apart it raised, a
    microsecond apart the loser silently received a handle to a question it had not asked, and
    would have gone on to record the human's answer to *that* question as the answer to its
    own. Concurrent reuse is the same mistake as sequential reuse and now raises the same
    conflict.

    Run three ways, because the property has two halves and the rejecting half has two shapes:
    concurrent callers asking the same thing must converge on one decision, and callers asking
    different things must be refused whether they differ in the prompt or in the options.
    """
    from adapters.fake.adapter import FakeAdapter
    from delivery.orchestration.port import DecisionOption

    prompt = "Approve the release?"
    approve_reject = [DecisionOption(id="approve", label="Approve"), DecisionOption(id="reject", label="Reject")]
    approve_hold = [DecisionOption(id="approve", label="Approve"), DecisionOption(id="hold", label="Hold")]
    key = "approve-release:commit-aaa:attempt-1"

    arrangements: list[tuple[str, tuple[str, list[Any]], bool]] = [
        ("same question", (prompt, approve_reject), True),
        ("reworded prompt", ("Approve the release? (pack regenerated)", approve_reject), False),
        ("different options", (prompt, approve_hold), False),
    ]

    for label, second_ask, should_converge in arrangements:
        with tempfile.TemporaryDirectory() as tmp:
            trail = Path(tmp) / "trail.jsonl"
            FakeAdapter(trail_path=trail).record_evidence({"type": "stage.entered", "stage": "release"})

            handles, errors, platform_opens = _race_two_opens(
                trail, key, [(prompt, approve_reject), second_ask]
            )

            record(
                platform_opens == 2,
                f"race/{label}: both runs opened on the platform, so the loser really did take "
                "the reconciliation path and not the retry fast path",
                f"{platform_opens} platform open(s)",
            )
            requested = _events(trail, "human.decision_requested")
            record(
                len(requested) == 1,
                f"race/{label}: one attempt, one human.decision_requested",
                f"got {len(requested)}: {[e['decision']['id'] for e in requested]}",
            )

            if should_converge:
                record(
                    not any(errors) and handles[0] is not None and handles[0] == handles[1],
                    f"race/{label}: concurrent callers asking the same thing converge on the "
                    "one recorded handle",
                    f"handles={handles!r} errors={errors!r}",
                )
            else:
                survivors = [h for h in handles if h is not None]
                refused = [e for e in errors if e is not None]
                record(
                    len(survivors) == 1 and len(refused) == 1,
                    f"race/{label}: exactly one caller gets the decision and the other is refused",
                    f"handles={handles!r} errors={errors!r}",
                )
                if refused:
                    message = str(refused[0])
                    record(
                        isinstance(refused[0], ValueError)
                        and key in message
                        and "different decision" in message,
                        f"race/{label}: the refusal is the conflict sequential reuse raises, "
                        "naming the key — not a bare race error and not silence",
                        f"{type(refused[0]).__name__}: {message[-300:]}",
                    )
                if survivors and requested:
                    recorded = requested[0]["decision"]
                    record(
                        recorded["id"] == survivors[0].id,
                        f"race/{label}: the single request event belongs to the caller that was "
                        "not refused",
                        f"recorded {recorded['id']!r}, survivor {survivors[0].id!r}",
                    )
                    record(
                        recorded["prompt"] == survivors[0].prompt
                        and tuple(recorded["options"]) == survivors[0].option_ids,
                        f"race/{label}: and records the question that caller actually asked",
                        str(recorded),
                    )

            record(
                not _trail_problems(trail),
                f"race/{label}: the trail stays valid",
                str(_trail_problems(trail)),
            )


CASES = [
    case_retry_across_runs_is_one_handle_and_one_request,
    case_concurrent_opens_of_one_attempt_record_one_request,
    case_concurrent_opens_of_one_key_asking_different_things_are_refused,
    case_retry_after_the_answer_still_resolves_to_the_same_decision,
    case_a_new_attempt_with_identical_wording_requires_a_fresh_answer,
    case_the_same_attempt_reworded_is_still_the_same_attempt,
    case_retry_with_mismatched_work_item_is_refused,
    case_retry_with_mismatched_stage_is_refused,
    case_retry_omitting_a_previously_recorded_stage_is_refused,
    case_retry_with_matching_work_item_and_stage_converges,
    case_concurrent_opens_of_one_key_with_mismatched_context_are_refused,
    case_both_paths_validate_as_evidence,
]


def main() -> int:
    for case in CASES:
        try:
            case()
        except Exception as exc:  # noqa: BLE001
            # A case that cannot complete is a failure with a name, not a traceback. These
            # cases drive real subprocesses, and the shapes that break them — a handle that
            # can no longer be recovered from the trail, a run that exits non-zero — would
            # otherwise surface as an uncaught error from somewhere deep in a helper.
            record(False, f"{case.__name__} did not complete", f"{type(exc).__name__}: {exc}")

    if failures:
        print(f"test_decision_request_key: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        print(
            "\nA failure here means a decision attempt has lost its identity: either a retry "
            "is opening duplicates, or a new approval is being satisfied by an older one "
            "(ADR-0002, PRO-18)."
        )
        return 1

    print(f"test_decision_request_key: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
