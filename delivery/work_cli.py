"""CLI presentation for real work; provider construction stays in cli.py."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from delivery.execution.port import ExecutionPort
from delivery.work import Coordinator, WorkError


def register_work_parser(subparsers, handler):
    parser = subparsers.add_parser("work", help="real local lead/engineer/QA coordination with saved human gates")
    actions = parser.add_subparsers(dest="work_action", required=True)
    for action in ("start", "status", "resume", "approve", "accept", "recover"):
        command = actions.add_parser(action)
        command.add_argument("--target", required=True, help="separate product Git repository root")
        command.add_argument("--id", required=True, help="stable work ID")
        command.set_defaults(func=handler)
        if action == "start":
            command.add_argument("--request-file", type=Path, required=True)
            command.add_argument("--check", action="append", required=True, metavar='JSON_ARGV',
                                 help='operator-approved argv, e.g. ["python3", "-m", "unittest"] (repeatable)')
            command.add_argument("--check-network", choices=("none", "loopback"), default="none",
                                 help="frozen check policy: no network (default) or local loopback only")
            command.add_argument("--fix-limit", type=int, default=2)
            command.add_argument("--max-invocations", type=int, default=7)
            command.add_argument("--timeout-seconds", type=int, default=900)
        elif action == "approve":
            command.add_argument("--scope-hash", required=True)
            command.add_argument("--actor", required=True, help="human operator attribution; not authenticated identity")
        elif action == "accept":
            command.add_argument("--candidate", required=True)
            command.add_argument("--actor", required=True)
        elif action == "resume":
            command.add_argument("--unblock-reason", default=None,
                                 help="explicitly retry a prerequisite-blocked role; limits are preserved")
        elif action == "recover":
            command.add_argument("--reason", required=True)
            command.add_argument("--confirm-stopped", action="store_true",
                                 help="operator has inspected/terminated previous execution and reviewed partial source changes")


def handle_work(args, executor: ExecutionPort | None) -> int:
    try:
        coordinator = Coordinator(Path(args.target), args.id, executor)
        action = args.work_action
        if action == "start":
            checks = [json.loads(value) for value in args.check]
            state = coordinator.create(args.request_file.read_text(), checks, fix_limit=args.fix_limit,
                                       max_invocations=args.max_invocations, timeout_seconds=args.timeout_seconds,
                                       check_network=getattr(args, "check_network", "none"))
        elif action == "status":
            state = coordinator.load()
        elif action == "approve":
            state = coordinator.approve(args.scope_hash, args.actor)
        elif action == "accept":
            state = coordinator.accept(args.candidate, args.actor)
        elif action == "recover":
            state = coordinator.recover(args.reason, args.confirm_stopped)
        else:
            state = coordinator.resume(args.unblock_reason)
        print(f"work: {state['run_id']} — {state['status']} (phase: {state['phase']})")
        print(f"target: {state['target']}")
        print(f"saved records: {coordinator.directory}")
        print(f"project check network: {state['definition'].get('check_network', 'none')}")
        print(f"role calls: {len(state['attempts'])}/{state['definition']['max_invocations']}; "
              f"fix rounds: {state['fix_rounds']}/{state['definition']['fix_limit']}")
        if state.get("reason"):
            print(f"reason: {state['reason']}")
        if state["status"] == "awaiting_scope":
            print(f"scope hash: {coordinator.scope_digest(state)}")
            print(f"Read brief.md, scope.md and plan.md in the saved-records directory before approving.")
            print("Next: delivery work approve --target <same target> --id <same id> --scope-hash <hash above> --actor <human>")
        elif state["status"] == "awaiting_acceptance":
            print(f"candidate: {state['expected_fingerprint']}")
            print(f"Read {coordinator.directory / 'handoff.md'}; no merge or deployment performed.")
        elif state["status"] == "accepted":
            print("Human handoff acceptance recorded. No merge, deployment or source-service change performed.")
        if state["status"] == "accepted":
            return 0
        if state["status"] in {"awaiting_scope", "awaiting_acceptance"}:
            return 2
        return 1
    except (WorkError, OSError, ValueError, TypeError) as exc:
        print(f"work: refused — {exc}", file=sys.stderr)
        return 3
