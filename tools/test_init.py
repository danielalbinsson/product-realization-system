#!/usr/bin/env python3
"""Prove `delivery init` scaffolds a config a stranger can actually use (G1, PRO-59) — and
that it refuses rather than clobbering one that already exists.

Same discipline as tools/test_apply.py: a reject case and an accept case are both mandatory.
Checking only the happy path would leave "refuses when a config already exists" an assertion
nobody ever saw fail; checking only the refusal would leave the scaffold itself unverified.

Run: python tools/test_init.py
"""

from __future__ import annotations

import contextlib
import io
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from delivery import cli as cli_mod  # noqa: E402
from delivery import init as init_mod  # noqa: E402
from validate import validate_target  # noqa: E402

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


# ---------------------------------------------------------------------------
# Reject case: init must refuse to clobber an existing config.
# ---------------------------------------------------------------------------


def test_reject_refuses_when_config_already_exists_without_force(tmp: Path) -> None:
    target = tmp / "already-configured"
    config_path = target / ".delivery" / "config.yaml"
    config_path.parent.mkdir(parents=True)
    config_path.write_text("hand written -- not touched by init\n", encoding="utf-8")

    rc = init_mod.run_init(target, force=False)

    record(rc != 0, "reject: init refuses when .delivery/config.yaml already exists")
    record(
        config_path.read_text(encoding="utf-8") == "hand written -- not touched by init\n",
        "reject: the existing config is byte-identical after the refused init",
    )


def test_accept_force_overwrites_an_existing_config(tmp: Path) -> None:
    target = tmp / "force-overwrite"
    config_path = target / ".delivery" / "config.yaml"
    config_path.parent.mkdir(parents=True)
    config_path.write_text("hand written -- will be overwritten\n", encoding="utf-8")

    rc = init_mod.run_init(target, force=True)

    record(rc == 0, "accept: init with --force overwrites an existing config")
    record(
        "hand written" not in config_path.read_text(encoding="utf-8"),
        "accept: the hand-written placeholder is gone after a forced init",
    )


# ---------------------------------------------------------------------------
# Accept cases: the scaffolded config must actually work, unedited.
# ---------------------------------------------------------------------------


def test_accept_scaffolded_config_validates_clean(tmp: Path) -> None:
    target = tmp / "fresh-validate"

    rc = init_mod.run_init(target, force=False)
    record(rc == 0, "accept: init on an empty directory succeeds")

    problems, doc = validate_target(target)
    record(problems == [], "accept: the scaffolded config validates with zero problems", problems)
    record(doc is not None and doc.get("project", {}).get("key"), "accept: the scaffolded config has a project key", doc)


def test_accept_delivery_validate_and_run_work_against_an_initially_empty_directory() -> None:
    """The acceptance criterion in G1's own words: after `delivery init`, both `delivery
    validate` and `delivery run` must work in a directory that started empty — exercised
    through `delivery.cli.main`, the same entry point `bin/delivery` calls, exactly as
    tools/test_delivery_run.py exercises `run`."""
    with tempfile.TemporaryDirectory() as tmp_str:
        target = Path(tmp_str)

        code0, out0 = _run_cli(["init", "--target", str(target)])
        record(code0 == 0, "accept: `delivery init` succeeds on an empty directory", f"code={code0} output={out0!r}")

        code1, out1 = _run_cli(["validate", "--target", str(target)])
        record(code1 == 0, "accept: `delivery validate` passes against the freshly scaffolded config", f"code={code1} output={out1!r}")

        code2, out2 = _run_cli(
            [
                "run", "--target", str(target), "--work-item", "wi-fresh-init",
                "--answer", "requirements=approve", "--answer", "release=approve",
            ]
        )
        record(code2 == 0, "accept: `delivery run` completes all seven stages against the freshly scaffolded config", f"code={code2} output={out2!r}")
        record("run: complete" in out2, "accept: the run reports completion", out2)


def test_accept_init_again_without_force_is_refused_through_the_cli() -> None:
    with tempfile.TemporaryDirectory() as tmp_str:
        target = Path(tmp_str)
        code1, _ = _run_cli(["init", "--target", str(target)])
        record(code1 == 0, "accept: the first `delivery init` succeeds")

        code2, out2 = _run_cli(["init", "--target", str(target)])
        record(code2 != 0, "reject: a second `delivery init` without --force is refused", out2)

        code3, _ = _run_cli(["init", "--target", str(target), "--force"])
        record(code3 == 0, "accept: `--force` lets a second `delivery init` through")


# ---------------------------------------------------------------------------
# Unit: the project-key derivation is schema-valid for every directory name it sees.
# ---------------------------------------------------------------------------

_KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def test_accept_default_project_key_is_always_schema_valid(tmp: Path) -> None:
    cases = ["My Project", "___", "already-lowercase-123", "UPPER_CASE", "日本語", ""]
    for name in cases:
        candidate = tmp / (name or "unnamed")
        candidate.mkdir(exist_ok=True)
        key = init_mod.default_project_key(candidate)
        record(
            bool(_KEY_PATTERN.match(key)),
            f"project-key: {name!r} -> {key!r} matches the config schema's key pattern",
            key,
        )


def test_reject_linked_destination_before_writing(tmp: Path) -> None:
    for mode in ("parent-symlink", "file-symlink", "file-hardlink"):
        case = tmp / mode
        target, outside = case / "target", case / "outside"
        target.mkdir(parents=True)
        outside.mkdir()
        config_path = target / ".delivery/config.yaml"
        external = outside / "config.yaml"
        if mode == "parent-symlink":
            (target / ".delivery").symlink_to(outside, target_is_directory=True)
        else:
            config_path.parent.mkdir()
            external.write_text("external hand-written config\n", encoding="utf-8")
            if mode == "file-symlink":
                config_path.symlink_to(external)
            else:
                config_path.hardlink_to(external)
        for force in (False, True):
            before = {
                str(p.relative_to(case)): p.read_bytes()
                for p in case.rglob("*") if p.is_file()
            }
            args = ["init", "--target", str(target)] + (["--force"] if force else [])
            rc, out = _run_cli(args)
            after = {
                str(p.relative_to(case)): p.read_bytes()
                for p in case.rglob("*") if p.is_file()
            }
            record(rc != 0, f"{mode}: force={force} refuses linked destination")
            record(before == after, f"{mode}: force={force} leaves both locations unchanged")
            record("refused" in out and str(config_path) in out,
                   f"{mode}: force={force} identifies the refused path")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="delivery-init-test-") as tmp_str:
        tmp = Path(tmp_str)
        test_reject_refuses_when_config_already_exists_without_force(tmp)
        test_reject_linked_destination_before_writing(tmp)
        test_accept_force_overwrites_an_existing_config(tmp)
        test_accept_scaffolded_config_validates_clean(tmp)
        test_accept_default_project_key_is_always_schema_valid(tmp)

    test_accept_delivery_validate_and_run_work_against_an_initially_empty_directory()
    test_accept_init_again_without_force_is_refused_through_the_cli()

    if failures:
        print(f"test_init: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        return 1

    print(f"test_init: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
