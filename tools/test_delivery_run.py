#!/usr/bin/env python3
"""`delivery run` (PRO-43): the CLI entry point drives all seven stage runners end to end, in
one invocation when every decision is answered up front, and resumes correctly across separate
invocations when a decision is left for later. Neither has ever been true of this system before
this slice — every demonstration prior was a hand-written, uncommitted script
(`demo-pro14-s2/README.md`'s own "Reproducing this" section says so), and none drove `outcomes`,
the seventh stage, in the same run as the other six (`demo-pro14-s2/README.md`: "`outcomes` is
not exercised here").

Exercises `delivery.cli.main(["run", ...])` directly — the actual entry point `bin/delivery`
calls, not `delivery.run.run_lifecycle` directly — against a bare temporary target (no
`delivery apply` run first: `delivery run` works against plain core defaults when
`.delivery/config.yaml` does not exist yet; see `delivery.run._resolved_stages`). The fake
orchestration adapter and fake forge are this slice's only adapter; wiring a real one is a
later slice's acceptance criterion, not this file's.

Run: python tools/test_delivery_run.py
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from delivery import cli as cli_mod  # noqa: E402
from delivery import run as run_mod  # noqa: E402

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: object = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + str(detail) if detail else ''}")


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = cli_mod.main(argv)
    return code, buf.getvalue()


def _events(trail_path: Path) -> list[dict]:
    if not trail_path.exists():
        return []
    return [json.loads(line) for line in trail_path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _entered_count(events: list[dict], stage: str, work_item: str) -> int:
    return sum(
        1 for e in events
        if e.get("type") == "stage.entered" and e.get("stage") == stage and e.get("work_item") == work_item
    )


def _exited(events: list[dict], stage: str, work_item: str) -> dict | None:
    matches = [
        e for e in events
        if e.get("type") == "stage.exited" and e.get("stage") == stage and e.get("work_item") == work_item
    ]
    return matches[-1] if matches else None


def case_one_invocation_completes_all_seven_stages_with_answers_supplied_up_front() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        code, out = _run_cli(
            [
                "run", "--target", str(target), "--work-item", "wi-oneshot",
                "--answer", "requirements=approve", "--answer", "release=approve",
            ]
        )
        record(code == 0, "a single invocation with both decisions pre-answered exits 0", f"code={code} output={out!r}")
        record("complete" in out, "the CLI reports completion", out)

        events = _events(target / run_mod.TRAIL_REL)
        for stage in run_mod.STAGE_ORDER:
            exited = _exited(events, stage, "wi-oneshot")
            record(exited is not None and exited.get("outcome") == "pass", f"{stage} exited pass in the one-shot run", exited)
            record(_entered_count(events, stage, "wi-oneshot") == 1, f"{stage} was entered exactly once", events)


def case_resume_after_pause_does_not_redo_completed_stages_or_reask_answered_decisions() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-resume"
        trail_path = target / run_mod.TRAIL_REL

        code1, out1 = _run_cli(["run", "--target", str(target), "--work-item", work_item])
        record(code1 == 2, "the first call, with no answers, pauses at requirements", f"code={code1} output={out1!r}")
        events1 = _events(trail_path)
        record(_exited(events1, "discovery", work_item) is not None, "discovery already exited before the pause", events1)
        record(_exited(events1, "requirements", work_item) is None, "requirements has not exited — it is the pause point", events1)
        record(_entered_count(events1, "architecture", work_item) == 0, "architecture was never entered before requirements is answered", events1)

        code2, out2 = _run_cli(
            ["run", "--target", str(target), "--work-item", work_item, "--answer", "requirements=approve"]
        )
        record(code2 == 2, "the second call answers requirements, runs ahead, and pauses again at release", f"code={code2} output={out2!r}")
        events2 = _events(trail_path)
        for stage in ("discovery", "requirements", "architecture", "implementation", "verification"):
            exited = _exited(events2, stage, work_item)
            record(exited is not None and exited.get("outcome") == "pass", f"{stage} exited pass by the second call", exited)
        record(_exited(events2, "release", work_item) is None, "release has not exited — it is the second pause point", events2)
        record(_entered_count(events2, "discovery", work_item) == 1, "discovery was not redone on the second call", events2)
        record(_entered_count(events2, "requirements", work_item) == 1, "requirements was not reopened/reasked on the second call", events2)

        code3, out3 = _run_cli(
            [
                "run", "--target", str(target), "--work-item", work_item,
                "--answer", "requirements=approve", "--answer", "release=approve",
            ]
        )
        record(code3 == 0, "the third call answers release and completes the run", f"code={code3} output={out3!r}")
        events3 = _events(trail_path)
        for stage in run_mod.STAGE_ORDER:
            exited = _exited(events3, stage, work_item)
            record(exited is not None and exited.get("outcome") == "pass", f"{stage} exited pass by the third call", exited)
            record(_entered_count(events3, stage, work_item) == 1, f"{stage} was entered exactly once across all three calls", events3)


def case_a_rejected_decision_stops_the_run_before_later_stages_ever_run() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-rejected"
        code, out = _run_cli(
            ["run", "--target", str(target), "--work-item", work_item, "--answer", "requirements=reject"]
        )
        record(code != 0, "a rejected requirements decision exits non-zero", f"code={code} output={out!r}")

        events = _events(target / run_mod.TRAIL_REL)
        exited = _exited(events, "requirements", work_item)
        record(exited is not None and exited.get("outcome") == "fail", "requirements exits fail on rejection", exited)
        for stage in ("architecture", "implementation", "verification", "release", "outcomes"):
            record(_entered_count(events, stage, work_item) == 0, f"{stage} never ran after requirements was rejected", events)


def case_an_invalid_answer_option_is_refused_rather_than_silently_ignored() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        work_item = "wi-bad-answer"
        code, out = _run_cli(
            ["run", "--target", str(target), "--work-item", work_item, "--answer", "requirements=yolo"]
        )
        record(code != 0, "an answer naming an option the decision never offered exits non-zero", f"code={code} output={out!r}")
        events = _events(target / run_mod.TRAIL_REL)
        record(_exited(events, "requirements", work_item) is None, "requirements never exits on a bad answer", events)


CASES = [
    case_one_invocation_completes_all_seven_stages_with_answers_supplied_up_front,
    case_resume_after_pause_does_not_redo_completed_stages_or_reask_answered_decisions,
    case_a_rejected_decision_stops_the_run_before_later_stages_ever_run,
    case_an_invalid_answer_option_is_refused_rather_than_silently_ignored,
]


def main() -> int:
    for case in CASES:
        try:
            case()
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{case.__name__}: raised {exc!r}")
    print(f"test_delivery_run: {passes} passed, {len(failures)} failed")
    for f in failures:
        print(f"  FAIL: {f}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
