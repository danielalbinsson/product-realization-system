#!/usr/bin/env python3
"""The orchestration port contract suite (ADR-0002): one set of cases, run unchanged against
every adapter.

If a case only passes against one adapter, the port is a description of that adapter, not a
port — the whole point of this file is to make that failure visible rather than assumed. Two
adapters exist at M1: `FakeAdapter` (in-memory) and `PaperclipAdapter` (exercised here against
a stub transport, per M1-3 scope — no network in tests).

Same discipline as tools/test_negative.py and tools/test_apply.py: reject cases and accept
cases are both mandatory, so the suite cannot pass by refusing everything a port might
legitimately be asked to do.

Run: python tools/test_orchestration_port.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Sequence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from adapters.paperclip.adapter import PaperclipAdapter  # noqa: E402
from delivery.orchestration.port import (  # noqa: E402
    BlockingNotSupported,
    DecisionHandle,
    DecisionOption,
    HumanDecision,
    OrchestrationPort,
    pending_decisions,
)
from validate import load_schema  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


# ---------------------------------------------------------------------------
# Stub transport: no network, scriptable resolution timing and answer content.
# ---------------------------------------------------------------------------


class StubTransport:
    def __init__(
        self,
        *,
        answer: dict[str, Any] | None = None,
        resolve_after_polls: int = 0,
    ) -> None:
        self._next_work_item = 1
        self._decisions: dict[str, list[dict[str, str]]] = {}
        self._decision_issue_ids: dict[str, str] = {}
        self._poll_counts: dict[str, int] = {}
        self._answer = answer
        self._resolve_after_polls = resolve_after_polls

    def create_work_item(self, *, title: str, parent_issue_id: str) -> str:
        work_item = f"stub-work-{self._next_work_item}"
        self._next_work_item += 1
        return work_item

    def create_decision(self, *, issue_id: str, prompt: str, options: Sequence[dict[str, str]]) -> str:
        decision_id = f"stub-decision-{len(self._decisions) + 1}"
        self._decisions[decision_id] = list(options)
        self._decision_issue_ids[decision_id] = issue_id
        self._poll_counts[decision_id] = 0
        return decision_id

    def poll_decision(self, *, decision_id: str, issue_id: str) -> dict[str, Any] | None:
        # The real transport can only list interactions scoped to the issue they were opened
        # against (adapters/paperclip/transport.py); a caller passing the wrong issue id is
        # exactly the bug that shape prevents, so the stub holds the same line.
        if self._decision_issue_ids[decision_id] != issue_id:
            raise AssertionError(
                f"poll_decision: decision {decision_id!r} was opened against issue "
                f"{self._decision_issue_ids[decision_id]!r}, not {issue_id!r}"
            )
        self._poll_counts[decision_id] += 1
        if self._poll_counts[decision_id] <= self._resolve_after_polls:
            return None
        if self._answer is not None:
            return self._answer
        first = self._decisions[decision_id][0]
        return {"option_id": first["id"], "responder": "stub-human", "reason": None}


# ---------------------------------------------------------------------------
# Adapter factories under test.
# ---------------------------------------------------------------------------


def make_fake(trail_path: Path) -> OrchestrationPort:
    return FakeAdapter(trail_path=trail_path, project="contract-case", run="run-1", core_version="0.0.0-test")


def make_paperclip(trail_path: Path, **transport_kwargs: Any) -> OrchestrationPort:
    transport = StubTransport(**transport_kwargs)
    return PaperclipAdapter(
        transport=transport,
        issue_id="issue-root",
        trail_path=trail_path,
        project="contract-case",
        run="run-1",
        core_version="0.0.0-test",
    )


ADAPTERS: dict[str, Callable[[Path], OrchestrationPort]] = {
    "fake": make_fake,
    "paperclip (stub transport)": make_paperclip,
}


# ---------------------------------------------------------------------------
# Contract cases. Each takes a fresh trail_path and an adapter factory, and is run against
# every adapter in ADAPTERS so a label always says which adapter failed.
# ---------------------------------------------------------------------------


def case_accept_create_work_item_returns_stable_distinct_ids(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    port = make(tmp / "trail.jsonl")
    first = port.create_work_item(title="first thing")
    second = port.create_work_item(title="second thing", parent=first)
    record(bool(first) and isinstance(first, str), f"{label}: create_work_item returns a non-empty string id")
    record(first != second, f"{label}: two calls to create_work_item return distinct ids", f"both were {first!r}")


def case_reject_create_work_item_empty_title(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    port = make(tmp / "trail.jsonl")
    try:
        port.create_work_item(title="")
        record(False, f"{label}: create_work_item('') must raise", "it returned normally")
    except ValueError:
        record(True, f"{label}: create_work_item('') must raise")
    except Exception as exc:  # noqa: BLE001 — a crash is a failure, not a rejection
        record(False, f"{label}: create_work_item('') must raise ValueError, not crash", f"raised {type(exc).__name__}: {exc}")


def _trail_events(trail_path: Path, event_type: str | None = None) -> list[dict[str, Any]]:
    if not trail_path.exists():
        return []
    events = [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [e for e in events if event_type is None or e.get("type") == event_type]


def case_accept_open_then_resume_returns_offered_option(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    """The amended contract (ADR-0002, M1-10): open returns a handle without blocking, and
    resume returns the answer."""
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    options = [DecisionOption(id="ship", label="Ship it"), DecisionOption(id="hold", label="Hold")]
    handle = port.open_human_decision(prompt="Ship the release?", options=options, stage="release")
    record(isinstance(handle, DecisionHandle), f"{label}: open_human_decision returns a DecisionHandle")
    record(bool(handle.id), f"{label}: the handle carries a non-empty decision id")
    record(handle.option_ids == ("ship", "hold"), f"{label}: the handle carries the offered option ids", str(handle.option_ids))

    decision = port.resume_human_decision(handle)
    record(isinstance(decision, HumanDecision), f"{label}: resume_human_decision returns a HumanDecision once answered")
    if decision is not None:
        record(
            decision.option_id in {"ship", "hold"},
            f"{label}: the returned option_id is one of the offered options",
            f"got {decision.option_id!r}",
        )


def case_accept_open_and_answer_are_each_recorded_once(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    """Both halves land in the trail, exactly once each, and both satisfy the schema.

    The "once" half is the point: `resume_human_decision` is designed to be called on every
    later run until the answer arrives, so recording the answered event per call would make
    the ledger's human-intervention count measure polling frequency. Same defect shape as
    the override count that counted apply runs (ADR-0001)."""
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    handle = port.open_human_decision(
        prompt="Approve?",
        options=[DecisionOption(id="yes", label="Yes"), DecisionOption(id="no", label="No")],
        stage="release",
    )
    requested = _trail_events(trail_path, "human.decision_requested")
    record(len(requested) == 1, f"{label}: open_human_decision records exactly one human.decision_requested", f"got {len(requested)}")

    port.resume_human_decision(handle)
    port.resume_human_decision(handle)
    port.resume_human_decision(handle)
    answered = _trail_events(trail_path, "human.decision_answered")
    record(
        len(answered) == 1,
        f"{label}: three resume calls after the answer record human.decision_answered exactly once",
        f"got {len(answered)}",
    )

    validator = load_schema("evidence/schema/event.schema.json")
    for event in requested + answered:
        errors = list(validator.iter_errors(event))
        record(not errors, f"{label}: {event.get('type')} satisfies evidence/schema/event.schema.json", str(errors))
    if answered:
        record(
            answered[0]["decision"].get("selected_option_id") in {"yes", "no"},
            f"{label}: the answered event names the option the human chose",
            str(answered[0].get("decision")),
        )
        record(
            answered[0]["decision"]["id"] == requested[0]["decision"]["id"],
            f"{label}: requested and answered share one decision id, so they correlate",
        )


def case_accept_handle_round_trips_through_the_trail(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    """The handle must survive the process that created it — that is the whole reason the
    split exists. `pending_decisions` reads the trail, not memory."""
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    handle = port.open_human_decision(prompt="Proceed?", options=[DecisionOption(id="go", label="Go")], stage="release")

    recovered = pending_decisions(trail_path)
    record(len(recovered) == 1, f"{label}: an opened, unanswered decision is pending in the trail", f"got {len(recovered)}")
    if recovered:
        record(recovered[0] == handle, f"{label}: the recovered handle equals the one open returned", f"{recovered[0]} != {handle}")
        # Resuming from the *recovered* handle, not the original: this is what a later run has.
        decision = port.resume_human_decision(recovered[0])
        record(decision is not None and decision.option_id == "go", f"{label}: a recovered handle resumes to the answer")

    record(pending_decisions(trail_path) == [], f"{label}: an answered decision is no longer pending", str(pending_decisions(trail_path)))


def case_reject_open_human_decision_no_options(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    port = make(tmp / "trail.jsonl")
    try:
        port.open_human_decision(prompt="Anything?", options=[])
        record(False, f"{label}: open_human_decision with no options must raise", "it returned normally")
    except ValueError:
        record(True, f"{label}: open_human_decision with no options must raise")
    except Exception as exc:  # noqa: BLE001 — a crash is a failure, not a rejection
        record(
            False,
            f"{label}: open_human_decision with no options must raise ValueError, not crash",
            f"raised {type(exc).__name__}: {exc}",
        )


def case_reject_open_human_decision_duplicate_option_ids(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    """Two options sharing an id makes the answer ambiguous, and the handle's option list is
    what a resuming run validates against."""
    port = make(tmp / "trail.jsonl")
    try:
        port.open_human_decision(
            prompt="Which?",
            options=[DecisionOption(id="same", label="First"), DecisionOption(id="same", label="Second")],
        )
        record(False, f"{label}: duplicate option ids must raise", "it returned normally")
    except ValueError:
        record(True, f"{label}: duplicate option ids must raise")
    except Exception as exc:  # noqa: BLE001
        record(False, f"{label}: duplicate option ids must raise ValueError, not crash", f"raised {type(exc).__name__}: {exc}")


def case_reject_open_human_decision_empty_prompt(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    port = make(tmp / "trail.jsonl")
    try:
        port.open_human_decision(prompt="   ", options=[DecisionOption(id="a", label="A")])
        record(False, f"{label}: an empty prompt must raise", "it returned normally")
    except ValueError:
        record(True, f"{label}: an empty prompt must raise")
    except Exception as exc:  # noqa: BLE001
        record(False, f"{label}: an empty prompt must raise ValueError, not crash", f"raised {type(exc).__name__}: {exc}")


def case_reject_adapter_returning_unknown_option_id(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    # Exercises the port's own validation, not adapter-specific misbehaviour: a FakeAdapter
    # with an injected `decide` lets us prove the base class actually checks the answer it
    # gets back, for every adapter, rather than trusting it.
    trail_path = tmp / "trail.jsonl"
    port = FakeAdapter(
        trail_path=trail_path,
        decide=lambda _p, _opts: HumanDecision(option_id="not-an-offered-option"),
    )
    handle = port.open_human_decision(prompt="x", options=[DecisionOption(id="a", label="A")])
    try:
        port.resume_human_decision(handle)
        record(False, "port: an adapter returning an unoffered option_id must raise", "it returned normally")
    except ValueError:
        record(True, "port: an adapter returning an unoffered option_id must raise")
    except Exception as exc:  # noqa: BLE001 — a crash is a failure, not a rejection
        record(
            False,
            "port: an adapter returning an unoffered option_id must raise ValueError, not crash",
            f"raised {type(exc).__name__}: {exc}",
        )
    record(
        _trail_events(trail_path, "human.decision_answered") == [],
        "port: a rejected answer records no human.decision_answered event",
    )


def case_accept_record_evidence_appends_one_valid_line(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    port.record_evidence({"type": "artifact.produced", "artifact": {"kind": "doc", "path": "docs/x.md"}})

    lines = [line for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    record(len(lines) == 1, f"{label}: record_evidence appends exactly one JSONL line", f"got {len(lines)}")
    if not lines:
        return  # Nothing was written at all — the one assertion above already says so.

    validator = load_schema("evidence/schema/event.schema.json")
    event = json.loads(lines[0])
    errors = list(validator.iter_errors(event))
    record(not errors, f"{label}: the recorded event satisfies evidence/schema/event.schema.json", str(errors))
    record(event.get("project") == "contract-case", f"{label}: the recorded event carries the adapter's project")


def case_accept_report_cost_uses_current_work_item(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    trail_path = tmp / "trail.jsonl"
    port = make(trail_path)
    work_item = port.create_work_item(title="billable thing")
    port.report_cost(amount=1.25, currency="USD")

    lines = [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    cost_events = [e for e in lines if e.get("type") == "cost.sampled"]
    record(len(cost_events) == 1, f"{label}: report_cost emits exactly one cost.sampled event", f"got {len(cost_events)}")
    if cost_events:
        record(
            cost_events[0].get("work_item") == work_item,
            f"{label}: the cost event is attached to the current work item",
            f"got {cost_events[0].get('work_item')!r}, expected {work_item!r}",
        )
        record(cost_events[0]["cost"]["amount"] == 1.25, f"{label}: the cost amount round-trips")


def case_reject_report_cost_without_a_work_item(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    port = make(tmp / "trail.jsonl")
    try:
        port.report_cost(amount=1.0)
        record(False, f"{label}: report_cost with no current work item must raise", "it returned normally")
    except ValueError:
        record(True, f"{label}: report_cost with no current work item must raise")
    except Exception as exc:  # noqa: BLE001 — a crash is a failure, not a rejection
        record(
            False,
            f"{label}: report_cost with no current work item must raise ValueError, not crash",
            f"raised {type(exc).__name__}: {exc}",
        )


CASES: list[Callable[[Path, Callable[[Path], OrchestrationPort], str], None]] = [
    case_accept_create_work_item_returns_stable_distinct_ids,
    case_reject_create_work_item_empty_title,
    case_accept_open_then_resume_returns_offered_option,
    case_accept_open_and_answer_are_each_recorded_once,
    case_accept_handle_round_trips_through_the_trail,
    case_reject_open_human_decision_no_options,
    case_reject_open_human_decision_duplicate_option_ids,
    case_reject_open_human_decision_empty_prompt,
    case_accept_record_evidence_appends_one_valid_line,
    case_accept_report_cost_uses_current_work_item,
    case_reject_report_cost_without_a_work_item,
]


def case_pending_decision_resumes_to_none_then_to_the_answer(
    tmp: Path, port: OrchestrationPort, settle: Callable[[DecisionHandle], None], label: str
) -> None:
    """The state the old contract could not express: asked, not yet answered.

    `resume` returning None is an ordinary outcome, not an error and not a timeout. Nothing
    is recorded for it — a decision nobody has answered is not a human intervention."""
    trail_path = Path(port._trail_path)  # noqa: SLF001 — asserting on the trail this port writes
    handle = port.open_human_decision(
        prompt="Proceed?",
        options=[DecisionOption(id="yes", label="Yes"), DecisionOption(id="no", label="No")],
        stage="release",
    )
    first = port.resume_human_decision(handle)
    record(first is None, f"{label}: resume before the human answers returns None", f"got {first!r}")
    record(
        _trail_events(trail_path, "human.decision_answered") == [],
        f"{label}: an unanswered decision records no human.decision_answered event",
    )
    record(len(pending_decisions(trail_path)) == 1, f"{label}: it stays pending in the trail")

    settle(handle)

    second = port.resume_human_decision(handle)
    record(second is not None, f"{label}: resume after the human answers returns the decision")
    record(len(_trail_events(trail_path, "human.decision_answered")) == 1, f"{label}: now exactly one answered event exists")
    record(pending_decisions(trail_path) == [], f"{label}: and it is no longer pending")


def case_paperclip_refuses_to_pretend_it_can_block(tmp: Path) -> None:
    """The M1-3 finding, now a control instead of a docstring: an adapter whose platform
    answers on a later run must refuse `await_human_decision` rather than degrade into a
    sleep loop."""
    port = make_paperclip(tmp / "trail.jsonl")
    record(port.supports_blocking is False, "paperclip: declares supports_blocking = False")
    try:
        port.await_human_decision(prompt="Proceed?", options=[DecisionOption(id="yes", label="Yes")])
        record(False, "paperclip: await_human_decision must be refused", "it returned normally")
    except BlockingNotSupported:
        record(True, "paperclip: await_human_decision raises BlockingNotSupported")
    except Exception as exc:  # noqa: BLE001
        record(False, "paperclip: await_human_decision must raise BlockingNotSupported", f"raised {type(exc).__name__}: {exc}")
    record(
        _trail_events(tmp / "trail.jsonl", "human.decision_requested") == [],
        "paperclip: a refused await opens no decision — nothing is left dangling on the platform",
    )


def case_fake_may_block_because_it_honestly_can(tmp: Path) -> None:
    port = make_fake(tmp / "trail.jsonl")
    record(port.supports_blocking is True, "fake: declares supports_blocking = True")
    decision = port.await_human_decision(prompt="Proceed?", options=[DecisionOption(id="yes", label="Yes")])
    record(decision.option_id == "yes", "fake: await_human_decision returns the answer", str(decision))
    record(
        len(_trail_events(tmp / "trail.jsonl", "human.decision_answered")) == 1,
        "fake: the blocking helper still records exactly one answered event",
    )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="orchestration-port-test-") as tmp_str:
        tmp = Path(tmp_str)
        for adapter_label, factory in ADAPTERS.items():
            for i, case in enumerate(CASES):
                case_dir = tmp / f"{adapter_label.split()[0]}-{i}"
                case_dir.mkdir()
                case(case_dir, factory, adapter_label)

        (tmp / "unknown-option").mkdir()
        case_reject_adapter_returning_unknown_option_id(tmp / "unknown-option", make_fake, "fake")

        # The pending case, once per adapter, with the adapter-specific way a human answers.
        (tmp / "pending-fake").mkdir()
        fake_pending = FakeAdapter(
            trail_path=tmp / "pending-fake" / "trail.jsonl",
            project="contract-case",
            run="run-1",
            core_version="0.0.0-test",
            decide=lambda _p, _opts: None,
        )
        case_pending_decision_resumes_to_none_then_to_the_answer(
            tmp / "pending-fake", fake_pending, lambda h: fake_pending.answer(h.id, "yes"), "fake"
        )

        (tmp / "pending-paperclip").mkdir()
        # resolve_after_polls=1: the stub reports unanswered on the first poll and answered
        # on the second, which is the two-run shape this whole amendment is about.
        paperclip_pending = make_paperclip(tmp / "pending-paperclip" / "trail.jsonl", resolve_after_polls=1)
        case_pending_decision_resumes_to_none_then_to_the_answer(
            tmp / "pending-paperclip", paperclip_pending, lambda _h: None, "paperclip (stub transport)"
        )

        (tmp / "pc-no-block").mkdir()
        case_paperclip_refuses_to_pretend_it_can_block(tmp / "pc-no-block")
        (tmp / "fake-block").mkdir()
        case_fake_may_block_because_it_honestly_can(tmp / "fake-block")

    if failures:
        print(f"test_orchestration_port: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        print(
            "\nA failure here means the port contract diverges between adapters, or an "
            "adapter is trusted without being checked (ADR-0002)."
        )
        return 1

    print(f"test_orchestration_port: clean — {passes} assertion(s) across {len(ADAPTERS)} adapter(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
