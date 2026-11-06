"""The `delivery` CLI: validate, apply, status, ledger, run. Python 3, standard library plus
the same PyYAML/jsonschema pair `tools/validate.py` already depends on (see this PR's
description for why that pair, and not `delivery`'s own code, is the dependency).

`cmd_run` is this module's one exception to never naming a concrete adapter: `delivery/run.py`
(the orchestration loop `cmd_run` calls into) is adapter-agnostic by construction (ADR-0002),
taking a `port_factory` and a `forge` as parameters — this function is where PRO-43 picks
`FakeAdapter` / `FakeForge` as this slice's default, the one concrete choice the loop itself
never makes. `tools/check_containment.py`'s `ALLOWED_FILES` names this file for exactly that
reason, the same way it already names each runner's own test module."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

CORE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CORE_ROOT / "tools"))
from validate import validate_target  # noqa: E402

from adapters.fake.adapter import FakeAdapter  # noqa: E402
from adapters.fake.forge import FakeForge  # noqa: E402

from delivery import apply as apply_mod
from delivery import ledger as ledger_mod
from delivery import run as run_mod
from delivery import status as status_mod
from delivery.orchestration.port import HumanDecision, pending_decisions


def cmd_validate(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    problems, _ = validate_target(target)
    if problems:
        print(f"validate: {len(problems)} problem(s)\n")
        for p in problems:
            print(f"  {p}")
        return 1
    print(f"validate: clean — {target}")
    return 0


def cmd_apply(args: argparse.Namespace) -> int:
    return apply_mod.run_apply(Path(args.target).resolve(), force=args.force)


def cmd_status(args: argparse.Namespace) -> int:
    return status_mod.run_status(Path(args.target).resolve())


def cmd_ledger(args: argparse.Namespace) -> int:
    return ledger_mod.run_ledger(Path(args.target).resolve(), generated_at=args.generated_at)


def _parse_answers(raw: list[str]) -> dict[str, str]:
    """`["requirements=approve", "release=approve"]` -> `{"requirements": "approve", ...}`.
    Raises `ValueError` naming the bad entry rather than silently dropping it."""
    answers: dict[str, str] = {}
    for entry in raw:
        if "=" not in entry:
            raise ValueError(f"--answer {entry!r} is not STAGE=OPTION (missing '=')")
        stage_id, option_id = entry.split("=", 1)
        stage_id, option_id = stage_id.strip(), option_id.strip()
        if not stage_id or not option_id:
            raise ValueError(f"--answer {entry!r} is not STAGE=OPTION (empty stage or option)")
        answers[stage_id] = option_id
    return answers


def _make_port_factory(trail_path: Path, work_item: str, answers: dict[str, str]):
    """One `FakeAdapter` per stage call (PRO-43). Two separate mechanisms, for two separate
    moments a decision can need an answer:

    - **Opening fresh, this call**: the `decide` callback below answers it immediately if
      `--answer` named this stage, so a stage whose decision is opened and answered in the same
      `delivery run` invocation can resume and exit before the loop moves on (what makes "one
      invocation completes all seven stages" possible at all).
    - **Already open from an earlier invocation**: `decide` is not consulted for this — a
      resuming call reaches `OrchestrationPort.resume_human_decision`, never
      `open_human_decision`, so nothing here would otherwise run for it. `pending_decisions`
      finds that still-open handle on the trail and `FakeAdapter.answer` (a test/CLI-adapter
      helper, not part of the generic port — this is why this lives here and not in
      `delivery/run.py`) answers it before the runner is called, exactly standing in for "a
      human answered the card" on a real platform.

    The sidecar answer file next to `trail_path` (not this adapter instance) is `FakeAdapter`'s
    actual source of truth across calls, so a fresh instance per stage costs nothing and keeps
    one stage's answer from ever being offered to another's decision.
    """

    def factory(stage_id: str) -> FakeAdapter:
        def decide(prompt: str, options):
            option_id = answers.get(stage_id)
            if option_id is None:
                return None
            valid = {o.id for o in options}
            if option_id not in valid:
                raise ValueError(
                    f"--answer {stage_id}={option_id!r} is not one of this decision's options: "
                    f"{sorted(valid)}"
                )
            return HumanDecision(option_id=option_id, responder="delivery-run-cli")

        port = FakeAdapter(trail_path=trail_path, decide=decide)

        option_id = answers.get(stage_id)
        if option_id is not None:
            for handle in pending_decisions(trail_path):
                if handle.stage != stage_id or handle.work_item != work_item:
                    continue
                if option_id not in handle.option_ids:
                    raise ValueError(
                        f"--answer {stage_id}={option_id!r} is not one of this decision's "
                        f"options: {sorted(handle.option_ids)}"
                    )
                port.answer(handle.id, option_id, responder="delivery-run-cli")

        return port

    return factory


def cmd_run(args: argparse.Namespace) -> int:
    target = Path(args.target).resolve()
    try:
        answers = _parse_answers(args.answer)
    except ValueError as exc:
        print(f"run: {exc}")
        return 1

    trail_path = target / run_mod.TRAIL_REL
    forge = FakeForge(repository=args.repository)

    try:
        report = run_mod.run_lifecycle(
            target=target,
            work_item=args.work_item,
            port_factory=_make_port_factory(trail_path, args.work_item, answers),
            forge=forge,
            commit=args.commit,
            pr_number=args.pr_number,
            short_name=args.short_name,
            generated_at=args.generated_at,
        )
    except Exception as exc:  # noqa: BLE001 — every exit here is a clean, explained one
        print(f"run: {exc}")
        return 1

    print(f"delivery run: work_item={report.work_item} commit={report.commit}\n")
    for s in report.stages:
        if s.status == "exited":
            print(f"  {s.stage:<14} exited        outcome={s.outcome}")
        elif s.status == "already_done":
            print(f"  {s.stage:<14} already done  outcome={s.outcome}")
        elif s.status == "disabled":
            print(f"  {s.stage:<14} disabled (this project's config.yaml turned it off)")
        elif s.status == "paused":
            options = " | ".join(s.options)
            print(f"  {s.stage:<14} PAUSED        {s.prompt} ({options})")

    print()
    if report.stop_reason is None:
        print(f"run: complete — {len(report.stages)}/{len(run_mod.STAGE_ORDER)} stages passed")
        return 0
    if report.stop_reason == "paused":
        paused = report.stages[-1]
        print(
            f"run: paused at {paused.stage!r} awaiting a human decision — re-run this same "
            f"command with --work-item {report.work_item} --commit {report.commit} and "
            f"--answer {paused.stage}=<option> to continue"
        )
        return 2
    stopped = report.stages[-1]
    print(f"run: stopped — {stopped.stage!r} did not pass its gate (outcome={stopped.outcome})")
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="delivery", description="The core/config install seam (ADR-0001).")
    sub = parser.add_subparsers(dest="command", required=True)

    p_validate = sub.add_parser("validate", help="validate a target repository's .delivery/config.yaml")
    p_validate.add_argument("--target", default=".", help="path to the target repository (default: .)")
    p_validate.set_defaults(func=cmd_validate)

    p_apply = sub.add_parser("apply", help="install the core into a target repository")
    p_apply.add_argument("--target", required=True, help="path to the target repository")
    p_apply.add_argument(
        "--force", action="store_true", help="overwrite hand-edited generated files (records an evidence event)"
    )
    p_apply.set_defaults(func=cmd_apply)

    p_status = sub.add_parser("status", help="report installed core_version, enabled stages, override count")
    p_status.add_argument("--target", default=".", help="path to the target repository (default: .)")
    p_status.set_defaults(func=cmd_status)

    p_ledger = sub.add_parser("ledger", help="render the derived process ledger from a target's evidence trail")
    p_ledger.add_argument("--target", default=".", help="path to the target repository (default: .)")
    p_ledger.add_argument(
        "--generated-at",
        default=None,
        help="RFC 3339 timestamp to stamp the ledger with (default: now). Set this for reproducible output.",
    )
    p_ledger.set_defaults(func=cmd_ledger)

    p_run = sub.add_parser(
        "run",
        help="run all seven lifecycle stages end to end against the fake orchestration adapter",
        description=(
            "Drives discovery -> requirements -> architecture -> implementation -> verification "
            "-> release -> outcomes, in that order, against the existing stage runners "
            "(delivery/stage_runner.py). A stage already closed in the trail for --work-item is "
            "never redone. A stage with a required human decision pauses the run (exit 2) unless "
            "--answer supplies this call's decision for it; re-running the same command with that "
            "decision now answered resumes from where it paused, rather than starting over. A "
            "gate that does not pass (fail or blocked) stops the run (exit 1). Runs against the "
            "fake orchestration adapter and a fake forge — no network, no real PR or CI."
        ),
    )
    p_run.add_argument("--target", required=True, help="path to the target repository")
    p_run.add_argument(
        "--work-item", default="run",
        help="work item id scoping this lifecycle instance in the trail (default: run)",
    )
    p_run.add_argument(
        "--commit", default=None,
        help="candidate commit sha threaded through every stage (default: derived from --work-item)",
    )
    p_run.add_argument(
        "--pr-number", type=int, default=1,
        help="pull request number the fake forge resolves verification's CI check against (default: 1)",
    )
    p_run.add_argument(
        "--short-name", default="sample change",
        help="short name used in the generated artifacts (default: 'sample change')",
    )
    p_run.add_argument(
        "--repository", default="fake-owner/fake-repo",
        help="repository name recorded against the fake forge (default: fake-owner/fake-repo)",
    )
    p_run.add_argument(
        "--answer", action="append", default=[], metavar="STAGE=OPTION",
        help=(
            "answer a stage's pending human decision, e.g. requirements=approve or "
            "release=approve (repeatable; see --help output above for when this is needed)"
        ),
    )
    p_run.add_argument(
        "--generated-at", default=None,
        help="RFC 3339 timestamp stamped on the outcomes stage's embedded ledger (default: now)",
    )
    p_run.set_defaults(func=cmd_run)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
