#!/usr/bin/env python3
"""Prove `delivery ledger` derives correct measures from a good trail — and does not turn a
bad trail into a number that reads as signal and isn't.

Same discipline as tools/test_apply.py and tools/test_negative.py: reject and accept cases
are both mandatory. The one genuine *reject* here is a trail that does not exist; everything
else a bad trail can do (empty, malformed lines, duplicate ids, a dangling stage, out-of-order
timestamps, an event from a future schema version) must still produce a ledger, with the
defect reported rather than hidden — this file is the evidence that it does.

Run: python tools/test_ledger.py
"""

from __future__ import annotations

import json
import random
import shutil
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from delivery import ledger  # noqa: E402

FIXTURE_TRAIL = ROOT / "fixtures" / "minimal-project" / "evidence" / "trail.jsonl"
GENERATED_AT = "2026-11-05T00:00:00Z"

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


def base_event(**overrides: Any) -> dict[str, Any]:
    """A schema-shaped event. Pass a field as None to omit it (e.g. `stage=None` for an event
    type that does not require one), rather than writing a literal JSON null."""
    event = {
        "schema_version": 1,
        "event_id": str(uuid.uuid4()),
        "at": "2026-11-03T09:00:00Z",
        "project": "case",
        "run": "run-0001",
        "type": "stage.entered",
        "stage": "discovery",
    }
    event.update(overrides)
    return {k: v for k, v in event.items() if v is not None}


def write_trail(path: Path, lines: list[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for line in lines:
            if isinstance(line, str):
                f.write(line + "\n")
            else:
                f.write(json.dumps(line) + "\n")


def measures_only(report: dict[str, Any]) -> dict[str, Any]:
    """Strip the fields that legitimately vary between two otherwise-equivalent reports
    (the trail path, generated_at) so two reports can be compared on their measures alone."""
    return {k: v for k, v in report.items() if k not in ("trail", "generated_at")}


# ---------------------------------------------------------------------------
# Reject case: the one input the ledger cannot work around.
# ---------------------------------------------------------------------------


def test_reject_missing_trail(tmp: Path) -> None:
    target = tmp / "missing-trail-target"
    target.mkdir()
    out_dir = target / ".delivery" / "generated"

    rc = ledger.run_ledger(target, generated_at=GENERATED_AT)

    record(rc != 0, "reject: trail does not exist — ledger must refuse", f"got rc={rc}")
    record(not out_dir.exists(), "reject: trail does not exist — nothing must be written", "output directory was created")


# ---------------------------------------------------------------------------
# Accept cases: the ledger must still produce a (correctly flagged) report.
# ---------------------------------------------------------------------------


def test_accept_empty_trail(tmp: Path) -> None:
    trail = tmp / "empty" / "trail.jsonl"
    write_trail(trail, [])

    report = ledger.build_report(trail, generated_at=GENERATED_AT)

    record(report["event_count"] == 0, "accept: empty trail — zero events measured", str(report["event_count"]))
    record(report["problems"] == [], "accept: empty trail — no problems", str(report["problems"]))
    record(report["elapsed"]["duration_seconds"] is None, "accept: empty trail — elapsed duration is absent, not zero")
    record(report["cost"]["total_sampled"] is None, "accept: empty trail — cost is absent, not zero")
    record(report["rework"]["rate"] is None, "accept: empty trail — rework rate is absent, not zero")

    empty_target = tmp / "empty-cli-target"
    write_trail(empty_target / ".delivery" / "evidence" / "trail.jsonl", [])
    rc = ledger.run_ledger(empty_target, generated_at=GENERATED_AT)
    record(rc == 0, "accept: empty trail via CLI — exit 0", f"got rc={rc}")
    record((empty_target / ".delivery" / "generated" / "ledger.json").is_file(), "accept: empty trail via CLI still writes a ledger")


def test_accept_no_cost_samples(tmp: Path) -> None:
    trail = tmp / "no-cost" / "trail.jsonl"
    write_trail(
        trail,
        [
            base_event(event_id="a" * 10, type="stage.entered", stage="discovery", at="2026-11-03T09:00:00Z"),
            base_event(event_id="b" * 10, type="stage.exited", stage="discovery", at="2026-11-03T09:10:00Z"),
        ],
    )
    report = ledger.build_report(trail, generated_at=GENERATED_AT)

    record(report["cost"]["sample_count"] == 0, "accept: no cost samples — sample_count is 0")
    record(report["cost"]["total_sampled"] is None, "accept: no cost samples — total is None (ADR-0003: empty, not zero)")
    record(report["cost"]["currency"] is None, "accept: no cost samples — currency is None")
    record(
        report["cost"]["cost_per_shipped_change"] is None,
        "accept: no cost samples — cost_per_shipped_change is None",
    )
    md = ledger.render_markdown(report)
    record("empty, not zero" in md, "accept: no cost samples — markdown says so explicitly", md)
    record("$0.00" not in md, "accept: no cost samples — markdown never prints a false zero", md)


def test_accept_dangling_stage_is_incomplete_not_zero(tmp: Path) -> None:
    trail = tmp / "dangling" / "trail.jsonl"
    write_trail(
        trail,
        [base_event(event_id="c" * 10, type="stage.entered", stage="architecture", run="run-dead", at="2026-11-03T11:00:00Z")],
    )
    report = ledger.build_report(trail, generated_at=GENERATED_AT)
    arch = report["lead_time_per_stage"]["architecture"]

    record(arch["completed"] == [], "accept: dangling stage — not counted as completed")
    record(len(arch["incomplete"]) == 1, "accept: dangling stage — visible under incomplete", str(arch))
    record(arch["incomplete"][0]["run"] == "run-dead", "accept: dangling stage — incomplete entry names the run")
    record(arch["mean_duration_seconds"] is None, "accept: dangling stage — no duration-0 lie")


def test_accept_events_out_of_timestamp_order(tmp: Path) -> None:
    ordered_lines = [json.loads(l) for l in FIXTURE_TRAIL.read_text(encoding="utf-8").splitlines() if l.strip()]
    ordered_trail = tmp / "ordered" / "trail.jsonl"
    write_trail(ordered_trail, ordered_lines)
    baseline = ledger.build_report(ordered_trail, generated_at=GENERATED_AT)

    shuffled_lines = list(ordered_lines)
    random.Random(1234).shuffle(shuffled_lines)
    shuffled_trail = tmp / "shuffled" / "trail.jsonl"
    write_trail(shuffled_trail, shuffled_lines)
    shuffled = ledger.build_report(shuffled_trail, generated_at=GENERATED_AT)

    record(
        measures_only(baseline) == measures_only(shuffled),
        "accept: events out of timestamp order — measures are identical regardless of file order",
        "reports differ",
    )


def test_accept_same_second_stage_pairs_pair_by_file_order_not_random_id(tmp: Path) -> None:
    """PRO-47 finding 1: a `delivery run` against the fake adapter is fast enough that all
    seven stages' events can land on the identical `at` second. The old sort key —
    `(parse_at(at), event_id)` — broke that tie with a random UUID, which pairs `stage.exited`
    ahead of its own `stage.entered` about as often as not. This builds exactly that collision
    (one timestamp, event ids chosen so the removed UUID tiebreak would have sorted every exit
    before its entry) and asserts all seven stages still come out completed, with zero
    incomplete and zero orphan exits — the read must rely on file (causal) order for the tie,
    not on `event_id`."""
    stage_order = ledger.stage_order()
    same_at = "2026-11-06T09:36:49Z"
    lines: list[dict[str, Any]] = []
    for i, stage in enumerate(stage_order):
        # "a" + index sorts before "z" + index, so an id-based tiebreak would have placed the
        # *exit* (prefixed "a") ahead of its own *entry* (prefixed "z") at the same timestamp.
        # (minLength 8 on event_id, hence the padding.)
        lines.append(
            base_event(
                event_id=f"zzzzzzz{i:02d}", type="stage.entered", stage=stage, run="run-collide", at=same_at
            )
        )
        lines.append(
            base_event(
                event_id=f"aaaaaaa{i:02d}", type="stage.exited", stage=stage, run="run-collide", at=same_at,
                outcome="pass",
            )
        )
    trail = tmp / "same-second" / "trail.jsonl"
    write_trail(trail, lines)

    report = ledger.build_report(trail, generated_at=GENERATED_AT)
    fc = report["forward_compatibility"]
    record(fc["orphan_stage_exits"] == 0, "same-second: no orphan exits", str(fc))
    for stage in stage_order:
        data = report["lead_time_per_stage"][stage]
        record(len(data["completed"]) == 1, f"same-second: {stage} completed once", str(data))
        record(data["incomplete"] == [], f"same-second: {stage} not incomplete", str(data))


def test_reject_naive_timestamp_without_losing_valid_events(tmp: Path) -> None:
    """A mixed trail must report the bad line, not crash while sorting timestamps."""
    trail = tmp / "mixed-timestamps" / "trail.jsonl"
    write_trail(trail, [
        base_event(at="2026-11-03T09:00:00"),
        base_event(at="2026-11-03T09:01:00Z", type="stage.exited", outcome="pass"),
    ])
    loaded = ledger.read_trail(trail)
    record(len(loaded.events) == 1, "reject: timestamp without offset is excluded", str(loaded.events))
    record(
        any("RFC 3339" in problem for problem in loaded.problems),
        "reject: timestamp without offset is reported",
        str(loaded.problems),
    )
    report = ledger.build_report(trail, generated_at=GENERATED_AT)
    record(report["event_count"] == 1, "accept: valid timestamp still measured", str(report["event_count"]))


def test_accept_duplicate_event_id(tmp: Path) -> None:
    dup_id = "dup-id-0001"
    trail = tmp / "dup" / "trail.jsonl"
    write_trail(
        trail,
        [
            base_event(event_id=dup_id, type="cost.sampled", stage=None, at="2026-11-03T09:00:00Z", cost={"amount": 1.0, "currency": "USD"}),
            base_event(event_id=dup_id, type="cost.sampled", stage=None, at="2026-11-03T09:05:00Z", cost={"amount": 99.0, "currency": "USD"}),
        ],
    )
    report = ledger.build_report(trail, generated_at=GENERATED_AT)

    record(report["duplicate_event_ids"] == 1, "accept: duplicate event_id — counted", str(report["duplicate_event_ids"]))
    record(
        any("duplicate event_id" in p for p in report["problems"]),
        "accept: duplicate event_id — reported in problems, not silently skipped",
        str(report["problems"]),
    )
    record(
        report["cost"]["total_sampled"] == 1.0,
        "accept: duplicate event_id — only the first occurrence counts toward measures",
        str(report["cost"]),
    )


def test_accept_line_fails_schema_is_reported_not_skipped(tmp: Path) -> None:
    trail = tmp / "bad-schema" / "trail.jsonl"
    write_trail(
        trail,
        [
            # Valid.
            base_event(event_id="d" * 10, type="stage.entered", stage="discovery", at="2026-11-03T09:00:00Z"),
            # Invalid: human.intervened requires 'reason' and 'stage'.
            base_event(event_id="e" * 10, type="human.intervened", stage="discovery", at="2026-11-03T09:05:00Z"),
            # Valid.
            base_event(event_id="f" * 10, type="stage.exited", stage="discovery", at="2026-11-03T09:10:00Z"),
        ],
    )
    report = ledger.build_report(trail, generated_at=GENERATED_AT)

    record(report["event_count"] == 2, "accept: malformed line — excluded from measures", str(report["event_count"]))
    record(len(report["problems"]) == 1, "accept: malformed line — exactly one problem reported", str(report["problems"]))
    record(
        "reason" in report["problems"][0],
        "accept: malformed line — the reported problem names what failed",
        report["problems"][0],
    )
    record(
        report["lead_time_per_stage"]["discovery"]["completed"][0]["duration_seconds"] == 600.0,
        "accept: malformed line — the surrounding valid lines are still measured correctly",
    )


def test_accept_unknown_type_or_stage_via_schema_gate(tmp: Path) -> None:
    """An event schema-invalid because of an enum violation (unknown `type`, or `stage` outside
    the fixed set) is reported like any other schema failure — the schema gate is what actually
    stops a future-version type or stage from reaching the measures today."""
    trail = tmp / "unknown-enum" / "trail.jsonl"
    write_trail(
        trail,
        [
            base_event(event_id="1" * 10, type="stage.entered", stage="discovery", at="2026-11-03T09:00:00Z"),
            base_event(event_id="2" * 10, type="future.schema.event", at="2026-11-03T09:05:00Z"),
            base_event(event_id="3" * 10, type="stage.entered", stage="future-stage", at="2026-11-03T09:06:00Z"),
        ],
    )
    report = ledger.build_report(trail, generated_at=GENERATED_AT)

    record(report["event_count"] == 1, "accept: unknown type/stage — excluded from measures", str(report["event_count"]))
    record(len(report["problems"]) == 2, "accept: unknown type/stage — both reported", str(report["problems"]))


def test_accept_unknown_type_or_stage_is_handled_defensively_in_compute() -> None:
    """compute() itself must not crash or misattribute an event this core does not recognise —
    the second, independent layer of defence (see delivery/ledger.py's module docstring),
    exercised directly because the schema gate above would otherwise be the only thing ever
    tested, which proves the gate but not the dispatch behind it."""
    order = ledger.stage_order()
    events = [
        {"type": "stage.entered", "stage": "discovery", "run": "run-1", "at": "2026-11-03T09:00:00Z"},
        {"type": "future.schema.event", "stage": "discovery", "run": "run-1", "at": "2026-11-03T09:01:00Z"},
        {"type": "human.intervened", "stage": "future-stage", "run": "run-1", "at": "2026-11-03T09:02:00Z", "reason": "x"},
        {"type": "stage.exited", "stage": "discovery", "run": "run-1", "at": "2026-11-03T09:03:00Z"},
    ]
    try:
        result = ledger.compute(events, order=order)
    except Exception as exc:  # noqa: BLE001 — a crash is the failure this test exists to catch
        record(False, "unit: compute() must not crash on an unrecognized type or stage", f"raised {type(exc).__name__}: {exc}")
        return

    record(True, "unit: compute() tolerates an unrecognized type or stage without raising")
    record(
        result["forward_compatibility"]["unrecognized_event_types"] == 1,
        "unit: compute() counts the unrecognized type",
        str(result["forward_compatibility"]),
    )
    record(
        result["forward_compatibility"]["unrecognized_or_missing_stage"] == 1,
        "unit: compute() counts the unrecognized stage",
        str(result["forward_compatibility"]),
    )
    record(
        result["lead_time_per_stage"]["discovery"]["completed"][0]["duration_seconds"] == 180.0,
        "unit: compute() still measures the surrounding recognized events correctly",
        str(result["lead_time_per_stage"]["discovery"]),
    )


def test_accept_fixture_measures_are_correct() -> None:
    """The richer fixture trail exercises every ADR-0003 measure; these are the hand-verified
    numbers for it. A regression here means a measure silently changed meaning."""
    report = ledger.build_report(FIXTURE_TRAIL, generated_at=GENERATED_AT)

    record(report["event_count"] == 34, "fixture: 34 events measured", str(report["event_count"]))
    record(report["problems"] == [], "fixture: no problems — the fixture is clean", str(report["problems"]))
    record(report["elapsed"]["duration_seconds"] == 94860.0, "fixture: elapsed duration", str(report["elapsed"]))

    lt = report["lead_time_per_stage"]
    record(len(lt["architecture"]["incomplete"]) == 1, "fixture: architecture is incomplete (run died)")
    record(len(lt["verification"]["incomplete"]) == 0, "fixture: verification has no incomplete entry (the failed run closed)")
    record(len(lt["verification"]["completed"]) == 2, "fixture: verification completed twice (the failed run, then the re-run)")
    record(len(lt["implementation"]["completed"]) == 2, "fixture: implementation completed twice (original + rework)")

    record(report["rework"]["started_count"] == 2, "fixture: two rework.started events")
    record(report["rework"]["stage_entries_count"] == 9, "fixture: nine stage.entered events")
    record(abs(report["rework"]["rate"] - (2 / 9)) < 1e-9, "fixture: rework rate is 2/9")

    de = report["defect_escape"]
    record(de["failing_gate_count"] == 2, "fixture: two failing gates")
    record(de["weighted_total"] == 7, "fixture: weighted total is 7 (requirements=2 + verification=5)")

    record(report["human_interventions"]["total_count"] == 3, "fixture: three human interventions")
    record(
        {"requirements", "implementation", "release"}
        == {sid for sid, items in report["human_interventions"]["by_stage"].items() if items},
        "fixture: human interventions located at requirements, implementation, release",
    )

    record(report["cost"]["total_sampled"] == 1.76, "fixture: total cost sampled is 1.76")
    record(report["cost"]["shipped_changes"] == 1, "fixture: one shipped change")
    record(report["cost"]["cost_per_shipped_change"] == 1.76, "fixture: cost per shipped change is 1.76")

    # The fixture carries no core.override_used events — those are exercised by
    # test_apply.py's own override tests, which start from this fixture and assert exact
    # counts of overrides *introduced during apply*. Baking override events into the shared
    # fixture would silently inflate those counts instead of testing the override measure.
    record(report["overrides"]["distinct_count"] == 0, "fixture: no overrides in use")


def test_accept_overrides_distinct_by_path(tmp: Path) -> None:
    """Override count is distinct by `override` path (ADR-0003 / ADR-0001), not a raw count of
    core.override_used events — re-overriding the same file with new content is still one
    override in use, not two."""
    trail = tmp / "overrides" / "trail.jsonl"
    write_trail(
        trail,
        [
            base_event(
                event_id="g" * 10, type="core.override_used", stage=None, at="2026-11-03T15:00:00Z",
                override="roles/implementer.md", artifact={"kind": "override", "path": "roles/implementer.md", "digest": "a" * 64},
            ),
            base_event(
                event_id="h" * 10, type="core.override_used", stage=None, at="2026-11-03T15:01:00Z",
                override="templates/pr-description.md", artifact={"kind": "override", "path": "templates/pr-description.md", "digest": "b" * 64},
            ),
            base_event(
                event_id="i" * 10, type="core.override_used", stage=None, at="2026-11-04T09:00:00Z",
                override="roles/implementer.md", artifact={"kind": "override", "path": "roles/implementer.md", "digest": "c" * 64},
            ),
        ],
    )
    report = ledger.build_report(trail, generated_at=GENERATED_AT)

    record(report["overrides"]["distinct_count"] == 2, "accept: three override events, two distinct paths", str(report["overrides"]))
    record(
        report["overrides"]["paths"] == ["roles/implementer.md", "templates/pr-description.md"],
        "accept: override paths listed, sorted",
        str(report["overrides"]["paths"]),
    )


def test_accept_human_intervention_reason_classification(tmp: Path) -> None:
    """ADR-0006: `human.intervened.reason` starts with a classification prefix, and the ledger
    must count planned, expected and unplanned interventions separately rather than folding
    them into one headline number (PRO-9). This exercises every case §4 names: a planned
    decision code, a consult code, a declared unplanned category, a legal unprefixed reason
    (counts as `unplanned:uncategorised`, not an error), and two reasons that use a recognised
    prefix keyword but name an id the policy file does not declare — which must be flagged as
    `invalid_code`, not quietly merged into `uncategorised` (§4 rule 3: a wrong code is worse
    than no code)."""
    trail = tmp / "human-classification" / "trail.jsonl"
    write_trail(
        trail,
        [
            base_event(
                event_id="p" * 10, type="human.intervened", stage="release", run="run-planned",
                at="2026-11-03T16:00:00Z", reason="decision:approve-release — shipped, rollback exercised first.",
            ),
            base_event(
                event_id="q" * 10, type="human.intervened", stage="architecture", run="run-expected",
                at="2026-11-03T16:01:00Z", reason="consult:architecture-approach — sponsor asked for the managed option.",
            ),
            base_event(
                event_id="r" * 10, type="human.intervened", stage="verification", run="run-unplanned",
                at="2026-11-03T16:02:00Z", reason="unplanned:tooling-failure — CI flaked twice, a human re-ran it.",
            ),
            base_event(
                event_id="s" * 10, type="human.intervened", stage="implementation", run="run-unprefixed",
                at="2026-11-03T16:03:00Z", reason="sponsor just fixed it directly, no idea why it was like that.",
            ),
            base_event(
                event_id="t" * 10, type="human.intervened", stage="release", run="run-bad-decision",
                at="2026-11-03T16:04:00Z", reason="decision:approve-shipping — not a decision this policy file declares.",
            ),
            base_event(
                event_id="u" * 10, type="human.intervened", stage="verification", run="run-bad-category",
                at="2026-11-03T16:05:00Z", reason="unplanned:vibes-were-off — not a category this policy file declares.",
            ),
        ],
    )
    report = ledger.build_report(trail, generated_at=GENERATED_AT)
    cls = report["human_interventions"]["by_class"]

    record(report["human_interventions"]["total_count"] == 6, "human-class: six interventions total")
    record(report["problems"] == [], "human-class: an unprefixed or unrecognised-code reason is not a trail defect")

    record(cls["planned"]["count"] == 1, "human-class: exactly one planned intervention", str(cls["planned"]))
    record(cls["planned"]["by_decision"]["approve-release"] == 1, "human-class: planned attributed to approve-release")

    record(cls["expected"]["count"] == 1, "human-class: exactly one expected intervention", str(cls["expected"]))
    record(
        cls["expected"]["by_consultation"]["architecture-approach"] == 1,
        "human-class: expected attributed to architecture-approach",
    )

    record(cls["unplanned"]["count"] == 2, "human-class: two unplanned (tooling-failure + uncategorised)", str(cls["unplanned"]))
    record(
        cls["unplanned"]["by_category"]["tooling-failure"]["count"] == 1,
        "human-class: unplanned category tooling-failure counted",
    )
    record(
        cls["unplanned"]["by_category"]["uncategorised"]["count"] == 1,
        "human-class: unprefixed reason counts as unplanned:uncategorised, not rejected",
    )

    record(cls["invalid_code"]["count"] == 2, "human-class: two invalid-code reasons", str(cls["invalid_code"]))
    attempted = {(it["attempted_kind"], it["attempted_id"]) for it in cls["invalid_code"]["items"]}
    record(
        attempted == {("decision", "approve-shipping"), ("unplanned", "vibes-were-off")},
        "human-class: invalid-code items name exactly which kind and which unrecognised id",
        str(attempted),
    )
    record(
        "approve-shipping" not in cls["planned"]["by_decision"],
        "human-class: an unrecognised decision id is never added to by_decision as if it were legal",
    )
    record(
        cls["unplanned"]["by_category"]["uncategorised"]["count"] == 1,
        "human-class: a wrong decision/unplanned code is NOT folded into uncategorised (§4 rule 3)",
    )

    record(
        cls["planned"]["count"] + cls["expected"]["count"] + cls["unplanned"]["count"] + cls["invalid_code"]["count"]
        == report["human_interventions"]["total_count"],
        "human-class: planned + expected + unplanned + invalid_code accounts for every intervention",
    )

    md = ledger.render_markdown(report)
    record("- Planned (required decisions): 1" in md, "human-class: markdown reports planned separately")
    record("- Expected (optional consultations): 1" in md, "human-class: markdown reports expected separately")
    record("- Unplanned: 2" in md, "human-class: markdown reports unplanned separately")
    record("**Invalid code**" in md, "human-class: markdown flags invalid-code reasons distinctly")
    record("decision:approve-shipping" in md, "human-class: markdown names the unrecognised decision code")
    record("unplanned:vibes-were-off" in md, "human-class: markdown names the unrecognised unplanned code")


def test_accept_cli_writes_both_formats(tmp: Path) -> None:
    target = tmp / "cli-target"
    delivery_dir = target / ".delivery" / "evidence"
    delivery_dir.mkdir(parents=True)
    shutil.copy(FIXTURE_TRAIL, delivery_dir / "trail.jsonl")

    rc = ledger.run_ledger(target, generated_at=GENERATED_AT)
    record(rc == 0, "accept: CLI run_ledger succeeds on a real target layout", f"got rc={rc}")

    md_path = target / ".delivery" / "generated" / "ledger.md"
    json_path = target / ".delivery" / "generated" / "ledger.json"
    record(md_path.is_file(), "accept: ledger.md was written")
    record(json_path.is_file(), "accept: ledger.json was written")

    written = json.loads(json_path.read_text(encoding="utf-8"))
    record(written["event_count"] == 34, "accept: written ledger.json matches the computed report")


def test_accept_deterministic_output(tmp: Path) -> None:
    report1 = ledger.build_report(FIXTURE_TRAIL, generated_at=GENERATED_AT)
    report2 = ledger.build_report(FIXTURE_TRAIL, generated_at=GENERATED_AT)

    json1, json2 = ledger.render_json(report1), ledger.render_json(report2)
    md1, md2 = ledger.render_markdown(report1), ledger.render_markdown(report2)

    record(json1 == json2, "accept: JSON rendering is byte-identical across runs")
    record(md1 == md2, "accept: Markdown rendering is byte-identical across runs")


def test_accept_caveat_is_always_present() -> None:
    report = ledger.build_report(FIXTURE_TRAIL, generated_at=GENERATED_AT)
    record("synthetic" in report["caveat"], "accept: the synthetic-data caveat travels in the JSON")
    md = ledger.render_markdown(report)
    record("synthetic" in md, "accept: the synthetic-data caveat travels in the Markdown rendering")


# ---------------------------------------------------------------------------
# PRO-15: `human.decision_requested` / `human.decision_answered` (ADR-0002's two-phase
# amendment, M1-10) were invisible to KNOWN_EVENT_TYPES until this fix — every decision
# recorded through the port silently stopped counting as a human intervention. The schema
# that validates this event shape ships on m1/adr-0002-two-phase, not yet on this branch, so
# these are fed to compute() directly, the same way
# test_accept_unknown_type_or_stage_is_handled_defensively_in_compute exercises compute()'s
# dispatch independent of the schema gate above it.
# ---------------------------------------------------------------------------


def test_decision_pair_counts_once_as_planned_not_unplanned() -> None:
    order = ledger.stage_order()
    policy = ledger.load_human_decisions_policy()
    decision = {"id": "plt-1", "prompt": "Approve the measures?", "options": ["approve", "reject"]}
    events = [
        {
            "type": "human.decision_requested",
            "run": "run-decision",
            "stage": "requirements",
            "at": "2026-11-03T10:00:00Z",
            "decision": decision,
        },
        {
            "type": "human.decision_answered",
            "run": "run-decision",
            "stage": "requirements",
            "at": "2026-11-03T10:05:00Z",
            "decision": {**decision, "selected_option_id": "approve"},
        },
    ]

    result = ledger.compute(events, order=order, policy=policy)
    cls = result["human_interventions"]["by_class"]

    record(
        result["human_interventions"]["total_count"] == 1,
        "decision-pair: counts once, not twice (one for the request, one for the answer)",
        str(result["human_interventions"]),
    )
    record(cls["planned"]["count"] == 1, "decision-pair: classified planned", str(cls))
    record(
        cls["planned"]["by_decision"]["approve-measures"] == 1,
        "decision-pair: attributed to approve-measures",
        str(cls["planned"]),
    )
    record(cls["unplanned"]["count"] == 0, "decision-pair: never counted as unplanned", str(cls["unplanned"]))
    record(cls["invalid_code"]["count"] == 0, "decision-pair: not invalid_code", str(cls["invalid_code"]))
    record(
        {sid for sid, items in result["human_interventions"]["by_stage"].items() if items} == {"requirements"},
        "decision-pair: located at requirements",
        str(result["human_interventions"]["by_stage"]),
    )


def test_decision_answered_renders_the_actual_decision_not_none() -> None:
    """G2 (PRO-59): the one real defect this slice exists to close. Before this fix, the
    markdown renderer read a `reason` field off `human.decision_answered` events — a field
    those events only carry when `HumanDecision.reason` was explicitly set, which
    `delivery/cli.py`'s `--answer` path never does — so every ordinary approval or rejection
    rendered as "**stage** (1):" followed by "- `run` at `timestamp`: None". The data was always on the
    trail under `decision.selected_option_id` / `decision.responder`; this proves the renderer
    now reads it, for both an approval and a rejection, and that a `reason` present alongside
    the decision is still kept rather than discarded."""
    order = ledger.stage_order()
    policy = ledger.load_human_decisions_policy()
    events = [
        {
            "type": "human.decision_answered",
            "run": "fake-run",
            "stage": "requirements",
            "at": "2026-11-10T19:45:00Z",
            "decision": {
                "id": "plt-approve",
                "prompt": "Approve the measures?",
                "options": ["approve", "approve-with-changes", "reject"],
                "selected_option_id": "approve",
                "responder": "delivery-run-cli",
            },
        },
        {
            "type": "human.decision_answered",
            "run": "fake-run-2",
            "stage": "release",
            "at": "2026-11-10T20:00:00Z",
            "decision": {
                "id": "plt-reject",
                "prompt": "Ship it?",
                "options": ["approve", "reject"],
                "selected_option_id": "reject",
                "responder": "someone@example.invalid",
            },
            "reason": "decision:approve-release — not ready, rollback untested.",
        },
    ]

    result = ledger.compute(events, order=order, policy=policy)
    report = {
        "schema_version": ledger.LEDGER_SCHEMA_VERSION,
        "generated_at": GENERATED_AT,
        "trail": "n/a",
        "caveat": ledger.CAVEAT,
        "project_keys": [],
        "event_count": len(events),
        "lines_read": len(events),
        "duplicate_event_ids": 0,
        "problems": [],
        **result,
    }
    md = ledger.render_markdown(report)

    record("None" not in md, "decision-render: the word 'None' never appears in the markdown", md)
    record(
        "`fake-run` at `2026-11-10T19:45:00Z`: **approved** by `delivery-run-cli`" in md,
        "decision-render: the approval names the decision and the responder",
        md,
    )
    record(
        "`fake-run-2` at `2026-11-10T20:00:00Z`: **rejected** by `someone@example.invalid`"
        " — decision:approve-release — not ready, rollback untested." in md,
        "decision-render: the rejection names the decision, the responder, and keeps the reason",
        md,
    )


def test_pending_decision_requested_without_answer_is_not_an_intervention() -> None:
    order = ledger.stage_order()
    policy = ledger.load_human_decisions_policy()
    events = [
        {
            "type": "human.decision_requested",
            "run": "run-pending",
            "stage": "requirements",
            "at": "2026-11-03T10:00:00Z",
            "decision": {"id": "plt-2", "prompt": "Approve the measures?", "options": ["approve", "reject"]},
        },
    ]

    result = ledger.compute(events, order=order, policy=policy)

    record(
        result["human_interventions"]["total_count"] == 0,
        "pending: an unanswered decision_requested is not an intervention",
        str(result["human_interventions"]),
    )
    record(
        result["forward_compatibility"]["unrecognized_event_types"] == 0,
        "pending: decision_requested is a known type, not forward-compatibility noise",
        str(result["forward_compatibility"]),
    )


def test_decision_answered_naming_an_undeclared_stage_is_invalid_code() -> None:
    order = ledger.stage_order()
    policy = ledger.load_human_decisions_policy()
    events = [
        {
            "type": "human.decision_answered",
            "run": "run-undeclared",
            "stage": "implementation",  # a real stage; no stage_decisions entry names it
            "at": "2026-11-03T10:00:00Z",
            "decision": {
                "id": "plt-3",
                "prompt": "Proceed?",
                "options": ["yes", "no"],
                "selected_option_id": "yes",
            },
        },
    ]

    result = ledger.compute(events, order=order, policy=policy)
    cls = result["human_interventions"]["by_class"]

    record(
        result["human_interventions"]["total_count"] == 1,
        "undeclared-stage: still counted as an intervention",
        str(result["human_interventions"]),
    )
    record(cls["invalid_code"]["count"] == 1, "undeclared-stage: classified invalid_code", str(cls))
    record(
        cls["unplanned"]["count"] == 0,
        "undeclared-stage: never folded into unplanned:uncategorised (§4 rule 3)",
        str(cls["unplanned"]),
    )
    record(
        bool(cls["invalid_code"]["items"])
        and (cls["invalid_code"]["items"][0]["attempted_kind"], cls["invalid_code"]["items"][0]["attempted_id"])
        == ("decision", "implementation"),
        "undeclared-stage: names the attempted stage",
        str(cls["invalid_code"]),
    )


def test_decision_answered_with_no_stage_at_all_is_invalid_code_not_crash() -> None:
    order = ledger.stage_order()
    policy = ledger.load_human_decisions_policy()
    events = [
        {
            "type": "human.decision_answered",
            "run": "run-no-stage",
            "at": "2026-11-03T10:00:00Z",
            "decision": {
                "id": "plt-4",
                "prompt": "Proceed?",
                "options": ["yes", "no"],
                "selected_option_id": "yes",
            },
        },
    ]

    result = ledger.compute(events, order=order, policy=policy)
    cls = result["human_interventions"]["by_class"]

    record(
        result["human_interventions"]["total_count"] == 1,
        "no-stage: still counted as an intervention, not silently dropped",
        str(result["human_interventions"]),
    )
    record(
        cls["invalid_code"]["count"] == 1,
        "no-stage: classified invalid_code rather than crashing",
        str(cls),
    )
    record(
        result["forward_compatibility"]["unrecognized_or_missing_stage"] == 1,
        "no-stage: also visible under forward_compatibility's missing-stage count",
        str(result["forward_compatibility"]),
    )


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="delivery-ledger-test-") as tmp_str:
        tmp = Path(tmp_str)
        test_reject_missing_trail(tmp)
        test_accept_empty_trail(tmp)
        test_accept_no_cost_samples(tmp)
        test_accept_dangling_stage_is_incomplete_not_zero(tmp)
        test_accept_events_out_of_timestamp_order(tmp)
        test_accept_same_second_stage_pairs_pair_by_file_order_not_random_id(tmp)
        test_reject_naive_timestamp_without_losing_valid_events(tmp)
        test_accept_duplicate_event_id(tmp)
        test_accept_line_fails_schema_is_reported_not_skipped(tmp)
        test_accept_unknown_type_or_stage_via_schema_gate(tmp)
        test_accept_cli_writes_both_formats(tmp)
        test_accept_deterministic_output(tmp)
        test_accept_overrides_distinct_by_path(tmp)
        test_accept_human_intervention_reason_classification(tmp)

    test_accept_unknown_type_or_stage_is_handled_defensively_in_compute()
    test_accept_fixture_measures_are_correct()
    test_accept_caveat_is_always_present()
    test_decision_pair_counts_once_as_planned_not_unplanned()
    test_decision_answered_renders_the_actual_decision_not_none()
    test_pending_decision_requested_without_answer_is_not_an_intervention()
    test_decision_answered_naming_an_undeclared_stage_is_invalid_code()
    test_decision_answered_with_no_stage_at_all_is_invalid_code_not_crash()

    if failures:
        print(f"test_ledger: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        return 1

    print(f"test_ledger: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
