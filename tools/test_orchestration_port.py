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
from delivery.orchestration.port import DecisionOption, HumanDecision, OrchestrationPort  # noqa: E402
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
        poll_interval_seconds=0.001,
        timeout_seconds=0.05,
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


def case_accept_request_human_decision_returns_offered_option(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    port = make(tmp / "trail.jsonl")
    options = [DecisionOption(id="ship", label="Ship it"), DecisionOption(id="hold", label="Hold")]
    decision = port.request_human_decision(prompt="Ship the release?", options=options)
    record(isinstance(decision, HumanDecision), f"{label}: request_human_decision returns a HumanDecision")
    record(
        decision.option_id in {"ship", "hold"},
        f"{label}: the returned option_id is one of the offered options",
        f"got {decision.option_id!r}",
    )


def case_reject_request_human_decision_no_options(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    port = make(tmp / "trail.jsonl")
    try:
        port.request_human_decision(prompt="Anything?", options=[])
        record(False, f"{label}: request_human_decision with no options must raise", "it returned normally")
    except ValueError:
        record(True, f"{label}: request_human_decision with no options must raise")
    except Exception as exc:  # noqa: BLE001 — a crash is a failure, not a rejection
        record(
            False,
            f"{label}: request_human_decision with no options must raise ValueError, not crash",
            f"raised {type(exc).__name__}: {exc}",
        )


def case_reject_adapter_returning_unknown_option_id(tmp: Path, make: Callable[[Path], OrchestrationPort], label: str) -> None:
    # Exercises the port's own validation, not adapter-specific misbehaviour: a FakeAdapter
    # with an injected `decide` lets us prove the base class actually checks the answer it
    # gets back, for every adapter, rather than trusting it.
    port = FakeAdapter(
        trail_path=tmp / "trail.jsonl",
        decide=lambda _p, _opts: HumanDecision(option_id="not-an-offered-option"),
    )
    try:
        port.request_human_decision(prompt="x", options=[DecisionOption(id="a", label="A")])
        record(False, "port: an adapter returning an unoffered option_id must raise", "it returned normally")
    except ValueError:
        record(True, "port: an adapter returning an unoffered option_id must raise")
    except Exception as exc:  # noqa: BLE001 — a crash is a failure, not a rejection
        record(
            False,
            "port: an adapter returning an unoffered option_id must raise ValueError, not crash",
            f"raised {type(exc).__name__}: {exc}",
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
    case_accept_request_human_decision_returns_offered_option,
    case_reject_request_human_decision_no_options,
    case_accept_record_evidence_appends_one_valid_line,
    case_accept_report_cost_uses_current_work_item,
    case_reject_report_cost_without_a_work_item,
]


def case_paperclip_blocks_until_the_stub_answers_after_polling(tmp: Path) -> None:
    """Not a cross-adapter contract case — it asserts the specific poll behaviour described
    in the finding on PaperclipAdapter._do_request_human_decision: the adapter only returns
    once the transport reports the decision resolved, however many polls that takes within
    the timeout."""
    port = make_paperclip(tmp / "trail.jsonl", resolve_after_polls=3)
    decision = port.request_human_decision(
        prompt="Proceed?",
        options=[DecisionOption(id="yes", label="Yes"), DecisionOption(id="no", label="No")],
    )
    record(decision.option_id == "yes", "paperclip: returns the stub's answer after polling", str(decision))


def case_paperclip_times_out_if_never_answered(tmp: Path) -> None:
    port = make_paperclip(tmp / "trail.jsonl", resolve_after_polls=10_000)
    try:
        port.request_human_decision(prompt="Proceed?", options=[DecisionOption(id="yes", label="Yes")])
        record(False, "paperclip: an unanswered decision must eventually raise TimeoutError", "it returned normally")
    except TimeoutError:
        record(True, "paperclip: an unanswered decision must eventually raise TimeoutError")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="orchestration-port-test-") as tmp_str:
        tmp = Path(tmp_str)
        for adapter_label, factory in ADAPTERS.items():
            for i, case in enumerate(CASES):
                case_dir = tmp / f"{adapter_label.split()[0]}-{i}"
                case_dir.mkdir()
                case(case_dir, factory, adapter_label)

        case_reject_adapter_returning_unknown_option_id(tmp / "unknown-option", make_fake, "fake")

        (tmp / "pc-blocks").mkdir()
        case_paperclip_blocks_until_the_stub_answers_after_polling(tmp / "pc-blocks")
        (tmp / "pc-timeout").mkdir()
        case_paperclip_times_out_if_never_answered(tmp / "pc-timeout")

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
