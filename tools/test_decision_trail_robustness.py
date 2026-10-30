#!/usr/bin/env python3
"""PRO-19 findings 2 and 3: two ways the decision hot path can go quietly wrong that have
nothing to do with content-hashed identity (PRO-18) or retry context (PRO-19 finding 1,
tools/test_decision_request_key.py).

Finding 2 — a corrupt line must stop the scan, not be skipped. `pending_decisions`,
`recorded_request`, and `_decision_already_answered` (reached through `resume_human_decision`
and `open_human_decision`) are the whole decision hot path, and all three used to call
`json.loads` unguarded. A single malformed line anywhere in the trail — a process killed
mid-flush, a short write, a bad manual edit — raised an unhandled `JSONDecodeError` out of
every future call against that trail. The fix is `CorruptEvidenceTrail`, raised on the first
unreadable line rather than skipped: skipping is what `tools/validate.py`'s `evidence_problems`
does, correctly, because it is an audit that is allowed to report a problem and continue past
it. This code decides whether a human has been asked and whether they answered, and skipping a
damaged line here would make an answered decision look pending (asks again) or a retry look
new (opens a duplicate) — the exact silent-wrong-answer failure this whole area of the port
exists to prevent, leaving a trail that still validates clean.

Finding 3 — a crash between the platform call and the trail append has no defined recovery
unless the adapter says it does. `_do_open_human_decision` can succeed and then the process can
die before `append_if_absent` records it; a retry finds nothing in the trail and calls the
adapter again. Whether that is safe is a fact about the *platform*, not something the port's own
trail check can supply — it only guards against a duplicate request *event*, not a duplicate
platform decision. `OrchestrationPort.idempotent_request_key` (backed by `_idempotent_request_key`,
the same shape as `supports_blocking`/`_supports_blocking`) makes the adapter say which world it
is in, instead of letting a false docstring claim say it for every adapter.

Run: python tools/test_decision_trail_robustness.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from adapters.paperclip.adapter import PaperclipAdapter  # noqa: E402
from delivery.orchestration.port import (  # noqa: E402
    CorruptEvidenceTrail,
    DecisionHandle,
    DecisionOption,
    pending_decisions,
    recorded_request,
)

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


def _append_raw(trail: Path, line: str) -> None:
    """Append one physical line that is not valid JSON, as a crash or bad edit would leave."""
    with trail.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def _events(trail: Path, event_type: str | None = None) -> list[dict]:
    """Test-side accounting only — tolerant of the corrupt line these cases deliberately plant,
    unlike anything in `delivery/orchestration/port.py` under test here."""
    import json

    if not trail.exists():
        return []
    events = []
    for line in trail.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return [e for e in events if event_type is None or e.get("type") == event_type]


def _assert_actionable(exc: BaseException, trail: Path, label: str) -> None:
    """Common shape every corrupt-trail error must have: names the trail, names the line, and
    does not read like one of the two answers that would make the port lie about state."""
    message = str(exc)
    record(
        isinstance(exc, CorruptEvidenceTrail),
        f"{label}: raises CorruptEvidenceTrail, not a bare JSONDecodeError",
        f"raised {type(exc).__name__}: {exc}",
    )
    record(str(trail) in message, f"{label}: the error names the trail path", message)
    record("line 2" in message, f"{label}: the error names the line number", message)
    record(
        "not found" not in message.lower() and "not yet answered" not in message.lower(),
        f"{label}: the error does not read like 'attempt not found' or 'not yet answered' — "
        "unreadable history must never be reported as either",
        message,
    )


# ---------------------------------------------------------------------------
# Finding 2: each of the three scan functions, reached the way a real call reaches them.
# ---------------------------------------------------------------------------


def case_pending_decisions_raises_on_a_corrupt_line() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        adapter = FakeAdapter(trail_path=trail, decide=lambda p, o: None)
        adapter.open_human_decision(
            request_key="attempt-1",
            prompt="Proceed?",
            options=[DecisionOption(id="yes", label="Yes")],
            stage="release",
        )
        _append_raw(trail, '{"type": "human.decision_requested", "decision": {truncated')

        try:
            pending_decisions(trail)
            record(False, "pending_decisions: a corrupt line must raise", "it returned normally")
        except Exception as exc:  # noqa: BLE001 — the raise shape itself is under test
            _assert_actionable(exc, trail, "pending_decisions")


def case_recorded_request_raises_on_a_corrupt_line_during_a_full_scan() -> None:
    """The reproduction named in the finding: a request key not present anywhere in the trail
    forces `recorded_request` to scan every line before returning `None` — which is exactly the
    scan a corrupt line anywhere in the trail must interrupt rather than let finish as 'no'."""
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        adapter = FakeAdapter(trail_path=trail, decide=lambda p, o: None)
        adapter.open_human_decision(
            request_key="attempt-1",
            prompt="Proceed?",
            options=[DecisionOption(id="yes", label="Yes")],
            stage="release",
        )
        _append_raw(trail, '{"type": "human.decision_requested", "decision": {truncated')

        try:
            result = recorded_request(trail, "some-key-not-in-trail")
            record(
                False,
                "recorded_request: a corrupt line must raise, not resolve to 'never opened'",
                f"it returned {result!r}",
            )
        except Exception as exc:  # noqa: BLE001
            _assert_actionable(exc, trail, "recorded_request")


def case_resume_human_decision_raises_on_a_corrupt_line_during_the_answered_check() -> None:
    """`_decision_already_answered`, reached the way `resume_human_decision` actually reaches
    it: the decision is already answered on the (fake) platform, but the trail does not yet
    carry the `human.decision_answered` event, so the scan has to read every line looking for
    one — and a corrupt line before it finds nothing must stop the resume, not let it conclude
    'not yet answered' and record a second answer, or 'not found' and lose the first one."""
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        # Default `decide` answers immediately on the (fake) platform; the trail only gets the
        # request event until something calls resume_human_decision.
        adapter = FakeAdapter(trail_path=trail)
        handle = adapter.open_human_decision(
            request_key="attempt-1",
            prompt="Proceed?",
            options=[DecisionOption(id="yes", label="Yes")],
            stage="release",
        )
        _append_raw(trail, '{"type": "human.decision_answered", "decision": {truncated')

        try:
            adapter.resume_human_decision(handle)
            record(False, "resume_human_decision: a corrupt line must raise", "it returned normally")
        except Exception as exc:  # noqa: BLE001
            _assert_actionable(exc, trail, "resume_human_decision")

        record(
            _events(trail, "human.decision_answered") == [],
            "resume_human_decision: the raise stops the answer from being recorded — approval "
            "does not silently proceed past unreadable history",
        )


def case_open_human_decision_raises_rather_than_risking_a_duplicate() -> None:
    """The fast path's own trail check (`recorded_request`) is reached from `open_human_decision`
    too — a corrupt line elsewhere in the trail must stop a *new* open from proceeding, since
    proceeding could mean minting a second decision for an attempt that, for all this call can
    tell, already exists past the point it could not read."""
    with tempfile.TemporaryDirectory() as tmp:
        trail = Path(tmp) / "trail.jsonl"
        adapter = FakeAdapter(trail_path=trail, decide=lambda p, o: None)
        adapter.open_human_decision(
            request_key="attempt-1",
            prompt="Proceed?",
            options=[DecisionOption(id="yes", label="Yes")],
            stage="release",
        )
        _append_raw(trail, '{"type": "human.decision_requested", "decision": {truncated')

        try:
            adapter.open_human_decision(
                request_key="attempt-2",
                prompt="Proceed again?",
                options=[DecisionOption(id="yes", label="Yes")],
                stage="release",
            )
            record(False, "open_human_decision: a corrupt line must raise", "it returned normally")
        except Exception as exc:  # noqa: BLE001
            _assert_actionable(exc, trail, "open_human_decision")

        record(
            len(_events(trail, "human.decision_requested")) == 1,
            "open_human_decision: the raise opens no duplicate decision",
        )


# ---------------------------------------------------------------------------
# Finding 3: the declared capability, and the crash window it does or does not close.
# ---------------------------------------------------------------------------


def case_fake_declares_not_idempotent_on_request_key() -> None:
    adapter = FakeAdapter(trail_path=Path(tempfile.mkdtemp()) / "trail.jsonl")
    record(
        adapter.idempotent_request_key is False,
        "fake: declares idempotent_request_key = False — it stands in for a platform with no "
        "dedup mechanism at all",
    )


def case_paperclip_declares_idempotent_on_request_key() -> None:
    class _StubTransport:
        def create_decision(self, **kwargs: object) -> str:  # pragma: no cover — not called
            raise AssertionError("not reached")

    adapter = PaperclipAdapter(
        transport=_StubTransport(),
        issue_id="issue-root",
        trail_path=Path(tempfile.mkdtemp()) / "trail.jsonl",
        project="p",
        run="r",
        core_version="0.0.0-test",
    )
    record(
        adapter.idempotent_request_key is True,
        "paperclip: declares idempotent_request_key = True — the transport's idempotencyKey "
        "is derived deterministically from request_key and the issue id",
    )


def case_idempotent_request_key_cannot_be_bypassed_by_assignment() -> None:
    """Same guard, same reason, as `supports_blocking` (PRO-13 finding 3): a plain mutable
    attribute would let any caller flip the declared capability on an already-built instance,
    which defeats the entire point of declaring it honestly per adapter."""
    adapter = FakeAdapter(trail_path=Path(tempfile.mkdtemp()) / "trail.jsonl")
    try:
        adapter.idempotent_request_key = True  # type: ignore[misc]
        record(
            False,
            "idempotent_request_key: assigning to the property must raise AttributeError",
            "it succeeded",
        )
    except AttributeError:
        record(True, "idempotent_request_key: assigning to the property raises AttributeError")
    except Exception as exc:  # noqa: BLE001
        record(
            False,
            "idempotent_request_key: assigning to the property must raise AttributeError, not "
            "something else",
            f"raised {type(exc).__name__}: {exc}",
        )


def case_crash_window_is_recoverable_only_when_the_adapter_is_idempotent() -> None:
    """The crash itself, simulated directly: call the adapter's platform method twice with one
    `request_key`, with nothing in between — no trail write, no `append_if_absent` — because
    that is exactly what "the process died right after the platform call succeeded, and a
    retry found nothing in the trail" looks like from the adapter's side. Run against both
    declared capabilities, because the finding is that the *same* crash has a different
    outcome depending on what the adapter actually promises, not a single universal behaviour.
    """

    class PersistentControlPlane:
        """Dedupes on (issue_id, request_key) across calls — the real control plane's shape,
        and what makes `PaperclipAdapter.idempotent_request_key = True` true rather than
        aspirational."""

        def __init__(self) -> None:
            self.by_key: dict[tuple[str, str], str] = {}
            self.created = 0

        def create_decision(self, *, issue_id: str, prompt: str, options: list, request_key: str) -> str:
            key = (issue_id, request_key)
            if key in self.by_key:
                return self.by_key[key]
            self.created += 1
            decision_id = f"interaction-{self.created}"
            self.by_key[key] = decision_id
            return decision_id

    options = [DecisionOption(id="approve", label="Approve")]

    # -- Idempotent: the retry's platform call resolves to the SAME decision. ----------------
    transport = PersistentControlPlane()
    paperclip = PaperclipAdapter(
        transport=transport,
        issue_id="issue-root",
        trail_path=Path(tempfile.mkdtemp()) / "trail.jsonl",
        project="p",
        run="r",
        core_version="0.0.0-test",
    )
    first = paperclip._do_open_human_decision(  # noqa: SLF001 — simulating the pre-append crash itself
        request_key="attempt-1", prompt="Approve?", options=options, work_item=None
    )
    # <-- the process "crashes" here: nothing was appended to the trail for `first`.
    second = paperclip._do_open_human_decision(  # noqa: SLF001
        request_key="attempt-1", prompt="Approve?", options=options, work_item=None
    )
    record(
        first == second,
        "paperclip (idempotent): a retry after the crash window resolves to the same platform "
        "decision, not an orphan",
        f"{first!r} != {second!r}",
    )
    record(transport.created == 1, "paperclip (idempotent): the control plane created exactly one decision")

    # -- Not idempotent: the retry's platform call mints a SECOND, orphaned decision. --------
    fake = FakeAdapter(trail_path=Path(tempfile.mkdtemp()) / "trail.jsonl", decide=lambda p, o: None)
    first = fake._do_open_human_decision(  # noqa: SLF001
        request_key="attempt-1", prompt="Approve?", options=options, work_item=None
    )
    # <-- the process "crashes" here, exactly as above.
    second = fake._do_open_human_decision(  # noqa: SLF001
        request_key="attempt-1", prompt="Approve?", options=options, work_item=None
    )
    record(
        first != second,
        "fake (not idempotent): a retry after the crash window mints a second, unrelated "
        "decision — this is the gap `idempotent_request_key = False` honestly admits to, and "
        "the one the port's trail check alone cannot close",
        f"both were {first!r}",
    )

    # And the concrete cost of that gap: an answer already given to the orphan is unrecoverable
    # from the retry's own handle, even though the trail that results validates clean.
    fake.answer(first, "approve", responder="sponsor")
    handle = DecisionHandle(id=second, prompt="Approve?", option_ids=("approve",), request_key="attempt-1")
    resumed = fake.resume_human_decision(handle)
    record(
        resumed is None,
        "fake (not idempotent): the retry's own handle never sees the answer a human already "
        "gave the orphaned first decision — it is lost, not merely delayed",
        f"got {resumed!r}",
    )


CASES = [
    case_pending_decisions_raises_on_a_corrupt_line,
    case_recorded_request_raises_on_a_corrupt_line_during_a_full_scan,
    case_resume_human_decision_raises_on_a_corrupt_line_during_the_answered_check,
    case_open_human_decision_raises_rather_than_risking_a_duplicate,
    case_fake_declares_not_idempotent_on_request_key,
    case_paperclip_declares_idempotent_on_request_key,
    case_idempotent_request_key_cannot_be_bypassed_by_assignment,
    case_crash_window_is_recoverable_only_when_the_adapter_is_idempotent,
]


def main() -> int:
    for case in CASES:
        try:
            case()
        except Exception as exc:  # noqa: BLE001
            record(False, f"{case.__name__} did not complete", f"{type(exc).__name__}: {exc}")

    if failures:
        print(f"test_decision_trail_robustness: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        print(
            "\nA failure here means either a corrupt trail line is being reported as a clean "
            "'not found'/'not yet answered' state instead of stopping the call (finding 2), or "
            "an adapter's declared idempotency on request_key does not match what actually "
            "survives a crash between its platform call and the trail append (finding 3)."
        )
        return 1

    print(f"test_decision_trail_robustness: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
