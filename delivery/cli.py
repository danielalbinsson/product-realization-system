"""The `delivery` CLI: validate, apply, status. Python 3, standard library plus the same
PyYAML/jsonschema pair `tools/validate.py` already depends on (see this PR's description for
why that pair, and not `delivery`'s own code, is the dependency)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

CORE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CORE_ROOT / "tools"))
from validate import validate_target  # noqa: E402

from delivery import apply as apply_mod
from delivery import ledger as ledger_mod
from delivery import status as status_mod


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

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
