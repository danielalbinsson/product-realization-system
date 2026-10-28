#!/usr/bin/env python3
"""Prove the release gate rejects what it must reject — and still accepts what it must accept.

A check that has only ever been seen green is not known to be a check. ADR-0005 makes the
human release decision non-configurable; this file is the evidence that the claim is
enforced rather than asserted.

Two layers are tested, because the invariant is deliberately guarded twice:

  * `config/config.schema.json` — the declared contract.
  * `release_config_problems` / `release_core_problems` in tools/validate.py — an independent
    second opinion that does not read the schema.

Every reject case must be refused by BOTH. That is what makes the redundancy real: a
permissive edit to either layer alone leaves the other standing, and this suite goes red.

Run: python tools/test_negative.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from validate import (  # noqa: E402
    ROOT,
    load_schema,
    release_config_problems,
    release_core_problems,
    stages_problems,
)

CASES_DIR = ROOT / "tests/release-gate"

# The surrounding configuration every case shares. Only `stages` is under test, so everything
# else is the minimum the schema requires, with placeholder identity (ADR-0004).
BASE_CONFIG: dict[str, Any] = {
    "schema_version": 1,
    "core_version": "0.1.0",
    "project": {"key": "case", "name": "Release gate case"},
    "repository": {
        "forge": "github",
        "owner": "example-owner",
        "name": "example-repo",
        "default_branch": "main",
    },
}

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


def run_config_cases() -> None:
    validator = load_schema("config/config.schema.json")
    case_files = sorted(CASES_DIR.glob("*.yaml"))
    if not case_files:
        failures.append(f"no cases found in {CASES_DIR.relative_to(ROOT)} — this suite proves nothing")
        return

    for path in case_files:
        rel = path.relative_to(ROOT).as_posix()
        case = yaml.safe_load(path.read_text(encoding="utf-8"))
        label = f"{path.stem} ({case.get('name')})"

        expect = case.get("expect")
        if expect not in ("reject", "accept"):
            failures.append(f"{rel}: expect must be 'reject' or 'accept', got {expect!r}")
            continue

        doc = dict(BASE_CONFIG)
        doc["stages"] = case.get("stages") or {}

        schema_errors = [e.message for e in validator.iter_errors(doc)]
        independent = release_config_problems(doc, rel)

        if expect == "reject":
            record(bool(schema_errors), f"{label} — schema must reject", "schema accepted it")
            record(bool(independent), f"{label} — validate.py must reject", "independent check accepted it")

            needle = case.get("must_mention")
            if needle:
                record(
                    any(needle.lower() in p.lower() for p in independent),
                    f"{label} — message must mention {needle!r}",
                    f"got {independent}",
                )
        else:
            record(not schema_errors, f"{label} — schema must accept", f"schema said {schema_errors}")
            record(not independent, f"{label} — validate.py must accept", f"check said {independent}")


def run_core_cases() -> None:
    """The same bypass, one layer up: the core's own lifecycle/stages.yaml.

    Locking project configuration while leaving the core editable would move the hole rather
    than close it, so these mutate the real stages document in memory and assert rejection.
    """
    source = yaml.safe_load((ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))

    # Positive control first: untouched, the real file must pass.
    record(
        not stages_problems(source),
        "core: unmodified lifecycle/stages.yaml must pass",
        f"got {stages_problems(source)}",
    )

    def mutated(fn) -> list[Any]:
        doc = yaml.safe_load((ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))
        stages = doc["stages"]
        release = next(s for s in stages if s["id"] == "release")
        fn(stages, release)
        return stages

    def set_non_blocking(_stages, release):
        release["gate"]["blocking"] = False

    def set_decision_optional(_stages, release):
        release["human_decision"]["required"] = False

    def set_decision_to_string(_stages, release):
        # The shape other stages use for "no human needed". On the release stage it is a
        # bypass — and before ADR-0005 it crashed the validator with an AttributeError
        # instead of reporting a problem.
        release["human_decision"] = "none"

    def remove_release(stages, release):
        stages.remove(release)

    core_cases = [
        ("core: release gate.blocking false must be rejected", set_non_blocking, "cannot be trusted|must be true"),
        ("core: release human_decision.required false must be rejected", set_decision_optional, "must be true"),
        ("core: release human_decision 'none' must be rejected, not crash", set_decision_to_string, "must be a mapping"),
        ("core: removing the release stage must be rejected", remove_release, "not optional"),
    ]

    for label, mutate, needles in core_cases:
        try:
            problems = release_core_problems(mutated(mutate))
        except Exception as exc:  # noqa: BLE001 — a crash is a failure, not a rejection
            record(False, label, f"raised {type(exc).__name__}: {exc}")
            continue
        record(bool(problems), label, "accepted it")
        if problems:
            record(
                any(any(n in p for n in needles.split("|")) for p in problems),
                f"{label} — message must explain why",
                f"got {problems}",
            )


def main() -> int:
    run_config_cases()
    run_core_cases()

    if failures:
        print(f"test_negative: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        print(
            "\nA failure here means the release decision is bypassable. That is the one thing "
            "this system guarantees unconditionally (ADR-0005)."
        )
        return 1

    print(f"test_negative: clean — {passes} assertion(s); the release decision cannot be configured away")
    return 0


if __name__ == "__main__":
    sys.exit(main())
