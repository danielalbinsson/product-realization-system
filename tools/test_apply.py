#!/usr/bin/env python3
"""Prove `delivery apply` enforces what ADR-0001 requires — and still does the install.

Same discipline as tools/test_negative.py: cases that must be **rejected** and cases that
must be **accepted**. A suite that only ever rejects could pass by refusing everything,
which would break ADR-0001 (the seam has to actually install a project) in the course of
defending it.

Every case builds its own throwaway target directory under a TemporaryDirectory — nothing
here touches a real project, and nothing here is `fixtures/minimal-project` itself (that
fixture is copied in, never mutated in place).

Run: python tools/test_apply.py
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from delivery import stages as stage_resolve  # noqa: E402
from delivery.apply import run_apply  # noqa: E402
from validate import load_schema  # noqa: E402

FIXTURE = ROOT / "fixtures" / "minimal-project"

failures: list[str] = []
passes = 0


def record(ok: bool, label: str, detail: str = "") -> None:
    global passes
    if ok:
        passes += 1
    else:
        failures.append(f"{label}{': ' + detail if detail else ''}")


class Capture:
    """Swallow a function's stdout so the suite's own output stays readable."""

    def __init__(self, fn: Callable[[], int]):
        self.fn = fn

    def __call__(self) -> tuple[int, str]:
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.fn()
        return rc, buf.getvalue()


def fresh_target(tmp: Path, *, mutate_config: Callable[[str], str] | None = None) -> Path:
    """A target repo root with the fixture installed at .delivery/, optionally mutated."""
    target = tmp / f"target-{len(list(tmp.iterdir()))}"
    delivery_dir = target / ".delivery"
    delivery_dir.mkdir(parents=True)
    shutil.copy(FIXTURE / "config.yaml", delivery_dir / "config.yaml")
    shutil.copytree(FIXTURE / "evidence", delivery_dir / "evidence")

    if mutate_config is not None:
        config_path = delivery_dir / "config.yaml"
        config_path.write_text(mutate_config(config_path.read_text(encoding="utf-8")), encoding="utf-8")

    return target


def snapshot(target: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(target)): p.read_bytes()
        for p in sorted(target.rglob("*"))
        if p.is_file()
    }


# ---------------------------------------------------------------------------
# Reject cases: apply must refuse, and refuse before writing anything.
# ---------------------------------------------------------------------------


def test_reject_invalid_config_writes_nothing(tmp: Path) -> None:
    target = fresh_target(
        tmp,
        mutate_config=lambda t: t.replace("release:\n    enabled: true", "release:\n    enabled: false"),
    )
    before = snapshot(target)
    rc = Capture(lambda: run_apply(target, force=False))()[0]
    after = snapshot(target)

    record(rc != 0, "reject: invalid config (release disabled) — apply must fail", f"got rc={rc}")
    record(before == after, "reject: invalid config — target must be byte-identical after the refusal", "filesystem changed")


def test_reject_hand_edited_generated_file(tmp: Path) -> None:
    target = fresh_target(tmp)
    rc, _ = Capture(lambda: run_apply(target, force=False))()
    record(rc == 0, "setup: first apply for hand-edit case must succeed", f"got rc={rc}")

    workflow = target / ".github" / "workflows" / "delivery-gates.yml"
    workflow.write_text(workflow.read_text(encoding="utf-8") + "# hand edit\n", encoding="utf-8")
    before = snapshot(target)

    rc2 = Capture(lambda: run_apply(target, force=False))()[0]
    after = snapshot(target)

    record(rc2 != 0, "reject: hand-edited generated file without --force — apply must fail", f"got rc={rc2}")
    record(before == after, "reject: hand-edited file — nothing must change without --force", "filesystem changed")


def test_reject_override_targets_a_gate(tmp: Path) -> None:
    target = fresh_target(tmp)
    overrides = target / ".delivery" / "overrides" / "gates"
    overrides.mkdir(parents=True)
    (overrides / "release-readiness.yaml").write_text("blocking: false\n", encoding="utf-8")

    before = snapshot(target)
    rc, out = Capture(lambda: run_apply(target, force=False))()
    after = snapshot(target)

    record(rc != 0, "reject: override targeting gates/ — apply must fail", f"got rc={rc}")
    record(before == after, "reject: gate-targeting override — nothing must be written", "filesystem changed")
    record("gates/" in out, "reject: gate-targeting override — message must name the path", out)


def test_reject_symlinked_workflow_dir_escapes_target(tmp: Path) -> None:
    target = fresh_target(tmp)
    outside = tmp / "outside-workflows"
    outside.mkdir()
    (target / ".github").mkdir()
    (target / ".github" / "workflows").symlink_to(outside, target_is_directory=True)

    before_target = snapshot(target)
    before_outside = sorted(p.name for p in outside.iterdir())

    rc, out = Capture(lambda: run_apply(target, force=False))()

    after_target = snapshot(target)
    after_outside = sorted(p.name for p in outside.iterdir())

    record(rc != 0, "reject: symlinked .github/workflows escaping target — apply must fail", f"got rc={rc}")
    record(before_target == after_target, "reject: path escape — target repo must be unchanged", "target changed")
    record(before_outside == after_outside, "reject: path escape — nothing written outside the target", "outside directory changed")
    record("outside the target repository" in out, "reject: message must explain the escape", out)


def test_reject_symlinked_evidence_dir_escapes_target(tmp: Path) -> None:
    target = fresh_target(tmp)
    outside = tmp / "outside-evidence"
    outside.mkdir()
    shutil.rmtree(target / ".delivery" / "evidence")
    (target / ".delivery" / "evidence").symlink_to(outside, target_is_directory=True)

    before_target = snapshot(target)
    before_outside = sorted(p.name for p in outside.iterdir())

    rc, out = Capture(lambda: run_apply(target, force=False))()

    after_target = snapshot(target)
    after_outside = sorted(p.name for p in outside.iterdir())

    record(rc != 0, "reject: symlinked .delivery/evidence escaping target — apply must fail", f"got rc={rc}")
    record(before_target == after_target, "reject: evidence path escape — target repo must be unchanged", "target changed")
    record(before_outside == after_outside, "reject: evidence path escape — nothing written outside the target", "outside directory changed")
    record("outside the target repository" in out, "reject: evidence escape message must explain the escape", out)


def test_reject_override_targets_a_policy(tmp: Path) -> None:
    target = fresh_target(tmp)
    overrides = target / ".delivery" / "overrides" / "policies"
    overrides.mkdir(parents=True)
    (overrides / "guardrails.yaml").write_text("configurable: true\n", encoding="utf-8")

    before = snapshot(target)
    rc, out = Capture(lambda: run_apply(target, force=False))()
    after = snapshot(target)

    record(rc != 0, "reject: override targeting policies/ — apply must fail", f"got rc={rc}")
    record(before == after, "reject: policy-targeting override — nothing must be written", "filesystem changed")
    record("policies/" in out, "reject: policy-targeting override — message must name the path", out)


# ---------------------------------------------------------------------------
# Accept cases: apply must actually install, not merely refuse everything.
# ---------------------------------------------------------------------------


def test_accept_fixture_applies_cleanly(tmp: Path) -> None:
    target = fresh_target(tmp)
    rc, out = Capture(lambda: run_apply(target, force=False))()
    record(rc == 0, "accept: fixture applies cleanly", out)
    record((target / ".github" / "workflows" / "delivery-gates.yml").is_file(), "accept: workflow was generated")
    record((target / ".delivery" / "generated" / "stages.resolved.yaml").is_file(), "accept: resolved stages were generated")
    record((target / ".delivery" / "evidence" / "trail.jsonl").is_file(), "accept: evidence trail exists")


def test_accept_second_apply_is_a_noop(tmp: Path) -> None:
    target = fresh_target(tmp)
    rc1, _ = Capture(lambda: run_apply(target, force=False))()
    snap1 = snapshot(target)
    rc2, _ = Capture(lambda: run_apply(target, force=False))()
    snap2 = snapshot(target)

    record(rc1 == 0 and rc2 == 0, "accept: both applies succeed", f"rc1={rc1} rc2={rc2}")
    record(snap1 == snap2, "accept: second apply produces no diff", "filesystem differs between the two applies")


def test_accept_disabled_stage_drops_its_gate(tmp: Path) -> None:
    target = fresh_target(
        tmp,
        mutate_config=lambda t: t.replace("outcomes:\n    enabled: true", "outcomes:\n    enabled: false"),
    )
    rc, out = Capture(lambda: run_apply(target, force=False))()
    record(rc == 0, "accept: config with a disabled non-release stage still applies", out)

    workflow = (target / ".github" / "workflows" / "delivery-gates.yml").read_text(encoding="utf-8")
    record("outcomes gate" not in workflow, "accept: disabled stage's gate step is absent from the generated workflow")
    record("discovery gate" in workflow, "accept: an untouched enabled stage's gate step is still present")


def test_accept_legitimate_override_emits_exactly_one_event(tmp: Path) -> None:
    target = fresh_target(tmp)
    overrides = target / ".delivery" / "overrides" / "roles"
    overrides.mkdir(parents=True)
    (overrides / "implementer.md").write_text("# project-specific implementer prompt\n", encoding="utf-8")

    rc, out = Capture(lambda: run_apply(target, force=False))()
    record(rc == 0, "accept: a legitimate prompt override applies", out)

    trail = (target / ".delivery" / "evidence" / "trail.jsonl").read_text(encoding="utf-8").splitlines()
    events = [json.loads(line) for line in trail if line.strip()]
    override_events = [e for e in events if e.get("type") == "core.override_used"]

    record(len(override_events) == 1, "accept: exactly one core.override_used event is emitted", f"got {len(override_events)}")
    if override_events:
        record(
            override_events[0].get("override") == "roles/implementer.md",
            "accept: the event names the overridden path",
            str(override_events[0]),
        )
        validator = load_schema("evidence/schema/event.schema.json")
        schema_errors = list(validator.iter_errors(override_events[0]))
        record(not schema_errors, "accept: the override event satisfies evidence/schema/event.schema.json", str(schema_errors))


def test_accept_repeated_apply_with_unchanged_override_is_a_noop(tmp: Path) -> None:
    target = fresh_target(tmp)
    overrides = target / ".delivery" / "overrides" / "roles"
    overrides.mkdir(parents=True)
    (overrides / "implementer.md").write_text("# project-specific implementer prompt\n", encoding="utf-8")

    rc1, _ = Capture(lambda: run_apply(target, force=False))()
    snap1 = snapshot(target)
    rc2, _ = Capture(lambda: run_apply(target, force=False))()
    snap2 = snapshot(target)

    record(rc1 == 0 and rc2 == 0, "accept: both applies with an unchanged override succeed", f"rc1={rc1} rc2={rc2}")
    record(snap1 == snap2, "accept: second apply with an unchanged override produces no diff (including the evidence trail)", "filesystem differs between the two applies")

    trail = (target / ".delivery" / "evidence" / "trail.jsonl").read_text(encoding="utf-8").splitlines()
    events = [json.loads(line) for line in trail if line.strip()]
    override_events = [e for e in events if e.get("type") == "core.override_used"]
    record(len(override_events) == 1, "accept: an unchanged override is still recorded exactly once after two applies", f"got {len(override_events)}")

    (overrides / "implementer.md").write_text("# a different project-specific implementer prompt\n", encoding="utf-8")
    rc3, _ = Capture(lambda: run_apply(target, force=False))()
    record(rc3 == 0, "accept: apply with a changed override succeeds", f"rc3={rc3}")

    trail2 = (target / ".delivery" / "evidence" / "trail.jsonl").read_text(encoding="utf-8").splitlines()
    events2 = [json.loads(line) for line in trail2 if line.strip()]
    override_events2 = [e for e in events2 if e.get("type") == "core.override_used"]
    record(len(override_events2) == 2, "accept: a changed override is recorded again (count tracks overrides, not apply runs)", f"got {len(override_events2)}")


def test_accept_force_overwrites_and_emits_event(tmp: Path) -> None:
    target = fresh_target(tmp)
    Capture(lambda: run_apply(target, force=False))()

    workflow = target / ".github" / "workflows" / "delivery-gates.yml"
    workflow.write_text(workflow.read_text(encoding="utf-8") + "# hand edit\n", encoding="utf-8")

    rc, out = Capture(lambda: run_apply(target, force=True))()
    record(rc == 0, "accept: --force overwrites a hand-edited generated file", out)
    record("# hand edit" not in workflow.read_text(encoding="utf-8"), "accept: --force actually regenerated the file")

    trail = (target / ".delivery" / "evidence" / "trail.jsonl").read_text(encoding="utf-8").splitlines()
    events = [json.loads(line) for line in trail if line.strip()]
    overwritten = [e for e in events if e.get("type") == "core.generated_file_overwritten"]

    record(len(overwritten) == 1, "accept: --force emits exactly one core.generated_file_overwritten event", f"got {len(overwritten)}")
    if overwritten:
        validator = load_schema("evidence/schema/event.schema.json")
        schema_errors = list(validator.iter_errors(overwritten[0]))
        record(not schema_errors, "accept: the overwrite event satisfies evidence/schema/event.schema.json", str(schema_errors))


# ---------------------------------------------------------------------------
# Unit test: the release-stage clamp in delivery/stages.py is load-bearing on its own,
# independent of tools/validate.py having already rejected the same bypass upstream.
# ---------------------------------------------------------------------------


def test_resolve_clamps_release_regardless_of_input() -> None:
    core_stages = [
        {
            "id": "release",
            "name": "Release",
            "purpose": "p",
            "role": "release-manager",
            "inputs": [],
            "outputs": [],
            "gate": {"id": "release-readiness", "kind": "checklist", "blocking": True, "criteria": ["x"]},
            "human_decision": {"id": "approve-release", "required": True},
        }
    ]
    bypass_attempt = {"release": {"enabled": False, "gate": {"blocking": False}}}
    resolved = stage_resolve.resolve(core_stages, bypass_attempt)[0]

    record(resolved["enabled"] is True, "unit: resolve() clamps release.enabled to true regardless of input", str(resolved))
    record(resolved["gate"]["blocking"] is True, "unit: resolve() clamps release.gate.blocking to true regardless of input", str(resolved))


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="delivery-apply-test-") as tmp_str:
        tmp = Path(tmp_str)
        test_reject_invalid_config_writes_nothing(tmp)
        test_reject_hand_edited_generated_file(tmp)
        test_reject_override_targets_a_gate(tmp)
        test_reject_override_targets_a_policy(tmp)
        test_reject_symlinked_workflow_dir_escapes_target(tmp)
        test_reject_symlinked_evidence_dir_escapes_target(tmp)
        test_accept_fixture_applies_cleanly(tmp)
        test_accept_second_apply_is_a_noop(tmp)
        test_accept_disabled_stage_drops_its_gate(tmp)
        test_accept_legitimate_override_emits_exactly_one_event(tmp)
        test_accept_repeated_apply_with_unchanged_override_is_a_noop(tmp)
        test_accept_force_overwrites_and_emits_event(tmp)

    test_resolve_clamps_release_regardless_of_input()

    if failures:
        print(f"test_apply: {len(failures)} failure(s), {passes} passed\n")
        for f in failures:
            print(f"  FAIL {f}")
        return 1

    print(f"test_apply: clean — {passes} assertion(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
