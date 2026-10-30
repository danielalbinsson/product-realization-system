#!/usr/bin/env python3
"""Validate the core's own contracts against their fixtures.

Six things, each of which would otherwise rot silently:

  1. lifecycle/stages.yaml parses, declares the seven stages, and every gate is well formed.
  2. The release stage's human decision is intact in the core — gate blocking, decision
     required (ADR-0005).
  3. Every stage's declared role, outputs, gate spec and human decision are backed by a real
     file: roles/, templates/, gates/, policies/human-decisions.yaml. A lifecycle that
     declares content the core does not have is a lifecycle nothing can run.
  4. Every fixture .delivery/config.yaml satisfies config/config.schema.json, names only
     stage ids that lifecycle/stages.yaml declares, tunes only thresholds some gate
     declares, and does not bypass the release decision (ADR-0005).
  5. Every line of every fixture evidence trail satisfies evidence/schema/event.schema.json.
  6. Every gate-result artifact covers exactly the criteria its gate declares, and its
     `outcome` is the roll-up of its own verdicts (delivery/gates.py) rather than a value
     somebody chose. A gate whose result does not follow from its criteria is not a gate.
     The roll-up is judged under that project's **effective** gate policy — the core's
     `blocking` with its `.delivery/config.yaml` overlaid (`delivery.stages.effective_gate`)
     — because whether a gate blocks is the project's to decide for every gate but `release`
     (ADR-0001, ADR-0005). Judging against the core's value instead rejected the honest
     result: a project that made a gate advisory and truthfully recorded `skipped` was told
     its outcome should have been `blocked`.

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
import re
import sys
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(ROOT))
from delivery.gates import gate_result_problems  # noqa: E402 — the roll-up is computed in one place
from delivery.stages import effective_gate  # noqa: E402 — and so is the policy it rolls up under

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

# How a criterion may be decided. `automated` is a claim that something went and read a
# fact; using it for a judgement is the comfortable lie the gates are built to refuse.
CRITERION_METHODS = {"automated", "agent_judgement", "human_judgement"}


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
        if not gate.get("spec"):
            problems.append(
                f"{where}: gate names no spec — the criteria live in gates/, and an "
                "unfalsifiable gate is not a gate"
            )
        if not gate.get("id"):
            problems.append(f"{where}: gate has no id")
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


def template_for(output_id: str) -> str:
    """The template path backing a declared stage output. `intake.brief` -> intake-brief.md."""
    return f"templates/{output_id.replace('.', '-')}.md"


def gate_spec_problems(sid: str, gate: dict[str, Any], spec: Any, rel: str) -> list[str]:
    """Problems with one gates/*.yaml, judged against the stage that points at it.

    Pure: the caller reads the file. The gate file and `lifecycle/stages.yaml` each hold half
    of the same declaration, so every field they share is checked for agreement here — two
    halves that can drift apart silently are how a gate ends up blocking in one document and
    advisory in the other.
    """
    problems: list[str] = []

    if not isinstance(spec, dict):
        return [f"{rel}: not a mapping"]

    if spec.get("schema_version") != 1:
        problems.append(f"{rel}: schema_version is {spec.get('schema_version')!r}, expected 1")

    for field, declared in (("id", gate.get("id")), ("kind", gate.get("kind")), ("blocking", gate.get("blocking"))):
        if spec.get(field) != declared:
            problems.append(
                f"{rel}: {field} is {spec.get(field)!r} but lifecycle/stages.yaml[{sid}] "
                f"declares {declared!r}"
            )
    if spec.get("stage") != sid:
        problems.append(f"{rel}: stage is {spec.get('stage')!r}, expected {sid!r}")

    criteria = spec.get("criteria")
    if not isinstance(criteria, list) or not criteria:
        return problems + [f"{rel}: declares no criteria — an unfalsifiable gate is not a gate"]

    seen: set[str] = set()
    for n, criterion in enumerate(criteria, 1):
        where = f"{rel}: criteria[{n}]"
        if not isinstance(criterion, dict):
            problems.append(f"{where}: not a mapping")
            continue
        cid = criterion.get("id")
        if not cid:
            problems.append(f"{where}: has no id — criteria are cited as <gate>/<criterion> and need one")
        elif cid in seen:
            problems.append(f"{where}: duplicate criterion id {cid!r} — a verdict could not say which it was")
        else:
            seen.add(cid)
        if not criterion.get("statement"):
            problems.append(f"{where}: has no statement")
        method = criterion.get("method")
        if method not in CRITERION_METHODS:
            problems.append(
                f"{where}: method is {method!r}, expected one of {sorted(CRITERION_METHODS)}"
            )
        if not criterion.get("fails_when"):
            problems.append(
                f"{where}: has no fails_when — a criterion that does not describe its own "
                "failure cannot be evaluated the same way twice"
            )

    for n, knob in enumerate(spec.get("tunable") or [], 1):
        where = f"{rel}: tunable[{n}]"
        if not isinstance(knob, dict):
            problems.append(f"{where}: not a mapping")
            continue
        for field in ("key", "type", "description"):
            if not knob.get(field):
                problems.append(f"{where}: missing '{field}'")
        if "default" not in knob:
            problems.append(f"{where}: no default — a threshold with no default is not optional")

    return problems


def human_decision_problems(stages: list[Any], decisions: Any, rel: str) -> list[str]:
    """Reconcile lifecycle/stages.yaml's decision points with policies/human-decisions.yaml.

    Two lists of required approvals that can drift apart is how a system ends up asking for
    an approval nobody tracks, or tracking one it never asks for (ADR-0006).
    """
    problems: list[str] = []

    if not isinstance(decisions, dict):
        return [f"{rel}: not a mapping"]

    stage_decisions_list = [d for d in (decisions.get("stage_decisions") or []) if isinstance(d, dict)]

    declared = {d.get("id"): d for d in stage_decisions_list}

    # One stage, at most one stage_decision (PRO-15): `delivery/ledger.py` classifies a
    # `human.decision_answered` event by resolving its stage to the one `stage_decisions`
    # entry declared for it, with no way to disambiguate if two claimed the same stage — and
    # `lifecycle/stages.yaml`'s `human_decision` can only ever point at one of them, so the
    # other would silently stop being reachable by anything that asks for it by stage.
    stages_seen: dict[str, list[str]] = {}
    for entry in stage_decisions_list:
        sid = entry.get("stage")
        if isinstance(sid, str):
            stages_seen.setdefault(sid, []).append(entry.get("id"))
    for sid, ids in stages_seen.items():
        if len(ids) > 1:
            problems.append(
                f"{rel}: stage {sid!r} has {len(ids)} stage_decisions entries ({sorted(ids)}) — "
                "a stage may declare at most one, or classification by stage is ambiguous"
            )

    in_lifecycle: set[str] = set()
    for stage in stages:
        if not isinstance(stage, dict):
            continue
        sid = stage.get("id")
        decision = stage.get("human_decision")
        if not isinstance(decision, dict):
            continue  # "none"; release is checked separately and harder (ADR-0005)
        did = decision.get("id")
        in_lifecycle.add(did)
        entry = declared.get(did)
        if entry is None:
            problems.append(
                f"{rel}: lifecycle/stages.yaml[{sid}] requires decision {did!r} with no entry "
                "here — a required approval nobody tracks"
            )
            continue
        if entry.get("stage") != sid:
            problems.append(f"{rel}: {did}.stage is {entry.get('stage')!r}, expected {sid!r}")
        if entry.get("required") != decision.get("required"):
            problems.append(
                f"{rel}: {did}.required is {entry.get('required')!r} but "
                f"lifecycle/stages.yaml[{sid}] declares {decision.get('required')!r}"
            )
        if not entry.get("evidence_pack"):
            problems.append(
                f"{rel}: {did} hands the human no evidence_pack — a decision request without "
                "its pack is rubber-stamped or assembled by hand (ADR-0006)"
            )

    for did in declared:
        if did not in in_lifecycle:
            problems.append(
                f"{rel}: stage_decision {did!r} is not declared by any stage in "
                "lifecycle/stages.yaml — tracked but never asked for"
            )

    if not (decisions.get("intervention_reason") or {}).get("unplanned_categories"):
        problems.append(
            f"{rel}: no unplanned_categories — then every intervention is just a count, which "
            "is the problem ADR-0006 exists to fix"
        )

    return problems


def gate_tunables_by_stage(stages: list[Any], root: Path) -> dict[str, set[str]]:
    """Stage id -> the threshold keys that stage's gate declares. Missing gate file: empty."""
    tunables: dict[str, set[str]] = {}
    for stage in stages:
        if not isinstance(stage, dict):
            continue
        keys: set[str] = set()
        gate = stage.get("gate")
        if isinstance(gate, dict) and gate.get("spec"):
            path = root / str(gate["spec"])
            if path.is_file():
                try:
                    spec = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                except yaml.YAMLError:
                    spec = {}
                for knob in (spec.get("tunable") or []):
                    if isinstance(knob, dict) and knob.get("key"):
                        keys.add(knob["key"])
        tunables[stage.get("id")] = keys
    return tunables


def gate_specs_by_id(stages: list[Any], root: Path = ROOT) -> dict[str, Any]:
    """Gate id -> the parsed gates/*.yaml behind it. Missing or unreadable files are skipped.

    `content_problems` is what complains about a gate spec that is absent or malformed; this
    exists so a gate *result* can be judged against the gate it claims to be.
    """
    specs: dict[str, Any] = {}
    for stage in stages:
        if not isinstance(stage, dict):
            continue
        gate = stage.get("gate")
        if not isinstance(gate, dict) or not gate.get("spec"):
            continue
        path = root / str(gate["spec"])
        if not path.is_file():
            continue
        try:
            spec = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError:
            continue
        if isinstance(spec, dict) and spec.get("id"):
            specs[spec["id"]] = spec
    return specs


def effective_blocking_by_gate(
    core_stages: list[Any], project_stages_cfg: Any
) -> dict[str, bool]:
    """Gate id -> whether that gate blocks *in this project*, config overlaid on the core.

    Computed by `delivery.stages.effective_gate`, which is also what
    `.delivery/generated/stages.resolved.yaml` and `delivery status` show, so a gate result
    is judged against the same policy the project is told it runs. The release clamp lives
    in that function, so the release gate resolves blocking here even if a config somehow
    reached this point saying otherwise (ADR-0005).

    Malformed stages are skipped rather than raised on: `stages_problems` has already
    reported them and a crash would replace that report with a traceback.
    """
    cfg = project_stages_cfg if isinstance(project_stages_cfg, dict) else {}
    blocking: dict[str, bool] = {}
    for stage in core_stages:
        if not isinstance(stage, dict) or not isinstance(stage.get("gate"), dict):
            continue
        gid = stage["gate"].get("id")
        if not gid:
            continue
        override = cfg.get(stage.get("id"))
        value = effective_gate(stage, override if isinstance(override, dict) else {}).get("blocking")
        if isinstance(value, bool):
            blocking[gid] = value
    return blocking


def gate_results_problems(
    results_dir: Path,
    specs: dict[str, Any],
    validator: Draft202012Validator,
    rel_base: str,
    blocking: dict[str, bool] | None = None,
) -> tuple[list[str], int]:
    """Validate every gate-result artifact under `artifacts/gates/`. Returns (problems, count).

    Shape first, against `gates/gate-result.schema.json`; then the things the schema cannot
    see, in `delivery.gates.gate_result_problems` — criterion coverage, and whether `outcome`
    is the roll-up of the result's own verdicts. A missing directory is not a problem: a
    project that has not evaluated a gate yet has nothing to be wrong about.

    `blocking` is `effective_blocking_by_gate` for the project these results belong to. A
    gate id absent from it falls back to the gate file's own value, which is right for a
    project that overrode nothing and is the only sane answer when there is no config.
    """
    problems: list[str] = []
    count = 0

    if not results_dir.is_dir():
        return problems, count

    for path in sorted(results_dir.glob("*.json")):
        count += 1
        rel = f"{rel_base}/{path.name}"
        try:
            result = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problems.append(f"{rel}: not valid JSON — {exc}")
            continue
        shape = [
            f"{rel}: {'/'.join(str(p) for p in e.path) or '(root)'}: {e.message}"
            for e in sorted(validator.iter_errors(result), key=lambda e: list(e.path))
        ]
        if shape:
            problems.extend(shape)
            continue  # the roll-up check reads fields the schema just said are wrong
        spec = specs.get(result.get("gate"))
        if spec is None:
            problems.append(
                f"{rel}: gate {result.get('gate')!r} is not declared by any stage — a result "
                "for a gate that does not exist records an evaluation that never happened"
            )
            continue
        problems.extend(
            gate_result_problems(result, spec, rel, (blocking or {}).get(result.get("gate")))
        )

    return problems, count


def content_problems(stages: list[Any], root: Path = ROOT) -> list[str]:
    """Every stage's declared role, outputs, gate spec and decision are backed by a file.

    This is the check that stops `lifecycle/stages.yaml` from naming content the core does
    not have. Before `roles/`, `templates/` and `gates/` existed, all seven stages named a
    role prompt that was not there and the document validated clean.
    """
    problems: list[str] = []

    for stage in stages:
        if not isinstance(stage, dict):
            continue
        sid = stage.get("id")
        where = f"lifecycle/stages.yaml[{sid}]"

        role = stage.get("role")
        if role and not (root / f"roles/{role}.md").is_file():
            problems.append(f"{where}: role {role!r} has no prompt at roles/{role}.md")

        for output in stage.get("outputs") or []:
            rel = template_for(output)
            if not (root / rel).is_file():
                problems.append(f"{where}: output {output!r} has no template at {rel}")

        gate = stage.get("gate")
        if not isinstance(gate, dict) or not gate.get("spec"):
            continue  # stages_problems already said so
        rel = str(gate["spec"])
        path = root / rel
        if not path.is_file():
            problems.append(f"{where}: gate spec {rel} does not exist")
            continue
        if path.stem != gate.get("id"):
            problems.append(f"{rel}: filename does not match gate id {gate.get('id')!r}")
        try:
            spec = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            problems.append(f"{rel}: not valid YAML — {exc}")
            continue
        problems.extend(gate_spec_problems(sid, gate, spec, rel))

    decisions_rel = "policies/human-decisions.yaml"
    decisions_path = root / decisions_rel
    if not decisions_path.is_file():
        problems.append(f"{decisions_rel}: not found — the decision points are undeclared (ADR-0006)")
    else:
        try:
            decisions = yaml.safe_load(decisions_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            problems.append(f"{decisions_rel}: not valid YAML — {exc}")
        else:
            problems.extend(human_decision_problems(stages, decisions, decisions_rel))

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


def config_problems(
    doc: Any,
    stage_ids: list[str],
    rel: str,
    validator: Draft202012Validator,
    gate_tunables: dict[str, set[str]] | None = None,
) -> list[str]:
    """Problems with one target-repo .delivery/config.yaml. Pure: returns, does not print.

    `gate_tunables` maps a stage id to the threshold keys its gate declares. Passing it
    turns `gate.thresholds` from a free-form map into a checked one: before `gates/`
    existed, a project could tune a knob connected to nothing and get no warning, which is
    configuration that silently does not work. Omit it and the check is skipped.
    """
    problems: list[str] = []

    for err in sorted(validator.iter_errors(doc), key=lambda e: list(e.path)):
        loc = "/".join(str(p) for p in err.path) or "<root>"
        problems.append(f"{rel}: {loc}: {err.message}")

    if isinstance(doc, dict):
        for sid, stage_cfg in (doc.get("stages") or {}).items():
            if sid not in stage_ids:
                problems.append(f"{rel}: stage '{sid}' is not declared in lifecycle/stages.yaml")
                continue
            if gate_tunables is None or not isinstance(stage_cfg, dict):
                continue
            gate_cfg = stage_cfg.get("gate")
            if not isinstance(gate_cfg, dict):
                continue
            allowed = gate_tunables.get(sid, set())
            for key in (gate_cfg.get("thresholds") or {}):
                if key not in allowed:
                    declared = ", ".join(sorted(allowed)) or "none"
                    problems.append(
                        f"{rel}: stages.{sid}.gate.thresholds.{key} is not declared tunable by "
                        f"that stage's gate (declares: {declared}) — a threshold no gate reads "
                        "is configuration that does nothing"
                    )

    problems.extend(release_config_problems(doc, rel))
    return problems


_RFC3339_RE = re.compile(
    r"^(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})"
    r"[Tt](?P<hour>\d{2}):(?P<minute>\d{2}):(?P<second>\d{2})(?:\.\d+)?"
    r"(?P<offset>[Zz]|[+-]\d{2}:\d{2})$"
)


def is_rfc3339(value: str) -> bool:
    """True if `value` is an RFC 3339 date-time — what the event schema's `at` field claims.

    The schema declares `"format": "date-time"`, but `Draft202012Validator` treats `format` as
    annotation-only unless given a `FormatChecker`, so a garbage string passes shape validation
    silently. Pulling in `rfc3339-validator` for this one field is not worth a third pinned
    dependency (the core has exactly two); this is the whole of the date-time production: a
    calendar date, a literal 'T', a time, an optional fraction, and 'Z' or a numeric offset.
    """
    match = _RFC3339_RE.match(value)
    if not match:
        return False
    year, month, day, hour, minute, second = (
        int(match.group(g)) for g in ("year", "month", "day", "hour", "minute", "second")
    )
    if not (1 <= month <= 12 and hour <= 23 and minute <= 59 and second <= 60):
        return False
    try:
        datetime(year, month, day)
    except ValueError:
        return False
    offset = match.group("offset")
    if offset not in ("Z", "z"):
        off_hour, off_minute = (int(p) for p in offset[1:].split(":"))
        if off_hour > 23 or off_minute > 59:
            return False
    return True


@lru_cache(maxsize=1)
def _known_gate_ids() -> frozenset[str]:
    """Every gate id the core's own `lifecycle/stages.yaml` declares, via `gate_specs_by_id`.

    Cached: `evidence_problems` runs once per line of every trail it validates, and the core's
    own lifecycle does not change within a single run of this process.
    """
    stages_doc = yaml.safe_load((ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))
    return frozenset(gate_specs_by_id(stages_doc.get("stages") or [], ROOT).keys())


# Event types whose whole purpose is naming a stage. The schema's `allOf` requires `stage` for
# gate.evaluated, human.intervened and rework.started, but not for these two — an oversight,
# not a deliberate gap. The M0 schema is a compatibility surface (ADR-0003), so tightening
# `required` there needs a version bump; enforcing it here instead carries no such promise.
_STAGE_REQUIRED_TYPES = {"stage.entered", "stage.exited"}

# Event types that only mean something once the stage they name has been entered at some
# point in the trail. Deliberately *not* "currently open, in this run": a stage execution is
# not one agent run. The schema's `run` groups "events produced by one agent run or CI job" —
# it says nothing about a stage's lifetime, and a stage commonly outlives it: a CI job that
# re-runs picks the stage back up under a new `run`, a gate is evaluated by the system after
# the agent run that did the work has ended, and the standard failure handoff is
# `stage.entered` -> `stage.exited(outcome: fail)` -> `rework.started` — the last event
# recorded *after* the stage has already closed, naming the stage the rework targets. Requiring
# these to fall inside a still-open, same-run window would reject that documented sequence and
# every multi-run stage; requiring only that the stage was entered *at some point* still catches
# what referential integrity exists to catch: a gate, intervention or rework recorded against a
# stage the trail never shows entering at all.
_REQUIRES_PRIOR_ENTRY = {
    "gate.evaluated",
    "human.intervened",
    "rework.started",
    # Both carry `stage` optionally — the check below only fires when one is present — but a
    # decision that names a stage the trail never entered is the same referential hole.
    "human.decision_requested",
    "human.decision_answered",
}


def evidence_problems(lines: list[str], rel: str, validator: Draft202012Validator) -> list[str]:
    problems: list[str] = []
    seen: set[str] = set()
    # Per-stage, not per-(run, stage): a stage execution is identified by the stage itself, and
    # more than one run can contribute events to it. `stage_open` is True while a stage has been
    # entered and not yet exited by *any* run — a second stage.entered before the first exits,
    # or a stage.exited with nothing open to close, is not legal regardless of which run either
    # side names. `stage_entered` records every stage that has ever been entered at all, open or
    # since closed, which is what `_REQUIRES_PRIOR_ENTRY` events are checked against.
    stage_open: dict[str, bool] = {}
    stage_entered: set[str] = set()
    # Human decisions are two events correlated by `decision.id` (ADR-0002). The asymmetry is
    # deliberate and mirrors stage.entered/exited: requested-and-never-answered is legal — it
    # is a decision a human has not got to yet — while answered-without-requested is not, and
    # a second answer for the same decision is the double-count the port's own guard exists to
    # prevent. Checking it here as well means a trail assembled by hand, or by a future
    # adapter that skips the port, cannot carry the defect the port refuses to emit.
    decision_options: dict[str, list[str]] = {}
    decision_answered: set[str] = set()
    # One decision *attempt* opens exactly one decision (ADR-0002 amendment, PRO-18).
    # `decision.request_key` is the attempt's identity and `decision.id` is the platform's
    # identity for what that attempt created, so two requested events sharing a key while
    # naming different ids mean a retry opened a second decision instead of reusing the
    # first — the duplicate the port's trail check exists to prevent, and the one that
    # silently doubles the human-decision count. The mirror-image error, one id reached by two
    # different keys, is already caught by the id-uniqueness rule below.
    decision_request_keys: dict[str, str] = {}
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

        at = event.get("at")
        if isinstance(at, str) and not is_rfc3339(at):
            problems.append(f"{rel}:{lineno}: at: {at!r} is not an RFC 3339 timestamp")

        etype = event.get("type")
        stage = event.get("stage")

        if etype in _STAGE_REQUIRED_TYPES and not isinstance(stage, str):
            problems.append(f"{rel}:{lineno}: '{etype}' has no 'stage' — the schema does not "
                             "require one here, but a stage.entered/exited that names no stage "
                             "names nothing")

        if etype == "gate.evaluated":
            gate = event.get("gate")
            if isinstance(gate, str) and gate not in _known_gate_ids():
                problems.append(
                    f"{rel}:{lineno}: gate.evaluated names gate {gate!r}, which no stage in "
                    "lifecycle/stages.yaml declares"
                )

        if etype in {"human.decision_requested", "human.decision_answered"}:
            decision = event.get("decision") or {}
            decision_id = decision.get("id")
            if isinstance(decision_id, str):
                if etype == "human.decision_requested":
                    if decision_id in decision_options:
                        problems.append(
                            f"{rel}:{lineno}: human.decision_requested reuses decision id "
                            f"{decision_id!r} — ids correlate the two halves and must be unique"
                        )
                    decision_options[decision_id] = [str(o) for o in (decision.get("options") or [])]
                    request_key = decision.get("request_key")
                    if isinstance(request_key, str):
                        opened_as = decision_request_keys.get(request_key)
                        if opened_as is not None and opened_as != decision_id:
                            problems.append(
                                f"{rel}:{lineno}: request_key {request_key!r} opened decision "
                                f"{decision_id!r} after already opening {opened_as!r} — one "
                                "attempt must reuse its decision, and a genuinely new attempt "
                                "needs a new key (ADR-0002, PRO-18)"
                            )
                        decision_request_keys.setdefault(request_key, decision_id)
                else:
                    if decision_id not in decision_options:
                        problems.append(
                            f"{rel}:{lineno}: human.decision_answered for decision "
                            f"{decision_id!r} has no prior human.decision_requested"
                        )
                    elif decision_id in decision_answered:
                        problems.append(
                            f"{rel}:{lineno}: decision {decision_id!r} is answered twice — the "
                            "human-intervention count would double-count it"
                        )
                    answered_key = decision.get("request_key")
                    if isinstance(answered_key, str):
                        opened_as = decision_request_keys.get(answered_key)
                        if opened_as is not None and opened_as != decision_id:
                            problems.append(
                                f"{rel}:{lineno}: human.decision_answered for decision "
                                f"{decision_id!r} carries request_key {answered_key!r}, which "
                                f"opened decision {opened_as!r} — an answer must name the "
                                "attempt it answers"
                            )
                    selected = decision.get("selected_option_id")
                    offered = decision_options.get(decision_id, [])
                    if offered and isinstance(selected, str) and selected not in offered:
                        problems.append(
                            f"{rel}:{lineno}: decision {decision_id!r} was answered "
                            f"{selected!r}, which was not among the options offered {offered}"
                        )
                    decision_answered.add(decision_id)

        if isinstance(stage, str):
            if etype == "stage.entered":
                if stage_open.get(stage):
                    problems.append(
                        f"{rel}:{lineno}: stage.entered for {stage!r} with no stage.exited "
                        "since the previous stage.entered for that stage"
                    )
                stage_open[stage] = True
                stage_entered.add(stage)
            elif etype == "stage.exited":
                if not stage_open.get(stage):
                    problems.append(
                        f"{rel}:{lineno}: stage.exited for {stage!r} has no open stage.entered "
                        "to close"
                    )
                stage_open[stage] = False
            elif etype in _REQUIRES_PRIOR_ENTRY:
                if stage not in stage_entered:
                    problems.append(
                        f"{rel}:{lineno}: {etype} for stage {stage!r} has no prior "
                        "stage.entered anywhere in the trail"
                    )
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
    core_stages = stages_doc.get("stages") or []
    problems.extend(content_problems(core_stages))  # ...and the content it declares must exist
    stage_ids = [s.get("id") for s in core_stages if isinstance(s, dict)]

    config_path = target / ".delivery" / "config.yaml"
    rel = str(config_path)
    if not config_path.is_file():
        return problems + [f"{rel}: not found"], None

    try:
        doc = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        return problems + [f"{rel}: not valid YAML — {exc}"], None

    config_validator = load_schema("config/config.schema.json")
    problems.extend(
        config_problems(doc, stage_ids, rel, config_validator, gate_tunables_by_stage(core_stages, ROOT))
    )

    trail_path = target / ".delivery" / "evidence" / "trail.jsonl"
    if trail_path.is_file():
        event_validator = load_schema("evidence/schema/event.schema.json")
        lines = trail_path.read_text(encoding="utf-8").splitlines()
        problems.extend(evidence_problems(lines, str(trail_path), event_validator))

    results_dir = target / ".delivery" / "artifacts" / "gates"
    gate_problems, _ = gate_results_problems(
        results_dir,
        gate_specs_by_id(core_stages, ROOT),
        load_schema("gates/gate-result.schema.json"),
        str(results_dir),
        # This target's own gate policy, not the core's. A project may make any gate but
        # `release` advisory, and a result it records has to be judged under the policy it
        # actually ran — otherwise the honest result is the one that fails validation.
        effective_blocking_by_gate(core_stages, doc.get("stages") if isinstance(doc, dict) else None),
    )
    problems.extend(gate_problems)

    return problems, doc


def main() -> int:
    errors: list[str] = []
    checks = 0

    stages_doc = yaml.safe_load((ROOT / "lifecycle/stages.yaml").read_text(encoding="utf-8"))
    errors.extend(stages_problems(stages_doc))
    checks += 1
    core_stages = stages_doc.get("stages") or []
    stage_ids = [s.get("id") for s in core_stages if isinstance(s, dict)]

    errors.extend(content_problems(core_stages))
    checks += 1

    gate_result_validator = load_schema("gates/gate-result.schema.json")
    checks += 1

    specs = gate_specs_by_id(core_stages, ROOT)
    results_dirs = sorted(p for p in ROOT.glob("fixtures/*/artifacts/gates") if p.is_dir())
    if not results_dirs:
        errors.append(
            "no fixture gate results under fixtures/*/artifacts/gates — the roll-up rule and "
            "the gate-result schema are untested"
        )
    advisory_overrides = 0
    for results_dir in results_dirs:
        rel_base = results_dir.relative_to(ROOT).as_posix()
        # Each fixture's results are judged under that fixture's own config, the same way
        # `validate_target` judges a real repository's.
        fixture_cfg = results_dir.parent.parent / "config.yaml"
        stages_cfg = None
        if fixture_cfg.is_file():
            fixture_doc = yaml.safe_load(fixture_cfg.read_text(encoding="utf-8"))
            if isinstance(fixture_doc, dict):
                stages_cfg = fixture_doc.get("stages")
        blocking = effective_blocking_by_gate(core_stages, stages_cfg)
        advisory_overrides += sum(
            1
            for s in core_stages
            if isinstance(s, dict)
            and isinstance(s.get("gate"), dict)
            and blocking.get(s["gate"].get("id")) is False
            and s["gate"].get("blocking") is True
        )
        found, seen = gate_results_problems(
            results_dir, specs, gate_result_validator, rel_base, blocking
        )
        errors.extend(found)
        checks += seen

    if not advisory_overrides:
        errors.append(
            "no fixture makes a core-blocking gate advisory — then gate results have only "
            "ever been judged against the core's policy, which is the bug this check exists "
            "to keep fixed"
        )

    gate_tunables = gate_tunables_by_stage(core_stages, ROOT)
    config_validator = load_schema("config/config.schema.json")
    configs = sorted(ROOT.glob("fixtures/**/config.yaml"))
    if not configs:
        errors.append("no fixture config found under fixtures/ — the config schema is untested")
    for path in configs:
        rel = path.relative_to(ROOT).as_posix()
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        checks += 1
        errors.extend(config_problems(doc, stage_ids, rel, config_validator, gate_tunables))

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

    print(
        f"validate: clean — {checks} check(s) across stages, content, config, evidence "
        "and gate results"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
