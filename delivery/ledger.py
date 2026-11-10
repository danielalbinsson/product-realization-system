"""`delivery ledger` — the derived process ledger (ADR-0003).

The evidence trail is the single source of truth for process measurement; this module is
the one place that reads it back. It never writes to the trail (that is `delivery/evidence.py`,
used by `apply`) and it never guesses at a number it cannot derive — a measurement component's
worst failure mode is emitting a number that reads as signal and isn't, so every "cannot
compute this" case renders as an explicit absence, never a zero standing in for one.

Two layers of defence against a bad trail, deliberately independent:

  1. `read_trail` validates every line against `evidence/schema/event.schema.json` (plus a
     parseable `at` timestamp, which the schema's `format: date-time` does not actually
     enforce without an optional dependency this core does not install — see the PR
     description). A line that fails either check is reported, excluded from measures, and
     the rest of the trail is still processed. Duplicate `event_id`s are reported and only
     the first occurrence counts, since the trail is append-only and a duplicate is
     corruption, not a second event.
  2. `compute` itself never trusts `stage` or `type` even on events that passed schema
     validation: a `type` this core does not recognise, or a `stage` missing or outside the
     known order, is counted under `forward_compatibility` rather than raised or silently
     dropped. This is what lets the same generator run, unmodified, against a trail written by
     a later core version with new event types (M2's two-trails-in requirement) without
     crashing or quietly under-reporting.

`build_report` produces one JSON-shaped dict; `render_markdown` and `render_json` are both
pure renderings of that dict, not separate computations, so the two output formats cannot
drift apart. `generated_at` is always a parameter, never `datetime.now()` read internally, so
output is byte-identical across runs for the same trail (callers needing a real timestamp
pass one in).
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

CORE_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CORE_ROOT / "tools"))
from validate import is_rfc3339, load_schema  # noqa: E402 — reuse the core's own validation

LEDGER_SCHEMA_VERSION = 1

KNOWN_EVENT_TYPES = frozenset(
    {
        "stage.entered",
        "stage.exited",
        "gate.evaluated",
        "human.intervened",
        "human.decision_requested",
        "human.decision_answered",
        "rework.started",
        "cost.sampled",
        "artifact.produced",
        "release.published",
        "core.override_used",
        "core.generated_file_overwritten",
    }
)

CAVEAT = (
    "Measured process data from disposable validation projects is real but synthetic "
    "(ADR-0003): it shows the shape of the loop and where humans get pulled in, not what a "
    "client engagement costs."
)


def stage_order() -> list[str]:
    """The canonical stage order, read from the evidence schema's own `stage` enum.

    Reading it from the schema rather than hardcoding it means a future schema version that
    adds a stage extends this ledger's ordering (and therefore its defect-escape weighting)
    automatically, with no code change here.
    """
    schema = json.loads((CORE_ROOT / "evidence/schema/event.schema.json").read_text(encoding="utf-8"))
    return list(schema["properties"]["stage"]["enum"])


def load_human_decisions_policy() -> dict[str, Any]:
    """Read `policies/human-decisions.yaml`, the machine-readable half of ADR-0006.

    `policies/` is not an override-able core directory (`delivery/overrides.py`), so this is
    always the one taxonomy in force. The ledger reads the unplanned-category list and its
    order from here rather than hardcoding it — a category added to this file must reach the
    ledger with no code change, or the two will disagree the way PR #6 already did once.
    """
    path = CORE_ROOT / "policies/human-decisions.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _decision_ids(policy: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    for key in ("stage_decisions", "policy_decisions"):
        for entry in policy.get(key) or []:
            if isinstance(entry, dict) and entry.get("id"):
                ids.add(entry["id"])
    return ids


def _consultation_ids(policy: dict[str, Any]) -> set[str]:
    return {
        entry["id"]
        for entry in (policy.get("optional_consultations") or [])
        if isinstance(entry, dict) and entry.get("id")
    }


def _unplanned_categories(policy: dict[str, Any]) -> list[dict[str, Any]]:
    """The unplanned-category taxonomy, in the order `policies/human-decisions.yaml` declares
    it — already priority order per that file's own comment, so nothing here re-sorts it."""
    categories = (policy.get("intervention_reason") or {}).get("unplanned_categories") or []
    return [c for c in categories if isinstance(c, dict) and c.get("id")]


_REASON_PREFIX_RE = re.compile(r"^(decision|consult|unplanned):(.+)$")


def classify_intervention_reason(reason: Any, policy: dict[str, Any]) -> dict[str, Any]:
    """Classify one `human.intervened.reason` by its ADR-0006 prefix. Returns one of:

      - `{"class": "planned", "id": <stage_decisions/policy_decisions id>}`
      - `{"class": "expected", "id": <optional_consultations id>}`
      - `{"class": "unplanned", "category": <unplanned_categories id>}` — includes
        `"uncategorised"`, which a reason with no recognised prefix also maps to.
      - `{"class": "invalid_code", "kind": "decision"|"consult"|"unplanned", "attempted": <id>}`
        — the prefix names a classification keyword, but an id the policy file does not
        declare. Per §4 rule 3 this is worse than no code at all, so it is never folded into
        `uncategorised`: that would make an approval under a wrong code look no different from
        an intervention the system never had a code for.

    Only the prefix — everything before the first em dash — is parsed; the free text after it
    is never inspected (§4 rule 1). A missing, non-string, or unprefixed reason is legal (§4
    rule 2: the trail is append-only, so a convention introduced later cannot be retrofitted)
    and classifies as `unplanned:uncategorised` rather than being rejected — this function
    never raises, matching the rest of this module's treatment of a malformed trail as data to
    report on, not a reason to fail.
    """
    if not isinstance(reason, str) or not reason.strip():
        return {"class": "unplanned", "category": "uncategorised"}

    prefix = reason.split("—", 1)[0].strip()
    match = _REASON_PREFIX_RE.match(prefix)
    if not match:
        return {"class": "unplanned", "category": "uncategorised"}

    kind, ident = match.group(1), match.group(2).strip()
    if kind == "decision":
        if ident in _decision_ids(policy):
            return {"class": "planned", "id": ident}
        return {"class": "invalid_code", "kind": "decision", "attempted": ident}
    if kind == "consult":
        if ident in _consultation_ids(policy):
            return {"class": "expected", "id": ident}
        return {"class": "invalid_code", "kind": "consult", "attempted": ident}
    # kind == "unplanned"
    category_ids = {c["id"] for c in _unplanned_categories(policy)}
    if ident in category_ids:
        return {"class": "unplanned", "category": ident}
    return {"class": "invalid_code", "kind": "unplanned", "attempted": ident}


def _stage_decision_reason_code(stage: Any, policy: dict[str, Any]) -> str | None:
    """The `stage_decisions` entry's `reason_code` for one stage, or None if no entry
    declares it (or the entry declares one with no usable `reason_code`).

    `tools/validate.py`'s `human_decision_problems` rejects a policy file in which two
    `stage_decisions` entries name the same `stage` (PRO-15), so as long as that check is
    green, at most one entry can match and "first match" below is never a real choice.
    """
    if not isinstance(stage, str) or not stage.strip():
        return None
    for entry in policy.get("stage_decisions") or []:
        if isinstance(entry, dict) and entry.get("stage") == stage:
            code = entry.get("reason_code")
            return code if isinstance(code, str) and code.strip() else None
    return None


def classify_decision(stage: Any, policy: dict[str, Any]) -> dict[str, Any]:
    """Classify one `human.decision_answered` event by the stage its decision was opened in,
    never by its free-text `reason` (PRO-15).

    `human.intervened.reason` is written by the person or agent recording the intervention
    and is free text carrying an ADR-0006 prefix by convention only.
    `human.decision_answered.reason` is different: it is `HumanDecision.reason`, supplied by
    whatever answered the decision through the orchestration port, with no guarantee it
    carries any prefix at all. Classifying it the same way `classify_intervention_reason`
    classifies `human.intervened` would move every decision with an unprefixed answer into
    `unplanned:uncategorised` — exactly the silent undercount this fix exists to close.

    A decision opened via `open_human_decision` at a point `lifecycle/stages.yaml` declares a
    `human_decision` for is `planned` by construction: the system chose to stop there. So this
    resolves the decision's `stage` to the `stage_decisions` entry declared for it and reuses
    `classify_intervention_reason` on that entry's own `reason_code` — the taxonomy is still
    read from `policies/human-decisions.yaml`, never hardcoded here, and the id-validity check
    is not duplicated.

    Returns one of:
      - `{"class": "planned", "id": <stage_decisions id>}`
      - `{"class": "invalid_code", "kind": "decision", "attempted": <stage, or "<missing>">}`
        — the event names a stage (or no stage at all) with no `stage_decisions` entry. Per
        §4 rule 3 this is `invalid_code`, not `unplanned:uncategorised`: a decision event is a
        recognised shape, and one pointing at an undeclared stage looks classified when it
        is not, which is worse than carrying no code at all.

    Never returns `"expected"` or `"unplanned"` — a decision opened through the port is never
    a consultation or a rescue; both of those are `human.intervened`, not this event type.
    """
    reason_code = _stage_decision_reason_code(stage, policy)
    if reason_code is None:
        attempted = stage if isinstance(stage, str) and stage.strip() else "<missing>"
        return {"class": "invalid_code", "kind": "decision", "attempted": attempted}
    return classify_intervention_reason(reason_code, policy)


def parse_at(value: Any) -> datetime | None:
    """Parse an event's `at` field into a UTC datetime, or None if it cannot be trusted.

    The event schema declares `at` as `format: date-time`, but this core's jsonschema
    validators are built without a FormatChecker's optional date-time backend, so a
    schema-valid event can still carry an unparseable `at`. Measures that depend on time
    ordering (lead time, elapsed, "out of order" handling) are the first consumers that
    actually need this to be real, so the parse happens here rather than trusting the schema.
    """
    if not isinstance(value, str) or not is_rfc3339(value):
        return None
    try:
        normalized = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


@dataclass
class LoadResult:
    events: list[dict[str, Any]]
    problems: list[str] = field(default_factory=list)
    total_lines: int = 0
    duplicate_count: int = 0


def read_trail(trail_path: Path) -> LoadResult:
    """Read and validate one `.jsonl` trail. Pure: returns, never prints, never raises on bad
    input — a malformed trail is data to report on, not a reason to crash the one tool whose
    job is to report on it.
    """
    validator = load_schema("evidence/schema/event.schema.json")
    problems: list[str] = []
    seen_ids: set[str] = set()
    duplicate_count = 0
    accepted: list[dict[str, Any]] = []

    lines = trail_path.read_text(encoding="utf-8").splitlines()
    total_lines = 0

    for lineno, line in enumerate(lines, 1):
        if not line.strip():
            continue
        total_lines += 1

        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            problems.append(f"{trail_path}:{lineno}: not valid JSON — {exc}")
            continue

        errors = sorted(validator.iter_errors(event), key=lambda e: list(e.path))
        if errors:
            for err in errors:
                loc = "/".join(str(p) for p in err.path) or "<root>"
                problems.append(f"{trail_path}:{lineno}: {loc}: {err.message}")
            continue

        if "at" in event and parse_at(event["at"]) is None:
            problems.append(f"{trail_path}:{lineno}: 'at' is not a parseable RFC 3339 timestamp: {event['at']!r}")
            continue

        eid = event.get("event_id")
        if eid in seen_ids:
            duplicate_count += 1
            problems.append(
                f"{trail_path}:{lineno}: duplicate event_id {eid!r} — the trail is append-only; "
                "first occurrence kept, this line excluded from measures"
            )
            continue
        seen_ids.add(eid)
        accepted.append(event)

    # Sort by `at` rather than trusting file order: a trail written out of timestamp order
    # (clock skew between agents, concurrent runs) must still pair and measure correctly.
    #
    # Deliberately *not* broken by a secondary key (an earlier version used `event_id`, a
    # random UUID with no causal meaning): Python's sort is stable, so two events sharing an
    # identical `at` — routine for a fast run against an in-memory adapter, where `_now()`'s
    # one-second resolution lets an entire seven-stage trail land in one wall-clock second —
    # keep the relative order they were read from the trail in. That order *is* causal order:
    # every event for one (run, stage) pair is appended by one sequential call chain
    # (`stage_runner.run_stage` writes `stage.entered` before anything that could produce its
    # `stage.exited`), so "first in the file" already means "happened first" whenever the
    # clock cannot tell the two apart. Breaking same-`at` ties by a random id instead sorted
    # exits ahead of their own entries about as often as not, which `compute`'s FIFO pairing
    # then read as an orphan exit plus a stage that never closed — on a real seven-stage
    # `delivery run`, every time.
    accepted.sort(key=lambda e: parse_at(e["at"]))

    return LoadResult(
        events=accepted,
        problems=problems,
        total_lines=total_lines,
        duplicate_count=duplicate_count,
    )


def _empty_stage_dict(order: list[str], make_value) -> dict[str, Any]:
    """Every stage gets a key, even at zero — a trail with no failures at a stage looks the
    same, shape-wise, as a trail that never ran it. Fixing the shape regardless of content is
    what makes M2's project-A-vs-project-B diff mechanical rather than a reconciliation
    exercise."""
    return {sid: make_value() for sid in order}


def compute(events: list[dict[str, Any]], *, order: list[str], policy: dict[str, Any] | None = None) -> dict[str, Any]:
    """Derive every ADR-0003 measure from an already-deduplicated, schema-valid, time-sorted
    event list. Pure: no filesystem, no printing. Never raises on an event this core does not
    recognise — `forward_compatibility` counts those instead, so a future event type or stage
    is visible rather than either crashing this generator or silently vanishing from it.

    `policy` is `policies/human-decisions.yaml` (ADR-0006), used to classify
    `human.intervened.reason` by its prefix. Defaults to loading the core's own copy so callers
    that only care about the other measures (most of this module's own tests) are not forced to
    load and pass it.
    """
    policy = policy if policy is not None else load_human_decisions_policy()
    order_index = {sid: i + 1 for i, sid in enumerate(order)}  # 1-based: later stage, higher weight
    unrecognized_types = 0
    unrecognized_stages = 0

    # ---- elapsed time, end to end ----
    ats = [parse_at(e["at"]) for e in events]
    if ats:
        elapsed = {
            "first_event_at": events[0]["at"],
            "last_event_at": events[-1]["at"],
            "duration_seconds": (ats[-1] - ats[0]).total_seconds(),
        }
    else:
        elapsed = {"first_event_at": None, "last_event_at": None, "duration_seconds": None}

    # ---- lead time per stage ----
    open_entries: dict[tuple[str, str], list[dict[str, Any]]] = {}
    completed = _empty_stage_dict(order, list)
    incomplete = _empty_stage_dict(order, list)
    orphan_exits = 0

    # ---- rework / human interventions / defect escape accumulators ----
    stage_entered_count = 0
    rework_count = 0
    human_total = 0
    human_by_stage = _empty_stage_dict(order, list)
    planned_by_decision = {did: 0 for did in sorted(_decision_ids(policy))}
    expected_by_consultation = {cid: 0 for cid in sorted(_consultation_ids(policy))}
    unplanned_by_category = {
        c["id"]: {"count": 0, "severity": c.get("severity"), "means": c.get("means")}
        for c in _unplanned_categories(policy)
    }
    invalid_code_items: list[dict[str, Any]] = []
    defect_by_stage = _empty_stage_dict(order, lambda: {"count": 0, "weight": 0, "weighted": 0})
    cost_total = None
    cost_sample_count = 0
    shipped_changes = 0
    override_paths: set[str] = set()

    for e in events:
        etype = e.get("type")
        if etype not in KNOWN_EVENT_TYPES:
            unrecognized_types += 1
            continue

        estage = e.get("stage")
        stage_known = estage in order_index

        if etype == "stage.entered":
            if not stage_known:
                unrecognized_stages += 1
                continue
            stage_entered_count += 1
            key = (e.get("run", ""), estage)
            open_entries.setdefault(key, []).append(e)

        elif etype == "stage.exited":
            if not stage_known:
                unrecognized_stages += 1
                continue
            key = (e.get("run", ""), estage)
            pending = open_entries.get(key)
            if pending:
                entered_evt = pending.pop(0)
                duration = None
                enter_at, exit_at = parse_at(entered_evt["at"]), parse_at(e["at"])
                if enter_at is not None and exit_at is not None:
                    duration = (exit_at - enter_at).total_seconds()
                completed[estage].append(
                    {
                        "run": e.get("run"),
                        "entered_at": entered_evt["at"],
                        "exited_at": e["at"],
                        "duration_seconds": duration,
                    }
                )
            else:
                orphan_exits += 1

        elif etype == "rework.started":
            rework_count += 1

        elif etype == "human.intervened":
            human_total += 1
            if stage_known:
                human_by_stage[estage].append(
                    {"run": e.get("run"), "at": e.get("at"), "reason": e.get("reason")}
                )
            else:
                unrecognized_stages += 1

            classification = classify_intervention_reason(e.get("reason"), policy)
            if classification["class"] == "planned":
                did = classification["id"]
                planned_by_decision[did] = planned_by_decision.get(did, 0) + 1
            elif classification["class"] == "expected":
                cid = classification["id"]
                expected_by_consultation[cid] = expected_by_consultation.get(cid, 0) + 1
            elif classification["class"] == "unplanned":
                cat = unplanned_by_category.setdefault(
                    classification["category"], {"count": 0, "severity": None, "means": None}
                )
                cat["count"] += 1
            elif classification["class"] == "invalid_code":
                invalid_code_items.append(
                    {
                        "run": e.get("run"),
                        "at": e.get("at"),
                        "reason": e.get("reason"),
                        "attempted_kind": classification["kind"],
                        "attempted_id": classification["attempted"],
                    }
                )

        elif etype == "human.decision_answered":
            # `human.decision_requested` (PRO-15) is deliberately not its own branch: a
            # decision pair is one intervention, and it is the *answer* that happened — a
            # request with no matching answer is a decision still pending, not an
            # intervention, and must not move this count (same defect shape ADR-0003's
            # override count had before PRO-9, counted here instead of there).
            decision = e.get("decision") or {}
            decision_stage = estage if estage is not None else decision.get("stage")
            decision_stage_known = decision_stage in order_index

            human_total += 1
            if decision_stage_known:
                human_by_stage[decision_stage].append(
                    {
                        "run": e.get("run"),
                        "at": e.get("at"),
                        "reason": e.get("reason"),
                        # G2 (PRO-59): `human.decision_answered` carries what was decided and
                        # who decided it under `decision`, not under the event's own `reason`
                        # (that field is only ever populated when `HumanDecision.reason` was
                        # set, which `delivery/cli.py`'s `--answer` path never does) — a
                        # renderer that only read `reason` rendered every ordinary approval
                        # or rejection as `None`. Carried here, not computed in
                        # `render_markdown`, for the same reason every other measure in this
                        # module is derived once in `compute` and only ever rendered
                        # afterwards: one place reads the trail's shape.
                        "decision": {
                            "selected_option_id": decision.get("selected_option_id"),
                            "responder": decision.get("responder"),
                        },
                    }
                )
            else:
                unrecognized_stages += 1

            classification = classify_decision(decision_stage, policy)
            if classification["class"] == "planned":
                did = classification["id"]
                planned_by_decision[did] = planned_by_decision.get(did, 0) + 1
            elif classification["class"] == "invalid_code":
                invalid_code_items.append(
                    {
                        "run": e.get("run"),
                        "at": e.get("at"),
                        "reason": e.get("reason"),
                        "attempted_kind": classification["kind"],
                        "attempted_id": classification["attempted"],
                    }
                )

        elif etype == "gate.evaluated":
            if e.get("outcome") == "fail":
                if stage_known:
                    weight = order_index[estage]
                    bucket = defect_by_stage[estage]
                    bucket["count"] += 1
                    bucket["weight"] = weight
                    bucket["weighted"] += weight
                else:
                    unrecognized_stages += 1

        elif etype == "cost.sampled":
            amount = (e.get("cost") or {}).get("amount")
            if isinstance(amount, (int, float)):
                cost_total = (cost_total or 0.0) + amount
                cost_sample_count += 1

        elif etype == "release.published":
            shipped_changes += 1

        elif etype == "core.override_used":
            override = e.get("override")
            if override:
                override_paths.add(override)

    for (run, stage), pending in open_entries.items():
        for entered_evt in pending:
            incomplete[stage].append({"run": run, "entered_at": entered_evt["at"]})

    defect_total = sum(b["count"] for b in defect_by_stage.values())
    defect_weighted_total = sum(b["weighted"] for b in defect_by_stage.values())

    lead_time: dict[str, Any] = {}
    for sid in order:
        durations = [c["duration_seconds"] for c in completed[sid] if c["duration_seconds"] is not None]
        lead_time[sid] = {
            "completed": completed[sid],
            "incomplete": incomplete[sid],
            "mean_duration_seconds": (sum(durations) / len(durations)) if durations else None,
        }

    return {
        "elapsed": elapsed,
        "lead_time_per_stage": lead_time,
        "rework": {
            "started_count": rework_count,
            "stage_entries_count": stage_entered_count,
            "rate": (rework_count / stage_entered_count) if stage_entered_count else None,
        },
        "defect_escape": {
            "failing_gate_count": defect_total,
            "weighted_total": defect_weighted_total,
            "by_stage": defect_by_stage,
        },
        "human_interventions": {
            "total_count": human_total,
            "by_stage": human_by_stage,
            "by_class": {
                "planned": {
                    "count": sum(planned_by_decision.values()),
                    "by_decision": planned_by_decision,
                },
                "expected": {
                    "count": sum(expected_by_consultation.values()),
                    "by_consultation": expected_by_consultation,
                },
                "unplanned": {
                    "count": sum(c["count"] for c in unplanned_by_category.values()),
                    "by_category": unplanned_by_category,
                },
                "invalid_code": {
                    "count": len(invalid_code_items),
                    "items": invalid_code_items,
                },
            },
        },
        "cost": {
            "total_sampled": cost_total,
            "currency": "USD" if cost_sample_count else None,
            "sample_count": cost_sample_count,
            "shipped_changes": shipped_changes,
            "cost_per_shipped_change": (
                (cost_total / shipped_changes) if cost_total is not None and shipped_changes else None
            ),
        },
        "overrides": {
            "distinct_count": len(override_paths),
            "paths": sorted(override_paths),
        },
        "forward_compatibility": {
            "unrecognized_event_types": unrecognized_types,
            "unrecognized_or_missing_stage": unrecognized_stages,
            "orphan_stage_exits": orphan_exits,
        },
    }


def build_report(trail_path: Path, *, generated_at: str) -> dict[str, Any]:
    """Orchestrate `read_trail` + `compute` into the one dict both renderers consume."""
    order = stage_order()
    policy = load_human_decisions_policy()
    loaded = read_trail(trail_path)
    measures = compute(loaded.events, order=order, policy=policy)
    project_keys = sorted({e.get("project") for e in loaded.events if e.get("project")})

    return {
        "schema_version": LEDGER_SCHEMA_VERSION,
        "generated_at": generated_at,
        "trail": str(trail_path),
        "caveat": CAVEAT,
        "project_keys": project_keys,
        "event_count": len(loaded.events),
        "lines_read": loaded.total_lines,
        "duplicate_event_ids": loaded.duplicate_count,
        "problems": loaded.problems,
        **measures,
    }


def render_json(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def _fmt_seconds(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:,.1f}s"


def _fmt_cost(value: float | None) -> str:
    if value is None:
        return "—"
    return f"${value:,.2f}"


#: Human-readable past tense for a decision's `selected_option_id`, for the two option ids
#: `policies/human-decisions.yaml` declares everywhere a stage decision's gate can actually
#: stop a run (`approve`/`reject`, both `approve-measures` and `approve-release`).
#: `approve-measures` also offers `approve-with-changes` — not conjugated here, since
#: inventing a past tense for a compound id risks reading worse than the id itself; it falls
#: through to `_decision_verb`'s own fallback instead.
_DECISION_VERBS = {"approve": "approved", "reject": "rejected"}


def _decision_verb(option_id: Any) -> str:
    if isinstance(option_id, str) and option_id in _DECISION_VERBS:
        return _DECISION_VERBS[option_id]
    return option_id if isinstance(option_id, str) else "(no option recorded)"


def render_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("# Process ledger")
    lines.append("")
    lines.append(f"> {report['caveat']}")
    lines.append("")
    lines.append(f"- Generated at: `{report['generated_at']}`")
    lines.append(f"- Trail: `{report['trail']}`")
    lines.append(f"- Project key(s): {', '.join(report['project_keys']) or '—'}")
    lines.append(f"- Events measured: {report['event_count']} (lines read: {report['lines_read']})")
    lines.append("")

    if report["problems"]:
        lines.append(f"## Problems ({len(report['problems'])})")
        lines.append("")
        lines.append(
            "These lines were excluded from every measure below rather than silently skipped."
        )
        lines.append("")
        for p in report["problems"]:
            lines.append(f"- {p}")
        lines.append("")

    elapsed = report["elapsed"]
    lines.append("## Elapsed time, end to end")
    lines.append("")
    if elapsed["duration_seconds"] is None:
        lines.append("No events to measure.")
    else:
        lines.append(f"- First event: `{elapsed['first_event_at']}`")
        lines.append(f"- Last event: `{elapsed['last_event_at']}`")
        lines.append(f"- Duration: {_fmt_seconds(elapsed['duration_seconds'])}")
    lines.append("")

    lines.append("## Lead time per stage")
    lines.append("")
    lines.append("| Stage | Completed | Mean duration | Incomplete (never exited) |")
    lines.append("|---|---|---|---|")
    for sid, data in report["lead_time_per_stage"].items():
        incomplete_note = (
            ", ".join(f"`{i['run']}` entered `{i['entered_at']}`" for i in data["incomplete"])
            if data["incomplete"]
            else "—"
        )
        lines.append(
            f"| {sid} | {len(data['completed'])} | {_fmt_seconds(data['mean_duration_seconds'])} | {incomplete_note} |"
        )
    lines.append("")

    rework = report["rework"]
    lines.append("## Rework rate")
    lines.append("")
    rate = "—" if rework["rate"] is None else f"{rework['rate']:.1%}"
    lines.append(
        f"- `rework.started`: {rework['started_count']} against {rework['stage_entries_count']} "
        f"stage entries — rate {rate}"
    )
    lines.append("")

    defect = report["defect_escape"]
    lines.append("## Defect escape (gate failures, weighted by how late the stage was)")
    lines.append("")
    lines.append(f"- Failing gates: {defect['failing_gate_count']}, weighted total: {defect['weighted_total']}")
    lines.append("")
    lines.append("| Stage | Failures | Weight | Weighted |")
    lines.append("|---|---|---|---|")
    for sid, b in defect["by_stage"].items():
        lines.append(f"| {sid} | {b['count']} | {b['weight']} | {b['weighted']} |")
    lines.append("")

    human = report["human_interventions"]
    cls = human["by_class"]
    lines.append("## Human interventions — count and location")
    lines.append("")
    lines.append(f"Total: {human['total_count']}")
    lines.append("")
    lines.append(f"- Planned (required decisions): {cls['planned']['count']}")
    lines.append(f"- Expected (optional consultations): {cls['expected']['count']}")
    lines.append(f"- Unplanned: {cls['unplanned']['count']}")
    if cls["invalid_code"]["count"]:
        lines.append(
            f"- **Invalid code** (a recognised prefix naming an id the policy file does not "
            f"declare — worse than unclassified, ADR-0006 §4 rule 3): {cls['invalid_code']['count']}"
        )
    lines.append("")

    if any(cls["planned"]["by_decision"].values()):
        lines.append("### Planned — by decision")
        lines.append("")
        for did, count in cls["planned"]["by_decision"].items():
            if count:
                lines.append(f"- `{did}`: {count}")
        lines.append("")

    if any(cls["expected"]["by_consultation"].values()):
        lines.append("### Expected — by consultation")
        lines.append("")
        for cid, count in cls["expected"]["by_consultation"].items():
            if count:
                lines.append(f"- `{cid}`: {count}")
        lines.append("")

    if cls["unplanned"]["count"]:
        lines.append("### Unplanned — by category, in automation-backlog priority order")
        lines.append("")
        lines.append("| Category | Count | Severity | What it means |")
        lines.append("|---|---|---|---|")
        for cat_id, detail in cls["unplanned"]["by_category"].items():
            if detail["count"]:
                lines.append(f"| {cat_id} | {detail['count']} | {detail['severity']} | {detail['means']} |")
        lines.append("")

    if cls["invalid_code"]["items"]:
        lines.append("### Invalid code — reason names a code the policy file does not declare")
        lines.append("")
        for it in cls["invalid_code"]["items"]:
            lines.append(
                f"- `{it['run']}` at `{it['at']}`: attempted `{it['attempted_kind']}:{it['attempted_id']}` "
                f"— {it['reason']}"
            )
        lines.append("")

    for sid, items in human["by_stage"].items():
        if not items:
            continue
        lines.append(f"**{sid}** ({len(items)}):")
        for it in items:
            decision = it.get("decision")
            if decision is not None:
                # `human.decision_answered` (G2, PRO-59): show what was actually decided and
                # by whom, not the event's own `reason` — see the `decision` field's
                # assembly in `compute` for why that field is usually absent here.
                verb = _decision_verb(decision.get("selected_option_id"))
                responder = decision.get("responder") or "unknown responder"
                detail = f"**{verb}** by `{responder}`"
                if it.get("reason"):
                    detail += f" — {it['reason']}"
            else:
                detail = it["reason"]
            lines.append(f"- `{it['run']}` at `{it['at']}`: {detail}")
        lines.append("")

    cost = report["cost"]
    lines.append("## Cost per shipped change")
    lines.append("")
    if cost["sample_count"] == 0:
        lines.append("No cost samples on this trail — this column is empty, not zero (ADR-0003).")
    else:
        lines.append(f"- Total sampled: {_fmt_cost(cost['total_sampled'])} ({cost['sample_count']} sample(s))")
        lines.append(f"- Shipped changes (`release.published`): {cost['shipped_changes']}")
        lines.append(f"- Cost per shipped change: {_fmt_cost(cost['cost_per_shipped_change'])}")
    lines.append("")

    overrides = report["overrides"]
    lines.append("## Override count")
    lines.append("")
    lines.append(f"- Distinct overrides in use: {overrides['distinct_count']}")
    for p in overrides["paths"]:
        lines.append(f"  - `{p}`")
    lines.append("")

    fc = report["forward_compatibility"]
    if any(fc.values()) or report["duplicate_event_ids"]:
        lines.append("## Forward-compatibility / trail-integrity notes")
        lines.append("")
        if report["duplicate_event_ids"]:
            lines.append(f"- Duplicate `event_id` lines excluded: {report['duplicate_event_ids']}")
        if fc["unrecognized_event_types"]:
            lines.append(f"- Events with an unrecognized `type`: {fc['unrecognized_event_types']}")
        if fc["unrecognized_or_missing_stage"]:
            lines.append(f"- Events with a missing or unrecognized `stage`: {fc['unrecognized_or_missing_stage']}")
        if fc["orphan_stage_exits"]:
            lines.append(f"- `stage.exited` with no matching `stage.entered`: {fc['orphan_stage_exits']}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


TRAIL_REL = Path(".delivery/evidence/trail.jsonl")
OUT_DIR_REL = Path(".delivery/generated")


def run_ledger(target: Path, *, generated_at: str | None = None) -> int:
    """`delivery ledger` — render `.delivery/generated/ledger.{md,json}` from a target
    repository's evidence trail.

    Refuses (exit 1) only when the trail itself is missing — that is an unrecoverable input,
    unlike a malformed line inside an existing trail, which is reported and otherwise does not
    stop the ledger from being produced (see the module docstring)."""
    trail_path = target / TRAIL_REL
    if not trail_path.is_file():
        print(f"ledger: refused — trail not found: {trail_path}")
        return 1

    gen_at = generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    report = build_report(trail_path, generated_at=gen_at)

    out_dir = target / OUT_DIR_REL
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ledger.md").write_text(render_markdown(report), encoding="utf-8")
    (out_dir / "ledger.json").write_text(render_json(report), encoding="utf-8")

    print(
        f"ledger: {report['event_count']} event(s) measured, {len(report['problems'])} problem(s) "
        f"— written to {out_dir}/ledger.md and {out_dir}/ledger.json"
    )
    for p in report["problems"]:
        print(f"  ! {p}")
    return 0
