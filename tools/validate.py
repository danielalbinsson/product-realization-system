#!/usr/bin/env python3
"""Validate the core's own contracts against their fixtures.

Four things, each of which would otherwise rot silently:

  1. lifecycle/stages.yaml parses, declares the seven stages, and every gate is well formed.
  2. The release stage's human decision is intact in the core — gate blocking, decision
     required (ADR-0005).
  3. Every fixture .delivery/config.yaml satisfies config/config.schema.json, names only
     stage ids that lifecycle/stages.yaml declares, and does not bypass the release
     decision (ADR-0005).
  4. Every line of every fixture evidence trail satisfies evidence/schema/event.schema.json.

Fixtures exist so these schemas are exercised from the first commit rather than from the
first project that happens to break them.

Checks 2 and 3 are deliberately redundant with config/config.schema.json. The schema is the
contract; these are an independent second opinion, so a permissive edit to the schema cannot
silently remove the one guarantee this system makes unconditionally. The functions below are
pure and return problems rather than printing, so tools/test_negative.py can assert that they
*reject* — a gate only ever seen green is not known to be a gate.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_STAGES = [
    "discovery",
    "requirements",
    "architecture",
    "implementation",
    "verification",
    "release",
    "outcomes",
]

# The stage whose human decision is not configurable, anywhere, by anyone (ADR-0005).
RELEASE = "release"


def load_schema(rel: str) -> Draft202012Validator:
    schema = json.loads((ROOT / rel).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def stages_problems(doc: Any) -> list[str]:
    """Problems with lifecycle/stages.yaml. Pure: returns, does not print."""
    problems: list[str] = []
    where0 = "lifecycle/stages.yaml"

    if not isinstance(doc, dict) or not isinstance(doc.get("stages"), list):
        return [f"{where0}: no 'stages' list"]

    stages = doc["stages"]
    ids = [s.get("id") for s in stages if isinstance(s, dict)]
    if ids != EXPECTED_STAGES:
        problems.append(f"{where0}: stages are {ids}, expected {EXPECTED_STAGES}")

    for stage in stages:
        if not isinstance(stage, dict):
            problems.append(f"{where0}: a stage entry is not a mapping")
            continue
        where = f"{where0}[{stage.get('id')}]"
        for field in ("name", "purpose", "role", "inputs", "outputs", "gate", "human_decision"):
            if field not in stage:
                problems.append(f"{where}: missing '{field}'")
        gate = stage.get("gate")
        if not isinstance(gate, dict):
            problems.append(f"{where}: gate is not a mapping")
            continue
        if not gate.get("criteria"):
            problems.append(f"{where}: gate declares no criteria — an unfalsifiable gate is not a gate")
        if "blocking" not in gate:
            problems.append(f"{where}: gate does not say whether it blocks")

    problems.extend(release_core_problems(stages))
    return problems


def release_core_problems(stages: list[Any]) -> list[str]:
    """The release decision is intact in the core itself (ADR-0005).

    Separate from stages_problems so the invariant is one readable block rather than a
    condition buried in a loop, and so a negative test can target it directly.
    """
    problems: list[str] = []
    where = f"lifecycle/stages.yaml[{RELEASE}]"

    release = next(
        (s for s in stages if isinstance(s, dict) and s.get("id") == RELEASE),
        None,
    )
    if release is None:
        return [f"lifecycle/stages.yaml: the '{RELEASE}' stage is missing — it is not optional"]

    gate = release.get("gate")
    if not isinstance(gate, dict):
        problems.append(f"{where}: gate is not a mapping, so its blocking status cannot be trusted")
    elif gate.get("blocking") is not True:
        problems.append(
            f"{where}: gate.blocking is {gate.get('blocking')!r}, must be true — "
            "an advisory release gate is not a release decision"
        )

    decision = release.get("human_decision")
    if not isinstance(decision, dict):
        problems.append(
            f"{where}: human_decision is {decision!r}, must be a mapping with required: true — "
            "the release decision belongs to a human"
        )
    elif decision.get("required") is not True:
        problems.append(
            f"{where}: human_decision.required is {decision.get('required')!r}, must be true — "
            "the release decision belongs to a human"
        )

    return problems


def release_config_problems(doc: Any, rel: str) -> list[str]:
    """A project configuration may not bypass the human release decision (ADR-0005).

    Checked independently of config/config.schema.json. If the two ever disagree, that is a
    signal worth having rather than a hole worth missing.
    """
    problems: list[str] = []
    if not isinstance(doc, dict):
        return problems

    stages = doc.get("stages")
    if not isinstance(stages, dict):
        return problems

    if RELEASE not in stages:
        return problems  # Absent is fine: the core's defaults apply, and they are blocking.

    release = stages[RELEASE]
    where = f"{rel}: stages.{RELEASE}"
    if not isinstance(release, dict):
        return [f"{where}: not a mapping"]

    if "enabled" in release and release["enabled"] is not True:
        problems.append(
            f"{where}.enabled is {release['enabled']!r} — the release stage cannot be disabled. "
            "It carries the mandatory human decision to ship (ADR-0005)."
        )

    gate = release.get("gate")
    if isinstance(gate, dict) and "blocking" in gate and gate["blocking"] is not True:
        problems.append(
            f"{where}.gate.blocking is {gate['blocking']!r} — the release gate cannot be advisory. "
            "A non-blocking gate lets a release proceed without the human decision (ADR-0005)."
        )

    return problems


def config_problems(doc: Any, stage_ids: list[str], rel: str, validator: Draft202012Validator) -> list[str]:
    """Problems with one target-repo .delivery/config.yaml. Pure: returns, does not print."""
    problems: list[str] = []

    for err in sorted(validator.iter_errors(doc), key=lambda e: list(e.path)):
        loc = "/".join(str(p) for p in err.path) or "<root>"
        problems.append(f"{rel}: {loc}: {err.message}")

    if isinstance(doc, dict):
        for sid in (doc.get("stages") or {}):
            if sid not in stage_ids:
                problems.append(f"{rel}: stage '{sid}' is not declared in lifecycle/stages.yaml")

    problems.extend(release_config_problems(doc, rel))
    return problems


def evidence_problems(lines: list[str], rel: str, validator: Draft202012Validator) -> list[str]:
    problems: list[str] = []
    seen: set[str] = set()
    for lineno, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            problems.append(f"{rel}:{lineno}: not valid JSON — {exc}")
            continue
        for err in sorted(validator.iter_errors(event), key=lambda e: list(e.path)):
            loc = "/".join(str(p) for p in err.path) or "<root>"
            problems.append(f"{rel}:{lineno}: {loc}: {err.message}")
        eid = event.get("event_id")
        if eid in seen:
            problems.append(f"{rel}:{lineno}: duplicate event_id '{eid}' — the trail is append-only")
        seen.add(eid)
    return problems


def validate_target(target: Path) -> tuple[list[str], Any]:
    """Validate one target repository's `.delivery/config.yaml` (and evidence trail, if any).

    This is what `delivery validate` / `delivery apply` call. It is a thin wrapper around the
    same pure checks the fixture suite runs — `stages_problems`, `config_problems` (which
    folds in `release_config_problems`), and `evidence_problems` — so a real target repo and
    the fixtures in this repository are held to exactly one set of rules (ADR-0001). Nothing
    here re-derives a judgement `config_problems` et al. already make.

    Returns `(problems, config_doc)`. `config_doc` is `None` if the config could not be read
    at all (missing file, bad YAML) — callers must check `problems` before trusting it.
    """
    problems: list[str] = []

    stages_doc = yaml.safe_load((ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))
    problems.extend(stages_problems(stages_doc))  # the core's own contract must still hold
    stage_ids = [
        s.get("id")
        for s in (stages_doc.get("stages") or [])
        if isinstance(s, dict)
    ]

    config_path = target / ".delivery" / "config.yaml"
    rel = str(config_path)
    if not config_path.is_file():
        return problems + [f"{rel}: not found"], None

    try:
        doc = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        return problems + [f"{rel}: not valid YAML — {exc}"], None

    config_validator = load_schema("config/config.schema.json")
    problems.extend(config_problems(doc, stage_ids, rel, config_validator))

    trail_path = target / ".delivery" / "evidence" / "trail.jsonl"
    if trail_path.is_file():
        event_validator = load_schema("evidence/schema/event.schema.json")
        lines = trail_path.read_text(encoding="utf-8").splitlines()
        problems.extend(evidence_problems(lines, str(trail_path), event_validator))

    return problems, doc


def main() -> int:
    errors: list[str] = []
    checks = 0

    stages_doc = yaml.safe_load((ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))
    errors.extend(stages_problems(stages_doc))
    checks += 1
    stage_ids = [
        s.get("id")
        for s in (stages_doc.get("stages") or [])
        if isinstance(s, dict)
    ]

    config_validator = load_schema("config/config.schema.json")
    configs = sorted(ROOT.glob("fixtures/**/config.yaml"))
    if not configs:
        errors.append("no fixture config found under fixtures/ — the config schema is untested")
    for path in configs:
        rel = path.relative_to(ROOT).as_posix()
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        checks += 1
        errors.extend(config_problems(doc, stage_ids, rel, config_validator))

    event_validator = load_schema("evidence/schema/event.schema.json")
    trails = sorted(ROOT.glob("fixtures/**/*.jsonl"))
    if not trails:
        errors.append("no fixture evidence trail found under fixtures/ — the event schema is untested")
    for path in trails:
        rel = path.relative_to(ROOT).as_posix()
        lines = path.read_text(encoding="utf-8").splitlines()
        checks += sum(1 for line in lines if line.strip())
        errors.extend(evidence_problems(lines, rel, event_validator))

    if errors:
        print(f"validate: {len(errors)} problem(s)\n")
        for e in errors:
            print(f"  {e}")
        return 1

    print(f"validate: clean — {checks} check(s) across stages, config and evidence")
    return 0


if __name__ == "__main__":
    sys.exit(main())
